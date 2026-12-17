import posixpath
import re
from collections import defaultdict
from dataclasses import replace
from functools import lru_cache

import tree_sitter_java
import tree_sitter_javascript
import tree_sitter_typescript
from tree_sitter import Language, Parser

from packages.compiler.ingest import SIGNATURE, SENSITIVE_XML
from packages.compiler.model import Analysis, Entity, Proof, Reference


SPRING = "org.springframework.web.bind.annotation."
METHODS = {f"{name.title()}Mapping": name for name in ("GET", "POST", "PUT", "DELETE", "PATCH")}
HTTP_METHODS = frozenset(METHODS.values())
WEB_SUFFIXES = frozenset({".js", ".jsx", ".ts", ".tsx"})
MAPPING_FILTERS = frozenset({"name", "headers", "params", "consumes", "produces"})
ROUTE = re.compile(r"/[A-Za-z0-9_./{}:-]{0,399}")
ENCODED_SEGMENT = "/{segment}"
NEXT_API_PATH = r"/api(?:/[A-Za-z0-9_-]+)*"
JAVA_CONDITION_LIMIT = 24
JAVA_CONDITION_BYTES = 2048
JAVA_CONSEQUENCE_BYTES = 768
JAVA_IMPORT_LIMIT = 24
JAVA_IMPORT_BYTES = 1024
JAVA_TYPE_DECLARATIONS = frozenset({"class_declaration", "enum_declaration", "record_declaration",
                                    "interface_declaration", "annotation_type_declaration"})
JAVA_LOCAL_SCOPES = JAVA_TYPE_DECLARATIONS | {"class_body", "lambda_expression"}
JAVA_BRANCH_NODES = JAVA_LOCAL_SCOPES | {"if_statement", "switch_expression", "switch_statement", "ternary_expression"}
JAVA_SIMPLE_STATEMENTS = frozenset({"return_statement", "throw_statement", "break_statement", "continue_statement",
                                    "expression_statement", "local_variable_declaration", "assert_statement"})
GRAMMARS = {
    "java": tree_sitter_java.language,
    "js": tree_sitter_javascript.language,
    "jsx": tree_sitter_javascript.language,
    "ts": tree_sitter_typescript.language_typescript,
    "tsx": tree_sitter_typescript.language_tsx,
}


@lru_cache(maxsize=5)
def language(suffix):
    return Language(GRAMMARS[suffix]())


def parse_code(source, suffix):
    parser = Parser(language(suffix))
    root = parser.parse(source).root_node
    if not root.has_error or suffix not in {"tsx", "jsx"}:
        return root
    errors = [node for node in nodes(root) if node.is_error or node.is_missing]
    if not errors or any(
        not node.is_error or node.parent is None or node.parent.type != "jsx_element"
        or not re.fullmatch(rb"&[ \t]*[A-Za-z0-9_]+", node.text)
        for node in errors
    ):
        return root
    # Tree-sitter, JSX metnindeki tek başına ampersandı HTML entity sanabilir.
    # Tek baytlık değişim düğüm konumlarını ve dosyanın özgün içeriğini korur.
    neutral = bytearray(source)
    for node in errors:
        neutral[node.start_byte] = ord("~")
    recovered = parser.parse(bytes(neutral)).root_node
    return root if recovered.has_error else recovered


def text(node):
    return node.text.decode() if node is not None else ""


def proof(node, excerpt):
    return Proof({"line_start": node.start_point.row + 1, "line_end": node.end_point.row + 1}, excerpt)


def nodes(root, *, boundaries=()):
    todo = [root]
    while todo:
        node = todo.pop()
        yield node
        if node.type not in boundaries:
            todo.extend(reversed(node.named_children))


def route_value(value):
    return value if ROUTE.fullmatch(value) and ".." not in value.split("/") and "//" not in value else None


def string_value(node):
    if node is None or node.type not in {"string", "string_literal"}:
        return None
    value = text(node)[1:-1]
    return route_value(value)


def mapping_values(annotation):
    arguments = annotation.child_by_field_name("arguments")
    children = [node for node in arguments.named_children if not node.is_extra] if arguments else []
    if not children:
        return {}
    if len(children) == 1 and children[0].type == "string_literal":
        return {"path": children[0]}
    values = {}
    for child in children:
        if child.type != "element_value_pair":
            return None
        field = text(child.child_by_field_name("key"))
        if field == "value":
            field = "path"
        if field not in MAPPING_FILTERS | {"path", "method"} or field in values:
            return None
        values[field] = child.child_by_field_name("value")
    return values


def request_method(node, imports):
    if node is None or node.type != "field_access":
        return None
    owner = text(node.child_by_field_name("object"))
    verb = text(node.child_by_field_name("field"))
    if verb in HTTP_METHODS and (owner == SPRING + "RequestMethod" or
                                 owner == "RequestMethod" and {"*", "RequestMethod"} & imports):
        return verb
    return None


def annotation_mapping(node, imports):
    modifiers = next((child for child in node.named_children if child.type == "modifiers"), None)
    if modifiers is None:
        return []
    candidates = []
    for annotation in modifiers.named_children:
        annotation_name = text(annotation.child_by_field_name("name"))
        if annotation_name != "RequestMapping" and annotation_name not in METHODS:
            continue
        if "*" not in imports and annotation_name not in imports:
            continue
        candidates.append((annotation_name, mapping_values(annotation), annotation))
    return candidates


def mapping_path(values):
    path = values.get("path")
    if path is None:
        return ""
    if path.type != "string_literal":
        return None
    value = text(path)[1:-1]
    if not value:
        return ""
    return route_value(value if value.startswith("/") else "/" + value)


def java_parameter_type(node):
    if node.type == "formal_parameter":
        return text(node.child_by_field_name("type"))
    if node.type == "spread_parameter":
        parts = [child for child in node.named_children if not child.is_extra and child.type != "modifiers"]
        if len(parts) == 2 and parts[1].type == "variable_declarator":
            return text(parts[0]) + "..."
    return ""


def java_consequence(node):
    if node is None or not 0 < node.end_byte - node.start_byte <= JAVA_CONSEQUENCE_BYTES:
        return {}
    children = node.named_children if node.type == "block" else (node,)
    statements = [child for child in children if child.type not in {"line_comment", "block_comment"}]
    if (not statements or any(child.type not in JAVA_SIMPLE_STATEMENTS for child in statements)
        or any(child.type in JAVA_BRANCH_NODES for child in nodes(node))):
        return {}
    return {"consequence_start_byte": node.start_byte, "consequence_end_byte": node.end_byte,
            "consequence_line_start": node.start_point.row + 1, "consequence_line_end": node.end_point.row + 1}


def java_numeric_branch(condition, consequence, locator):
    if "consequence_line_end" not in locator or condition.named_child_count != 1:
        return None
    test = condition.named_children[0]
    if test.type != "binary_expression":
        return None
    left, right = (test.child_by_field_name(field) for field in ("left", "right"))
    operator = text(test.child_by_field_name("operator"))
    if (left is None or left.type != "identifier" or SENSITIVE_XML.search(text(left))
            or not re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]{0,127}", text(left))
            or right is None or right.type != "decimal_integer_literal"
            or not re.fullmatch(r"[0-9]{1,10}", text(right))
            or operator not in {"<", "<=", ">", ">=", "==", "!="}):
        return None
    statements = [child for child in consequence.named_children if child.type not in {"line_comment", "block_comment"}] \
        if consequence.type == "block" else [consequence]
    if len(statements) != 1:
        return None
    statement = statements[0]
    if statement.type == "return_statement" and statement.named_child_count == 1 \
            and statement.named_children[0].type in {"true", "false"}:
        outcome = f"{text(statement.named_children[0])} döndürülür"
    elif statement.type == "throw_statement":
        outcome = "istisna fırlatılır"
    else:
        return None
    excerpt = f"Java karşılaştırması: {text(left)} {operator} {text(right)}. Koşul doğruysa {outcome}."
    if SIGNATURE.search(excerpt):
        return None
    return Proof(locator | {"context_kind": "java_integer_comparison", "line_end": locator["consequence_line_end"]}, excerpt)


def java_conditions(method):
    body = method.child_by_field_name("body")
    if body is None:
        return ()
    contexts, branches, seen = [], [], set()
    for node in nodes(body, boundaries=JAVA_LOCAL_SCOPES):
        if node.type != "if_statement":
            continue
        condition = node.child_by_field_name("condition")
        if condition is None or not 0 < condition.end_byte - condition.start_byte <= JAVA_CONDITION_BYTES:
            continue
        key = condition.start_byte, condition.end_byte
        if key in seen:
            continue
        seen.add(key)
        entry = proof(condition, "Java koşul kanıtı")
        locator = entry.locator | {"context_kind": "java_condition", "start_byte": key[0], "end_byte": key[1]}
        consequence = node.child_by_field_name("consequence")
        locator |= java_consequence(consequence)
        contexts.append(replace(entry, locator=locator))
        if branch := java_numeric_branch(condition, consequence, locator):
            branches.append(branch)
        if len(contexts) == JAVA_CONDITION_LIMIT:
            break
    return (*contexts, *branches)


def java_import_name(node):
    parts = []
    while node.type == "scoped_identifier":
        parts.append(text(node.child_by_field_name("name")))
        node = node.child_by_field_name("scope")
    return ".".join(reversed([*parts, text(node)]))


def java_shadow_names(root):
    names = set()
    for node in nodes(root):
        if node.type in JAVA_TYPE_DECLARATIONS:
            names.add(text(node.child_by_field_name("name")))
        elif node.type == "type_parameter":
            names.add(text(next((child for child in node.named_children if child.type == "type_identifier"), None)))
    return names


def java_import_references(unit, origin, imports):
    # A base type can introduce an inherited member type that hides an import.
    if not imports or unit.child_by_field_name("superclass") or unit.child_by_field_name("interfaces"):
        return
    used = set()
    for member in unit.child_by_field_name("body").named_children:
        for use in nodes(member, boundaries=JAVA_LOCAL_SCOPES):
            if use.type != "type_identifier" or use.parent.type == "scoped_type_identifier":
                continue
            label = text(use)
            if label in used or label not in imports:
                continue
            used.add(label)
            name, declaration = imports[label]
            locator = {
                "context_kind": "java_explicit_imports",
                "start_byte": declaration.start_byte, "end_byte": declaration.end_byte,
                "use_start_byte": use.start_byte, "use_end_byte": use.end_byte,
                "use_line_start": use.start_point.row + 1, "use_line_end": use.end_point.row + 1,
                "use_kind": use.parent.type,
            }
            entry = proof(declaration, "Kullanılan açık Java tür içe aktarımı")
            yield Reference(origin, ("backend_class", name), "imports_type",
                            replace(entry, locator=entry.locator | locator))
            if len(used) == JAVA_IMPORT_LIMIT:
                return


def analyze_java(root, result, *, condition_evidence=True, java_import_evidence=True):
    imports = set()
    import_spans = []
    explicit_types = defaultdict(dict)
    static_names = set()
    namespace = ""
    for child in root.named_children:
        if child.type == "package_declaration":
            namespace = text(child.named_children[0])
        elif child.type == "import_declaration":
            if text(child).startswith("import " + SPRING):
                imports.add(text(child).removeprefix("import " + SPRING).removesuffix(";"))
            if tuple(node.type for node in child.children) == ("import", "scoped_identifier", ";"):
                first, last = child.start_point.row + 1, child.end_point.row + 1
                if import_spans and last - import_spans[-1][0] < 48:
                    import_spans[-1] = import_spans[-1][0], last
                elif len(import_spans) < 4 and last - first < 48:
                    import_spans.append((first, last))
            if not java_import_evidence:
                continue
            shape = tuple(node.type for node in child.children if not node.is_extra)
            if shape == ("import", "scoped_identifier", ";"):
                qualified = next(node for node in child.named_children if node.type == "scoped_identifier")
                name = java_import_name(qualified)
                explicit_types[name.rsplit(".", 1)[-1]].setdefault(name, child)
            elif shape == ("import", "static", "scoped_identifier", ";"):
                qualified = next(node for node in child.named_children if node.type == "scoped_identifier")
                static_names.add(text(qualified.child_by_field_name("name")))
    import_proofs = tuple(Proof({"line_start": first, "line_end": last, "context_kind": "java_explicit_imports"},
                               "Açık Java tür içe aktarımları") for first, last in import_spans)
    imported_types = {}
    if explicit_types:
        shadowed = java_shadow_names(root) | static_names
        for label, choices in explicit_types.items():
            if label not in shadowed and len(choices) == 1:
                name, declaration = next(iter(choices.items()))
                if declaration.end_byte - declaration.start_byte <= JAVA_IMPORT_BYTES:
                    imported_types[label] = name, declaration
    for unit in root.named_children:
        if unit.type != "class_declaration":
            continue
        label = text(unit.child_by_field_name("name"))
        name = ".".join(filter(None, [namespace, label]))
        entity = Entity("backend_class", name, label, proof(unit, name), context_proofs=import_proofs)
        result.entities.append(entity)
        result.relations.extend(java_import_references(unit, entity.key, imported_types))
        bases = annotation_mapping(unit, imports)
        base = ""
        if bases:
            base = None
            annotation_name, values, _ = bases[0]
            if len(bases) == 1 and annotation_name == "RequestMapping" and values is not None and "method" not in values:
                base = mapping_path(values)
        body = unit.child_by_field_name("body")
        for method in body.named_children:
            if method.type != "method_declaration":
                continue
            label = text(method.child_by_field_name("name"))
            params = method.child_by_field_name("parameters")
            types = [
                java_parameter_type(parameter) for parameter in params.named_children if not parameter.is_extra
            ]
            if any(not value for value in types):
                result.gaps.append("JAVA_SIGNATURE_UNRESOLVED")
                continue
            signature = f"{name}.{label}({','.join(types)})"
            method_entity = Entity("backend_method", signature, label, proof(method, signature),
                                   context_proofs=java_conditions(method) if condition_evidence else ())
            result.entities.append(method_entity)
            result.relations.append(Reference(entity.key, method_entity.key, "declares", method_entity.proof))
            mappings = annotation_mapping(method, imports)
            if not mappings:
                continue
            mapping, values, annotation = mappings[0]
            verb = None
            route = None
            if values is not None:
                route = mapping_path(values)
                if mapping == "RequestMapping":
                    verb = request_method(values.get("method"), imports)
                elif "method" not in values:
                    verb = METHODS[mapping]
            if len(mappings) != 1 or base is None or route is None or verb is None:
                result.gaps.append("SPRING_ROUTE_UNRESOLVED")
                continue
            path = (base.rstrip("/") + route if route else base) or "/"
            if route_value(path) is None:
                result.gaps.append("SPRING_ROUTE_UNRESOLVED")
                continue
            address = f"{verb} {path}"
            context = (proof(bases[0][2], f"Spring sınıf yolu {base}"),) if bases and base else ()
            endpoint = Entity("endpoint", f"{signature} {address}", address, proof(annotation, address),
                              {"http_method": verb, "route": path}, context_proofs=context)
            result.entities.append(endpoint)
            result.relations.append(Reference(endpoint.key, method_entity.key, "routes_to", endpoint.proof))


def web_path_exports(files):
    exports = {}
    for file in files:
        suffix = posixpath.splitext(file.path)[1].lower()
        if suffix not in WEB_SUFFIXES:
            continue
        exports[file.path] = {}
        if not file.text or len(file.text) > 2_000_000:
            continue
        root = Parser(language(suffix[1:])).parse(file.text.encode()).root_node
        if root.has_error:
            continue
        bindings = {}
        for node in root.named_children:
            declaration = node.child_by_field_name("declaration") if node.type == "export_statement" else None
            if declaration is None or declaration.type != "lexical_declaration" or declaration.children[0].type != "const":
                continue
            for variable in declaration.named_children:
                name = variable.child_by_field_name("name")
                value = variable.child_by_field_name("value")
                if name is None or name.type != "identifier" or string_value(value) is None:
                    continue
                label = text(name)
                entry = (string_value(value), variable.start_point.row + 1, variable.end_point.row + 1, file.sha256)
                bindings[label] = None if label in bindings else entry
        if bindings:
            exports[file.path] = bindings
    return exports


def web_imports(root, path, exports):
    if not exports:
        return {}
    bindings = defaultdict(list)
    aliases = defaultdict(int)
    for node in root.named_children:
        module = node.child_by_field_name("source") if node.type == "import_statement" else None
        if module is None:
            continue
        members = [member for member in nodes(node) if member.type == "import_specifier"]
        for member in members:
            aliases[text(member.child_by_field_name("alias") or member.child_by_field_name("name"))] += 1
        if any(child.type == "type" for child in node.children):
            continue
        specifier = text(module)[1:-1]
        if not specifier.startswith(("./", "../")) or "\\" in specifier:
            continue
        target = posixpath.normpath(posixpath.join(posixpath.dirname(path), specifier))
        if target.startswith("../") or target == "..":
            continue
        if posixpath.splitext(target)[1]:
            candidates = [target]
        else:
            candidates = [target + suffix for suffix in WEB_SUFFIXES]
            candidates.extend(posixpath.join(target, "index" + suffix) for suffix in WEB_SUFFIXES)
        matches = [item for item in candidates if item in exports]
        if len(matches) != 1:
            continue
        target = matches[0]
        for member in members:
            if any(child.type == "type" for child in member.children):
                continue
            name = member.child_by_field_name("name")
            alias = member.child_by_field_name("alias") or name
            entry = exports[target].get(text(name))
            if alias is not None and alias.type == "identifier" and entry:
                bindings[text(alias)].append((target, entry))
    for node in nodes(root):
        if node.type not in {"identifier", "shorthand_property_identifier_pattern", "shorthand_property_identifier"}:
            continue
        label = text(node)
        if label not in bindings:
            continue
        parent = node.parent
        if parent.type == "import_specifier" or parent.type == "binary_expression" and parent.child_by_field_name("left") == node:
            continue
        del bindings[label]
    return {label: options[0] for label, options in bindings.items() if len(options) == aliases[label] == 1}


def web_address(node, bindings):
    route = string_value(node)
    if route is not None:
        return route, ()
    if node.type == "template_string":
        children = node.named_children
        if children and children[0].type == "string_fragment":
            path, separator, _ = text(children[0]).partition("?")
            if separator and any(part.type == "template_substitution" for part in children[1:]):
                return route_value(path), ()
        return None, ()
    if node.type != "binary_expression" or text(node.child_by_field_name("operator")) != "+":
        return None, ()
    left, right = (node.child_by_field_name(field) for field in ("left", "right"))
    binding = bindings.get(text(left)) if left is not None and left.type == "identifier" else None
    suffix = string_value(right)
    if not binding or suffix is None:
        return None, ()
    target, (base, first, last, digest) = binding
    context = Proof({"line_start": first, "line_end": last, "context_kind": "web_relative_path_constant",
                     "content_sha256": digest}, f"Dışa aktarılan sabit göreli HTTP öneki {base}")
    return route_value(base + suffix), ((target, context),)


def static_request_options(node):
    if node.type != "object":
        return None
    options = {}
    for child in node.named_children:
        if child.is_extra:
            continue
        if child.type == "shorthand_property_identifier":
            key, value = text(child), child
        elif child.type == "pair":
            name = child.child_by_field_name("key")
            if name.type not in {"property_identifier", "string"}:
                return None
            key = text(name) if name.type == "property_identifier" else text(name)[1:-1]
            value = child.child_by_field_name("value")
        else:
            return None
        if key == "__proto__" or key in options or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            return None
        options[key] = value
    return options


def web_verb(callee, args):
    if callee in {"fetch", "window.fetch"}:
        if len(args) == 1:
            return "GET"
        options = static_request_options(args[1]) if len(args) == 2 else None
        if options is None:
            return None
        method = options.get("method")
        if method is None:
            return "GET"
        verb = text(method)[1:-1] if method.type == "string" else ""
        return verb if verb in HTTP_METHODS else None
    post = callee == "axios.post"
    if len(args) > (3 if post else 2):
        return None
    if len(args) == (3 if post else 2):
        options = static_request_options(args[-1])
        if options is None or options.keys() - {"params", "headers", "timeout", "signal", "withCredentials", "responseType"}:
            return None
    return "POST" if post else "GET"


def web_route_handlers(root, source_path):
    match = re.search(rf"(?:^|/)(?:src/)?app(?P<route>{NEXT_API_PATH})(?:/\[(?P<parameter>[A-Za-z_][A-Za-z0-9_]*)\])?"
                      r"/route\.(?:ts|js)$", source_path)
    if match is None:
        return
    route = match["route"]
    properties = {"route_origin": "next_app"}
    if parameter := match["parameter"]:
        properties["route_match"] = route + ENCODED_SEGMENT
        route = f"{route}/[{parameter}]"
    for node in root.named_children:
        declaration = node.child_by_field_name("declaration")
        if (node.type != "export_statement" or declaration is None or declaration.type != "function_declaration"
                or any(child.type == "default" for child in node.children)):
            continue
        name = declaration.child_by_field_name("name")
        verb = text(name)
        if verb in HTTP_METHODS:
            label = f"{verb} {route}"
            yield Entity("endpoint", label, label, proof(name, label),
                         properties | {"http_method": verb, "route": route})


def web_uses_builtin_encoder(root):
    if b"encodeURIComponent" not in root.text:
        return False
    return all(
        node.parent.type == "call_expression" and node.parent.child_by_field_name("function") == node
        for node in nodes(root)
        if node.type in {"identifier", "property_identifier", "shorthand_property_identifier",
                         "shorthand_property_identifier_pattern"} and node.text == b"encodeURIComponent"
    )


def web_encoded_address(node):
    if node.type != "template_string" or len(node.named_children) != 2:
        return None
    prefix, substitution = node.named_children
    if (prefix.type != "string_fragment" or not re.fullmatch(NEXT_API_PATH + "/", text(prefix))
            or substitution.type != "template_substitution" or len(substitution.named_children) != 1):
        return None
    call = substitution.named_children[0]
    function = call.child_by_field_name("function")
    args = call.child_by_field_name("arguments")
    if (call.type != "call_expression" or text(function) != "encodeURIComponent" or args is None
            or len(args.named_children) != 1 or args.named_children[0].type not in {"identifier", "member_expression"}):
        return None
    return route_value(text(prefix)[:-1] + ENCODED_SEGMENT)


def web_query_builders(root):
    constants = {}
    functions = []
    for statement in root.named_children:
        declaration = statement.child_by_field_name("declaration") or statement
        if declaration.type == "function_declaration" and not any(child.type == "async" for child in declaration.children):
            functions.append(declaration)
        elif declaration.type == "lexical_declaration" and declaration.children[0].type == "const":
            for declarator in declaration.named_children:
                name = declarator.child_by_field_name("name")
                route = string_value(declarator.child_by_field_name("value"))
                if name is not None and name.type == "identifier" and route and re.fullmatch(NEXT_API_PATH, route):
                    constants[name.text] = (name, route)
    if not constants or not functions:
        return {}

    uses = defaultdict(list)
    for node in nodes(root):
        if node.type in {"identifier", "shorthand_property_identifier", "shorthand_property_identifier_pattern"}:
            uses[node.text].append(node)

    builders = {}
    for function in functions:
        name = function.child_by_field_name("name")
        body = function.child_by_field_name("body")
        if name is None or body is None or any(
            node != name and (node.parent.type != "call_expression" or node.parent.child_by_field_name("function") != node)
            for node in uses[name.text]
        ):
            continue
        returns = [node for node in nodes(body, boundaries={"arrow_function", "function_expression", "function_declaration",
                                                          "generator_function", "generator_function_declaration",
                                                          "method_definition", "class_declaration"})
                   if node.type == "return_statement"]
        if len(returns) != 1 or len(returns[0].named_children) != 1:
            continue
        template = returns[0].named_children[0]
        if template.type != "template_string" or len(template.named_children) < 2:
            continue
        prefix, query = template.named_children[:2]
        if (prefix.type != "template_substitution" or len(prefix.named_children) != 1
                or query.type != "string_fragment" or not query.text.startswith(b"?")):
            continue
        reference = prefix.named_children[0]
        definition = constants.get(reference.text) if reference.type == "identifier" else None
        if definition is not None:
            binding, route = definition
            if all(node in {binding, reference} for node in uses[reference.text]):
                builders[name.text] = (route, (proof(binding, route), proof(template, route)))
    return builders


def analyze_web(root, result, source_path, exports):
    bindings = web_imports(root, source_path, exports)
    result.entities.extend(web_route_handlers(root, source_path))
    unshadowed_encoder = web_uses_builtin_encoder(root)
    query_builders = web_query_builders(root)
    declarations = defaultdict(list)
    for node in nodes(root):
        if node.type == "function_declaration":
            label = text(node.child_by_field_name("name"))
            if label[:1].isupper() and any(child.type.startswith("jsx_") for child in nodes(node)):
                component = Entity("frontend_component", f"{source_path}#{label}", label, proof(node, label))
                declarations[component.name].append((len(result.entities), node.start_point.column + 1))
                result.entities.append(component)
        if node.type != "call_expression":
            continue
        callee = text(node.child_by_field_name("function"))
        arguments = node.child_by_field_name("arguments")
        if callee not in {"fetch", "window.fetch", "axios.get", "axios.post"}:
            continue
        args = [node for node in arguments.named_children if not node.is_extra] if arguments else []
        route, sources = web_address(args[0], bindings) if args else (None, ())
        encoded_route = web_encoded_address(args[0]) if args and route is None and unshadowed_encoder else None
        route = route or encoded_route
        context = ()
        if route is None and args and args[0].type == "call_expression":
            builder = args[0].child_by_field_name("function")
            if builder is not None and builder.type == "identifier" and builder.text in query_builders:
                route, context = query_builders[builder.text]
        verb = web_verb(callee, args) if args and not any(arg.type == "spread_element" for arg in args) else None
        if route is None or verb is None:
            result.gaps.append("WEB_DYNAMIC_HTTP_UNRESOLVED")
            continue
        address = f"{verb} {route}"
        label = f"{source_path}:{node.start_point.row + 1}:{node.start_point.column + 1} {address}"
        origin = Entity("frontend_component", label, address, proof(node, address),
                        {"http_method": verb, "route": route}, "CANDIDATE",
                        context_proofs=context, source_proofs=sources)
        result.entities.append(origin)
        if encoded_route or re.fullmatch(r"/[A-Za-z0-9_./-]+", route) and not route.startswith("//"):
            result.relations.append(Reference(origin.key, ("http_endpoint", address), "consumes_api", origin.proof,
                                              "REFERENCE"))
        else:
            result.gaps.append("WEB_ROUTE_BINDING_UNRESOLVED")

    for matches in declarations.values():
        if len(matches) == 1:
            continue
        for index, column in matches:
            component = result.entities[index]
            locator = component.proof.locator | {"column_start": column}
            name = f"{component.name}:{locator['line_start']}:{column}"
            result.entities[index] = replace(component, name=name, proof=replace(component.proof, locator=locator))


def analyze_source(body, source_path, *, java_condition_evidence=True, java_import_evidence=True, web_exports=None):
    suffix = source_path.rsplit(".", 1)[-1].lower()
    result = Analysis(f"tree-sitter-{suffix}-v1")
    if len(body) > 2_000_000:
        result.gaps.append("CODE_RESOURCE_LIMIT")
        return result
    root = parse_code(body.encode(), suffix)
    if root.has_error:
        result.gaps.append("CODE_SYNTAX_UNRESOLVED")
    elif suffix == "java":
        analyze_java(root, result, condition_evidence=java_condition_evidence,
                     java_import_evidence=java_import_evidence)
    else:
        analyze_web(root, result, source_path, web_exports or {})
    return result
