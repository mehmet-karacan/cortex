import logging
import re

from sqlglot import Dialect, exp, parse
from sqlglot.errors import ParseError, SqlglotError
from sqlglot.tokens import TokenType

from packages.compiler.model import Analysis, Entity, Proof, Reference
from packages.contracts import parse_json


KINDS = {"TABLE": "table", "VIEW": "view", "PROCEDURE": "routine", "FUNCTION": "routine",
         "PACKAGE": "routine", "PACKAGE BODY": "routine", "TRIGGER": "routine"}
SAFE_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_$#]*")
ORACLE_IDENTIFIERS = {TokenType.VAR, TokenType.IDENTIFIER}
# SQLGlot'un Command fallback uyarıları ham kaynak içerebilir.
logging.getLogger("sqlglot").disabled = True


def identifier(node):
    if not isinstance(node, exp.Identifier):
        raise ValueError("ORACLE_IDENTIFIER_UNSUPPORTED")
    return normalized(node.name, node.args.get("quoted", False))


def normalized(name, quoted=True):
    if not isinstance(name, str) or not name or len(name) > 128 or not name.isprintable():
        raise ValueError("ORACLE_IDENTIFIER_UNSUPPORTED")
    if not quoted:
        name = name.upper()
    if SAFE_IDENTIFIER.fullmatch(name) and name == name.upper():
        return name
    return '"' + name.replace('"', '""') + '"'


def table_key(table):
    if not isinstance(table, exp.Table) or table.args.get("catalog"):
        raise ValueError("ORACLE_NAMESPACE_UNSUPPORTED")
    nodes = [table.args["db"], table.this] if table.args.get("db") else [table.this]
    return ".".join(identifier(node) for node in nodes)


def _proof(node, excerpt):
    line = node.meta.get("line")
    if not line:
        raise ValueError("ORACLE_LOCATOR_UNSUPPORTED")
    return Proof({"line_start": line, "line_end": line, "column_end": node.meta["col"]}, excerpt)


def _table_elements(tokens):
    prefix = [token.token_type for token in tokens[:4]]
    if prefix[:2] == [TokenType.CREATE, TokenType.TABLE]:
        name_start = 2
    elif (
        prefix == [TokenType.CREATE, TokenType.VAR, TokenType.TEMPORARY, TokenType.TABLE]
        and tokens[1].text.upper() == "GLOBAL"
    ):
        name_start = 4
    else:
        return []
    if name_start >= len(tokens) or tokens[name_start].token_type not in ORACLE_IDENTIFIERS:
        return []
    opening = name_start + 1
    if opening + 2 < len(tokens) and tokens[opening].token_type == TokenType.DOT:
        if tokens[opening + 1].token_type not in ORACLE_IDENTIFIERS:
            return []
        opening += 2
    if opening >= len(tokens) or tokens[opening].token_type != TokenType.L_PAREN:
        return []
    elements = []
    start = opening + 1
    depth = 0
    for index, token in enumerate(tokens[start:], start=start):
        if token.token_type == TokenType.L_PAREN:
            depth += 1
        elif token.token_type == TokenType.R_PAREN:
            if depth == 0:
                return [*elements, (start, index)] if index > start else []
            depth -= 1
        elif token.token_type == TokenType.COMMA and depth == 0:
            if index == start:
                return []
            elements.append((start, index))
            start = index + 1
    return []


def _supplemental_log_group(tokens):
    if len(tokens) < 7 or [t.text.upper() for t in tokens[:3] if t.token_type == TokenType.VAR] != [
        "SUPPLEMENTAL", "LOG", "GROUP",
    ]:
        return False
    if tokens[-1].token_type == TokenType.VAR and tokens[-1].text.upper() == "ALWAYS":
        tokens = tokens[:-1]
    columns = tokens[5:-1]
    return (
        tokens[3].token_type in ORACLE_IDENTIFIERS
        and tokens[4].token_type == TokenType.L_PAREN
        and tokens[-1].token_type == TokenType.R_PAREN
        and len(columns) % 2 == 1
        and all(t.token_type in ORACLE_IDENTIFIERS for t in columns[::2])
        and all(t.token_type == TokenType.COMMA for t in columns[1::2])
    )


def _structural_oracle_ddl(text):
    tokens = Dialect.get_or_raise("oracle").tokenize(text)
    elements = _table_elements(tokens)
    skipped = {index for index, (start, stop) in enumerate(elements) if _supplemental_log_group(tokens[start:stop])}
    last_retained = max((index for index in range(len(elements)) if index not in skipped), default=-1)
    if last_retained < 0:
        return text, []
    edits, gaps = [], set()
    for index, (start, stop) in enumerate(elements):
        element = tokens[start:stop]
        tail = element[-1]
        if index in skipped:
            edits.extend((token.start, token.end + 1) for token in element)
            gaps.add("ORACLE_SUPPLEMENTAL_LOG_UNSUPPORTED")
        elif (
            len(element) >= 3
            and tail.token_type == TokenType.VAR
            and tail.text.upper() == "ENABLE"
        ):
            previous, modifier = element[-2].token_type, element[-3].token_type
            if (
                (previous == TokenType.NULL and modifier == TokenType.NOT)
                or (previous == TokenType.INDEX and modifier == TokenType.USING)
                or (
                    previous == TokenType.R_PAREN
                    and any(
                        token.token_type not in {TokenType.IDENTIFIER, TokenType.STRING}
                        and token.text.upper() in {"CONSTRAINT", "PRIMARY KEY", "CHECK", "REFERENCES", "UNIQUE"}
                        for token in element
                    )
                )
            ):
                edits.append((tail.start, tail.end + 1))
                gaps.add("ORACLE_CONSTRAINT_STATE_UNSUPPORTED")
        separator = tokens[stop]
        if separator.token_type == TokenType.COMMA and (index in skipped or index >= last_retained):
            edits.append((separator.start, separator.end + 1))
    # Boşluklar fiziksel nitelikleri maskelerken kaynak konumlarını korur.
    for start, end in reversed(edits):
        text = text[:start] + re.sub(r"[^\r\n]", " ", text[start:end]) + text[end:]
    return text, sorted(gaps)


def analyze_ddl(text):
    result = Analysis("oracle-ddl-v1")
    if len(text) > 2_000_000:
        result.gaps.append("SQL_RESOURCE_LIMIT")
        return result
    try:
        try:
            units = parse(text, read="oracle")
        except ParseError as error:
            if not any(item.get("highlight", "").upper() in {"ENABLE", "GROUP"} for item in error.errors):
                raise
            normalized_ddl, uncovered = _structural_oracle_ddl(text)
            if not uncovered:
                raise
            units = parse(normalized_ddl, read="oracle")
            result.gaps.extend(uncovered)
    except (SqlglotError, RecursionError, ValueError):
        result.gaps.append("ORACLE_SYNTAX_UNSUPPORTED")
        return result
    for unit in filter(None, units):
        kind = KINDS.get(unit.args.get("kind")) if isinstance(unit, exp.Create) else None
        if not kind:
            result.gaps.append("ORACLE_STATEMENT_UNSUPPORTED")
            continue
        try:
            schema = unit.this if isinstance(unit.this, exp.Schema) else None
            table = schema.this if schema else unit.this
            name = table_key(table)
            key = (kind, name)
            result.entities.append(Entity(kind, name, table.name, _proof(table.this, f"{unit.args['kind']} {name}")))
            if schema and kind == "table":
                for parent in schema.expressions:
                    if isinstance(parent, exp.ColumnDef):
                        column = f"{name}.{identifier(parent.this)}"
                        proof = _proof(parent.this, f"{column} {parent.kind.sql(dialect='oracle')}")
                        entity = Entity("column", column, parent.name, proof)
                        result.entities.append(entity)
                        result.relations.append(Reference(key, entity.key, "contains", proof))
            if kind in {"view", "routine"}:
                result.gaps.append("ORACLE_BODY_LINEAGE_UNRESOLVED")
        except (KeyError, ValueError, AttributeError):
            result.gaps.append("ORACLE_IDENTIFIER_UNSUPPORTED")
    return result


def analyze_dependencies(text):
    result = Analysis("oracle-dependencies-v1")
    try:
        data = parse_json(text)
        if set(data) - {"schema", "object", "depends_on", "used_by"}:
            raise ValueError
        schema = normalized(data["schema"])
        owner = data["object"]
        if isinstance(owner, dict):
            name = f"{schema}.{normalized(owner['name'])}"
            source_kind = KINDS[owner["type"]]
        else:
            name = f"{schema}.{normalized(owner)}"
            source_kind = "*"
        for direction in ("depends_on", "used_by"):
            entries = data.get(direction, [])
            if not isinstance(entries, list):
                raise ValueError
            for index, entry in enumerate(entries):
                try:
                    target = f"{normalized(entry['owner'])}.{normalized(entry['name'])}"
                    target_kind = KINDS[entry["type"]]
                except (KeyError, ValueError, TypeError):
                    result.gaps.append("DEPENDENCY_TARGET_UNRESOLVED")
                    continue
                first, second = (source_kind, name), (target_kind, target)
                if direction == "used_by":
                    first, second = second, first
                proof = Proof({"json_pointer": f"/{direction}/{index}"}, f"{first[1]} → {second[1]}")
                result.relations.append(Reference(first, second, "depends_on", proof, "REFERENCE"))
    except (TypeError, KeyError, ValueError, RecursionError):
        return Analysis("oracle-dependencies-v1", gaps=["DEPENDENCY_SCHEMA_UNSUPPORTED"])
    return result
