import re
from collections import defaultdict
from dataclasses import replace
from functools import lru_cache

import tree_sitter_java
import tree_sitter_javascript
import tree_sitter_typescript
from tree_sitter import Language, Parser

from packages.compiler.model import Analysis, Entity, Proof, Reference


SPRING = "org.springframework.web.bind.annotation."
METHODS = {f"{name.title()}Mapping": name for name in ("GET", "POST", "PUT", "DELETE", "PATCH")}
ROUTE = re.compile(r"/[A-Za-z0-9_./{}:-]{0,399}")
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


def nodes(root):
    todo = [root]
    while todo:
        node = todo.pop()
        yield node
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


def analyze_java(root, result):
    imports = set()
    import_spans = []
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
    import_proofs = tuple(Proof({"line_start": first, "line_end": last, "context_kind": "java_explicit_imports"},
                               "Açık Java tür içe aktarımları") for first, last in import_spans)
    for unit in root.named_children:
        if unit.type != "class_declaration":
            continue
        label = text(unit.child_by_field_name("name"))
        name = ".".join(filter(None, [namespace, label]))
        entity = Entity("backend_class", name, label, proof(unit, name), context_proofs=import_proofs)
        result.entities.append(entity)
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
            method_entity = Entity("backend_method", signature, label, proof(method, signature))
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


def analyze_source(body, source_path):
    suffix = source_path.rsplit(".", 1)[-1].lower()
    result = Analysis(f"tree-sitter-{suffix}-v1")
    if len(body) > 2_000_000:
        result.gaps.append("CODE_RESOURCE_LIMIT")
        return result
    root = Parser(language(suffix)).parse(body.encode()).root_node
    if root.has_error:
        result.gaps.append("CODE_SYNTAX_UNRESOLVED")
    elif suffix == "java":
        analyze_java(root, result)
    else:
        analyze_web(root, result, source_path)
    return result
