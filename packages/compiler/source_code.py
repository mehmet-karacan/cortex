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
ROUTE = re.compile(r"/[A-Za-z0-9_./{}:-]{0,399}")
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


def string_value(node):
    if node is None or node.type not in {"string", "string_literal"}:
        return None
    value = text(node)[1:-1]
    return value if ROUTE.fullmatch(value) and ".." not in value.split("/") and "//" not in value else None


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
        arguments = annotation.child_by_field_name("arguments")
        child = arguments.named_children[0] if arguments and arguments.named_child_count == 1 else None
        if child and child.type == "element_value_pair" and text(child.child_by_field_name("key")) in {"path", "value"}:
            child = child.child_by_field_name("value")
        candidates.append((annotation_name, string_value(child), annotation))
    return candidates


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
        base = "" if not bases else (bases[0][1] if len(bases) == 1 and bases[0][0] == "RequestMapping" else None)
        body = unit.child_by_field_name("body")
        for method in body.named_children:
            if method.type != "method_declaration":
                continue
            label = text(method.child_by_field_name("name"))
            params = method.child_by_field_name("parameters")
            types = [
                text(parameter.child_by_field_name("type")) for parameter in params.named_children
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
            mapping, route, annotation = mappings[0]
            if len(mappings) != 1 or base is None or route is None or mapping not in METHODS:
                result.gaps.append("SPRING_ROUTE_UNRESOLVED")
                continue
            path = base.rstrip("/") + route
            verb = METHODS[mapping]
            address = f"{verb} {path}"
            endpoint = Entity("endpoint", f"{signature} {address}", address, proof(annotation, address),
                              {"http_method": verb, "route": path})
            result.entities.append(endpoint)
            result.relations.append(Reference(endpoint.key, method_entity.key, "routes_to", endpoint.proof))


def analyze_web(root, result, source_path):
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
        args = arguments.named_children if arguments else []
        route = string_value(args[0]) if args else None
        if route is None or len(args) != 1 or callee == "axios.post":
            result.gaps.append("WEB_DYNAMIC_HTTP_UNRESOLVED")
            continue
        address = f"GET {route}"
        label = f"{source_path}:{node.start_point.row + 1}:{node.start_point.column + 1} {address}"
        origin = Entity("frontend_component", label, address, proof(node, address),
                        {"http_method": "GET", "route": route}, "CANDIDATE")
        result.entities.append(origin)
        if re.fullmatch(r"/[A-Za-z0-9_./-]+", route) and not route.startswith("//"):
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


def analyze_source(body, source_path, *, java_condition_evidence=True, java_import_evidence=True):
    suffix = source_path.rsplit(".", 1)[-1].lower()
    result = Analysis(f"tree-sitter-{suffix}-v1")
    if len(body) > 2_000_000:
        result.gaps.append("CODE_RESOURCE_LIMIT")
        return result
    root = Parser(language(suffix)).parse(body.encode()).root_node
    if root.has_error:
        result.gaps.append("CODE_SYNTAX_UNRESOLVED")
    elif suffix == "java":
        analyze_java(root, result, condition_evidence=java_condition_evidence,
                     java_import_evidence=java_import_evidence)
    else:
        analyze_web(root, result, source_path)
    return result
