"""Cortex kaynak alımında sözdizimiyle kanıtlanan çalışma zamanı referansları."""
from collections import defaultdict
import re

from packages.compiler.source_code import nodes, parse_code


ASSIGNMENTS = {
    "assignment_expression": ("left", "right"),
    "variable_declarator": ("name", "value"),
}
WRITES = {
    **{kind: fields[0] for kind, fields in ASSIGNMENTS.items()},
    "assignment_pattern": "left", "augmented_assignment_expression": "left",
    "update_expression": "argument", "pair": "key", "public_field_definition": "name",
    "field_definition": "property", "method_definition": "name", "method_declaration": "name",
    "function_declaration": "name", "class_declaration": "name",
}
CALLABLES = {
    "method_declaration", "constructor_declaration", "method_definition",
    "function_declaration", "function_expression", "arrow_function",
}
NAMES = {"identifier", "type_identifier", "property_identifier", "field_identifier",
         "shorthand_property_identifier_pattern"}
MEMBER = re.compile(rb"[\w$]+(?:\.[\w$]+)+")
QUOTES = b"'\""
TYPE_DECLARATIONS = {"property_signature", "required_parameter", "optional_parameter"}
TYPE_NODES = {"type_annotation", "union_type", "predefined_type", "literal_type", "undefined", "null"}
READERS = {(b"next-auth/react", b"getCsrfToken"), (b"next-auth/jwt", b"getToken")}
SERVLET_TYPES = {b"jakarta.servlet.http.HttpServletRequest", b"javax.servlet.http.HttpServletRequest"}


def runtime_references_only(source, suffix, indicator):
    root = parse_code(source.encode(), suffix)
    if root.has_error or "\x00" in source:
        return False
    servlet_types = SERVLET_TYPES
    if suffix == "java" and any(
        child.type == "import_declaration" and re.fullmatch(rb"import\s+(?:javax|jakarta)\.servlet\.http\.HttpServletRequest\s*;", child.text)
        for child in root.named_children
    ):
        servlet_types = servlet_types | {b"HttpServletRequest"}

    verified = set()
    verified_match = False
    references = set()
    receivers = set()
    calls = []
    previous_end = byte_end = 0
    for match in indicator.finditer(source):
        byte_start = byte_end + len(source[previous_end:match.start()].encode())
        byte_end = byte_start + len(match[0].encode())
        previous_end = match.end()
        node = root.descendant_for_byte_range(byte_start, byte_end)
        while node is not None and node.type not in ASSIGNMENTS.keys() | TYPE_DECLARATIONS | {"binary_expression", "pair"}:
            node = node.parent
        if node is None:
            return False
        if _type_only(node, byte_start, byte_end, match[1]) or _null_comparison(node, byte_start, byte_end):
            verified_match = True
            continue
        if node.type == "pair" and match[1] == ":":
            target, value = (node.child_by_field_name(field) for field in ("key", "value"))
            if (target is None or value is None or not target.start_byte <= byte_start < target.end_byte
                    or value.start_byte != byte_end or value.type != "identifier"
                    or not _is_parameter(value, value.text)):
                return False
            verified_match = True
            verified.add(node)
            references.add(value.text)
            continue
        if match[1] != "=" or node.type not in ASSIGNMENTS:
            return False
        target, value = (node.child_by_field_name(field) for field in ASSIGNMENTS[node.type])
        if (target is None or value is None or not target.start_byte <= byte_start < target.end_byte
                or value.start_byte != byte_end):
            return False
        if suffix == "java":
            if not _java_reference(value, receivers, servlet_types):
                return False
        else:
            if value.type == "await_expression" and len(value.named_children) == 1:
                value = value.named_children[0]
            if value.type == "call_expression":
                calls.append(value)
            elif not _web_reference(value):
                return False
        verified.add(node)
        verified_match = True
        references.update(part.text for part in nodes(value) if part.type in NAMES)
    if not verified_match:
        return False

    writes = defaultdict(list)
    imports = defaultdict(set)
    for node in nodes(root):
        if node.type == "variable_declarator" and node.child_by_field_name("value") is None:
            continue
        if node.type in WRITES:
            target = node.child_by_field_name(WRITES[node.type])
            if target is not None:
                for part in nodes(target):
                    if part.type in NAMES or part.type == "string":
                        writes[part.text.strip(QUOTES)].append(node)
        if node.type == "import_specifier":
            name = node.child_by_field_name("name")
            local = node.child_by_field_name("alias") or name
            module = node.parent.parent.parent.child_by_field_name("source")
            if local is not None and module is not None:
                imports[local.text].add((module.text[1:-1], name.text))

    if not all(_web_call(value, imports) for value in calls):
        return False
    for receiver in receivers:
        declarations = writes[receiver]
        if not declarations or not all(_external_empty_constructor(node, writes) for node in declarations):
            return False
        verified.update(declarations)
    return all(node in verified for name in references for node in writes[name])


def _type_only(node, start, end, operator):
    if node.type not in TYPE_DECLARATIONS or operator != ":":
        return False
    target = node.child_by_field_name("name") or node.child_by_field_name("pattern")
    value = node.child_by_field_name("type")
    return (target is not None and target.start_byte <= start < target.end_byte and value is not None
            and value.start_byte < end <= value.end_byte and node.child_by_field_name("value") is None
            and all(part.type in TYPE_NODES for part in nodes(value)))


def _null_comparison(node, start, end):
    if node.type != "binary_expression":
        return False
    left, operator, right = (node.child_by_field_name(field) for field in ("left", "operator", "right"))
    return (left is not None and left.start_byte <= start < left.end_byte and operator is not None
            and operator.type in {"==", "==="} and end == operator.start_byte + 1
            and right is not None and right.type in {"null", "null_literal"})


def _parameter_binding(value, name):
    scope = value.parent
    while scope is not None:
        if scope.type in CALLABLES:
            params = scope.child_by_field_name("parameters")
            bare = scope.child_by_field_name("parameter")
            if bare is not None and bare.type == "identifier" and bare.text == name:
                return bare
            for param in params.named_children if params is not None else ():
                binding = (param.child_by_field_name("name") or param.child_by_field_name("pattern")
                           or param.child_by_field_name("left") or param)
                if binding.type == "identifier" and binding.text == name:
                    return param
        scope = scope.parent
    return None


def _is_parameter(value, name, *, types=None):
    param = _parameter_binding(value, name)
    if param is None or param.type == "assignment_pattern" or param.child_by_field_name("value") is not None:
        return False
    kind = param.child_by_field_name("type")
    return types is None or kind is not None and kind.text in types


def _java_reference(value, receivers, servlet_types):
    if value.type == "identifier":
        return _is_parameter(value, value.text)
    if value.type != "method_invocation":
        return False
    receiver = value.child_by_field_name("object")
    args = value.child_by_field_name("arguments")
    if receiver is None or receiver.type != "identifier" or args is None or not args.named_children:
        return False
    method = value.child_by_field_name("name")
    if method is not None and method.text == b"getHeader":
        return (len(args.named_children) == 1
                and args.named_children[0].type == "field_access"
                and MEMBER.fullmatch(args.named_children[0].text) is not None
                and _is_parameter(receiver, receiver.text, types=servlet_types))
    if not all(arg.type == "identifier" and _is_parameter(arg, arg.text) for arg in args.named_children):
        return False
    receivers.add(receiver.text)
    return True


def _external_empty_constructor(declaration, writes):
    if declaration.type != "variable_declarator":
        return False
    value = declaration.child_by_field_name("value")
    if value is None or value.type != "object_creation_expression":
        return False
    args = value.child_by_field_name("arguments")
    kind = value.child_by_field_name("type")
    return (kind is not None and kind.type == "type_identifier" and not writes[kind.text]
            and args is not None and not args.named_children and value.named_child_count == 2)


def _web_reference(value):
    if value.type == "binary_expression":
        left, operator, right = (value.child_by_field_name(field) for field in ("left", "operator", "right"))
        return (operator is not None and operator.type in {"??", "||"} and left is not None and right is not None
                and _environment_member(left) and _environment_member(right))
    if value.type == "member_expression" and MEMBER.fullmatch(value.text):
        return _environment_member(value) or _is_parameter(value, value.text.split(b".", 1)[0])
    return False


def _environment_member(value):
    return value.type == "member_expression" and re.fullmatch(rb"process\.env\.[\w$]+", value.text) is not None


def _web_call(value, imports):
    function = value.child_by_field_name("function")
    args = value.child_by_field_name("arguments")
    if function is None or function.type != "identifier" or args is None or len(imports[function.text]) != 1:
        return False
    if _parameter_binding(function, function.text) is not None:
        return False
    module, name = next(iter(imports[function.text]))
    if (module, name) in READERS:
        if name == b"getCsrfToken":
            return not args.named_children
        return (len(args.named_children) == 1 and args.named_children[0].type == "object"
                and len(args.named_children[0].named_children) == 1
                and _request_argument(args.named_children[0].named_children[0]))
    if len(args.named_children) != 1:
        return False
    callback = args.named_children[0]
    body = callback.child_by_field_name("body")
    return (callback.type == "arrow_function" and body is not None and body.type == "member_expression"
            and MEMBER.fullmatch(body.text) is not None and _is_parameter(body, body.text.split(b".", 1)[0]))


def _request_argument(node):
    if node.type == "shorthand_property_identifier" and node.text == b"req":
        return _is_parameter(node, node.text)
    key = node.child_by_field_name("key")
    value = node.child_by_field_name("value")
    return (node.type == "pair" and key is not None and key.text == b"req"
            and value is not None and value.type == "identifier" and _is_parameter(value, value.text))
