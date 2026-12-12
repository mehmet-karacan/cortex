import logging
import re
from collections import defaultdict
from dataclasses import replace

from sqlglot import Dialect, exp, parse
from sqlglot.errors import ParseError, SqlglotError
from sqlglot.tokens import TokenType

from packages.compiler.model import Analysis, Entity, Proof, Reference, identity
from packages.contracts import parse_json


KINDS = {"TABLE": "table", "VIEW": "view", "SEQUENCE": "sequence"}
PLSQL_EXPORT_KINDS = {"PROCEDURE", "FUNCTION", "PACKAGE", "PACKAGE BODY", "TRIGGER"}
STATIC_SQL = (exp.Select, exp.Insert, exp.Update, exp.Delete, exp.Merge)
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


def _plsql_identifier(token):
    return token.token_type == TokenType.IDENTIFIER or (
        token.token_type not in {TokenType.STRING, TokenType.NUMBER, TokenType.RAW_STRING}
        and SAFE_IDENTIFIER.fullmatch(token.text) is not None
        and token.text.upper() not in {"AS", "IS", "BEGIN", "END", "CREATE", "PACKAGE", "FUNCTION", "PROCEDURE"}
    )


def _native_name(tokens, start):
    position, parts = start, []
    while position < len(tokens) and _plsql_identifier(tokens[position]):
        token = tokens[position]
        parts.append(normalized(token.text, token.token_type == TokenType.IDENTIFIER))
        position += 1
        if position >= len(tokens) or tokens[position].token_type != TokenType.DOT:
            return ".".join(parts), position
        position += 1
    return None, position


def _routine_parameters(tokens, position):
    if position >= len(tokens) or tokens[position].token_type != TokenType.L_PAREN:
        return [], position
    position += 1
    groups, current, depth = [], [], 1
    while position < len(tokens):
        token = tokens[position]
        position += 1
        if token.token_type == TokenType.L_PAREN:
            depth += 1
        elif token.token_type == TokenType.R_PAREN:
            depth -= 1
        if depth == 0 or token.token_type == TokenType.COMMA and depth == 1:
            if current:
                groups.append(current)
            current = []
        else:
            current.append(token)
        if depth == 0:
            break
    if depth:
        raise ValueError("ORACLE_SIGNATURE_UNRESOLVED")
    parameters = []
    for group in groups:
        if not _plsql_identifier(group[0]):
            raise ValueError("ORACLE_SIGNATURE_UNRESOLVED")
        name = normalized(group[0].text, group[0].token_type == TokenType.IDENTIFIER)
        mode, dtype = [], []
        for token in group[1:]:
            if token.token_type == TokenType.DEFAULT or token.text == ":=":
                break
            if not dtype and token.text.upper() in {"IN", "OUT", "NOCOPY"}:
                mode.append(token.text.upper())
            elif token.token_type not in {TokenType.L_PAREN, TokenType.R_PAREN, TokenType.STRING, TokenType.SEMICOLON}:
                if not re.fullmatch(r'[A-Za-z0-9_$#%.,"]{1,128}', token.text):
                    raise ValueError("ORACLE_SIGNATURE_UNRESOLVED")
                dtype.append(token.text if token.token_type == TokenType.IDENTIFIER else token.text.upper())
        if not dtype:
            raise ValueError("ORACLE_SIGNATURE_UNRESOLVED")
        parameters.append({"name": name, "mode": " ".join(mode) or "IN", "type": " ".join(dtype)})
    return parameters, position


def _sql_dependencies(statement, owner, source_token, result):
    write = statement.this if isinstance(statement, (exp.Insert, exp.Update, exp.Delete, exp.Merge)) else None
    insert_columns = []
    if isinstance(write, exp.Schema):
        insert_columns = [identifier(column) for column in write.expressions if isinstance(column, exp.Identifier)]
        write = write.this
    aliases = {cte.alias for cte in statement.find_all(exp.CTE)}
    if isinstance(statement, exp.Select):
        # PL/SQL INTO hedefleri yerel değişken veya kayıt alanıdır.
        statement.set("into", None)
    table_names = {}
    for table in statement.find_all(exp.Table):
        if not table.db and table.name in aliases:
            continue
        if not table.db or "@" in table.name:
            result.gaps.append("ORACLE_NAMESPACE_UNRESOLVED")
            continue
        try:
            target = table_key(table)
        except ValueError:
            result.gaps.append("ORACLE_NAMESPACE_UNRESOLVED")
            continue
        table_names[id(table)] = target
        relation = "writes" if table is write else "reads"
        shape = " ".join(insert_columns) if relation == "writes" else ""
        if isinstance(statement, exp.Insert) and relation == "writes" and not insert_columns:
            shape = "konumsal INSERT"
        if relation == "reads" and statement.find(exp.Star):
            shape = "SELECT *"
        excerpt = f"{owner.name} {relation} {target} {shape}".strip()
        proof = Proof({"line_start": source_token.line, "line_end": source_token.line}, excerpt)
        result.relations.append(Reference(owner.key, ("oracle_object", target), relation, proof, "REFERENCE"))
    _statement_columns(statement, write, table_names, insert_columns, owner, source_token, result)


def _statement_columns(statement, write, table_names, insert_columns, owner, token, result):
    def emit(kind, column):
        result.relations.append(Reference(owner.key, ("oracle_column", column), kind,
                                           _token_proof(token, f"{owner.display} {kind} {column}"), "REFERENCE"))

    write_table = table_names.get(id(write))
    if write_table:
        for name in insert_columns:
            emit("writes_column", f"{write_table}.{name}")
    assignments, merge_insert, merge_join = [], [], set()
    if isinstance(statement, (exp.Update, exp.Merge)):
        assignments = statement.expressions if isinstance(statement, exp.Update) else [
            expression for action in statement.find_all(exp.Update) for expression in action.expressions]
    if isinstance(statement, exp.Merge):
        merge_insert = [column for action in statement.find_all(exp.Insert) if isinstance(action.this, exp.Tuple)
                        for column in action.this.expressions if isinstance(column, exp.Column)]
        condition = statement.args.get("on")
        if condition:
            merge_join = {id(column) for column in condition.find_all(exp.Column)}
    write_columns = [item.this for item in assignments if isinstance(item, exp.EQ) and isinstance(item.this, exp.Column)]
    write_columns.extend(merge_insert)
    if write_table:
        for name in dict.fromkeys(identifier(column.this) for column in write_columns if not column.db):
            emit("writes_column", f"{write_table}.{name}")
    query = statement.expression if isinstance(statement, exp.Insert) else statement
    if not isinstance(query, (exp.Select, exp.Update, exp.Delete, exp.Merge)):
        return
    if query.args.get("with_") or any(isinstance(node, (exp.Subquery, exp.SetOperation, exp.Lateral)) for node in query.walk()):
        result.gaps.append("ORACLE_COLUMN_SCOPE_UNRESOLVED")
        return
    alias_index = defaultdict(list)
    tables = list(query.find_all(exp.Table))
    for table in tables:
        alias = table.args.get("alias")
        native = alias.this if alias else table.this
        if isinstance(native, exp.Identifier):
            alias_index[identifier(native)].append(table_names.get(id(table)))

    def column_key(column):
        if column.args.get("db") or column.args.get("catalog") or not isinstance(column.this, exp.Identifier):
            return None
        qualifier = column.args.get("table")
        if qualifier:
            matches = alias_index[identifier(qualifier)]
            table_name = matches[0] if len(matches) == 1 else None
        else:
            table_name = table_names.get(id(tables[0])) if len(tables) == 1 else None
        return f"{table_name}.{identifier(column.this)}" if table_name else None

    handled = set()
    write_nodes = {id(column) for column in write_columns}
    for column in query.find_all(exp.Column):
        if id(column) in write_nodes:
            continue
        key = column_key(column)
        if key is None:
            result.gaps.append("ORACLE_COLUMN_SCOPE_UNRESOLVED")
            continue
        kind = "filters_column" if column.find_ancestor(exp.Where, exp.Having) else (
            "joins_column" if id(column) in merge_join or column.find_ancestor(exp.Join) else "reads_column")
        if (kind, key) not in handled:
            emit(kind, key)
            handled.add((kind, key))
    if not write_table or not insert_columns or not isinstance(query, exp.Select) or len(insert_columns) != len(query.expressions):
        return
    for name, expression in zip(insert_columns, query.expressions):
        if expression.find(exp.Star):
            continue
        sources = [column_key(column) for column in expression.find_all(exp.Column)]
        if None in sources:
            continue
        for source in dict.fromkeys(sources):
            target = f"{write_table}.{name}"
            result.relations.append(Reference(("oracle_column", source), ("oracle_column", target), "transforms_to",
                                               _token_proof(token, f"{owner.display} · {source} → {target}"), "REFERENCE"))


def _word(token):
    if token.token_type in {TokenType.IDENTIFIER, TokenType.STRING, TokenType.RAW_STRING} or token.token_type.name.endswith("_STRING"):
        return ""
    return token.text.upper()


def _token_proof(token, explanation):
    return Proof({"line_start": token.line, "line_end": token.line}, explanation)


def _header_end(tokens, position):
    return next((index for index in range(position, len(tokens))
                 if _word(tokens[index]) in {"AS", "IS", ";", "BEGIN", "END"}), len(tokens))


def _statement_end(tokens, start):
    if start and tokens[start - 1].token_type == TokenType.L_PAREN:
        depth = 1
        for index in range(start, len(tokens)):
            token = tokens[index]
            depth += int(token.token_type == TokenType.L_PAREN) - int(token.token_type == TokenType.R_PAREN)
            if depth == 0:
                return index
            if token.token_type == TokenType.SEMICOLON:
                break
    return next((index for index in range(start, len(tokens))
                 if tokens[index].token_type == TokenType.SEMICOLON), len(tokens))


class _PlsqlScope:
    def __init__(self, text, tokens, result, part):
        self.text, self.tokens, self.result, self.part = text, tokens, result, part

    def member(self, mark, parent, nesting):
        tokens, result = self.tokens, self.result
        cursor = mark + 1
        name, after_name = _native_name(tokens, cursor)
        if not name:
            return cursor
        try:
            parameters, after_parameters = _routine_parameters(tokens, after_name)
        except ValueError:
            result.gaps.append("ORACLE_SIGNATURE_UNRESOLVED")
            return cursor
        end = _header_end(tokens, after_parameters)
        if end == len(tokens) or _word(tokens[end]) not in {"AS", "IS", ";"}:
            result.gaps.append("ORACLE_SIGNATURE_UNRESOLVED")
            return after_parameters
        has_body = _word(tokens[end]) != ";"
        token = tokens[mark]
        native = f"{parent.properties['native_name']}.{name}"
        types = ",".join(parameter["type"] for parameter in parameters)
        disposition = "body" if has_body else ("spec" if self.part == "spec" else "forward")
        signature = f"{native}({types})#{disposition}:{token.line}:{token.col}"
        heading = [(item.token_type.name, item.text if item.token_type == TokenType.IDENTIFIER else item.text.upper())
                   for item in tokens[mark:end]]
        metadata = {"native_name": native, "routine_kind": _word(token), "parameters": parameters,
                    "heading_fingerprint": identity(heading), "declaration_part": disposition,
                    "lexical_depth": nesting, "schema_qualified": parent.properties["schema_qualified"]}
        if after_parameters < end and _word(tokens[after_parameters]) == "RETURN":
            metadata["return_type"] = " ".join(_word(item) or identifier(exp.Identifier(this=item.text, quoted=True))
                                               for item in tokens[after_parameters + 1:end]
                                               if item.token_type == TokenType.IDENTIFIER or _word(item))
        member = Entity("routine", signature, name, _token_proof(token, f"{_word(token)} {native}({types})"), metadata)
        member_index = len(result.entities)
        result.entities.append(member)
        result.relations.append(Reference(parent.key, member.key, "declares", member.proof))
        links_start = len(result.relations)
        if has_body and nesting < 24:
            position, closed = self.region(end + 1, member, True, nesting)
            if not closed:
                # Sınırı belirsiz gövdenin ilişkileri aday kalır.
                _unbound_scope(result, member_index, links_start)
                result.gaps.append("ORACLE_ROUTINE_BOUNDARY_UNRESOLVED")
            elif self.part == "body" and nesting == 1 and metadata["schema_qualified"]:
                result.relations.append(Reference(member.key, routine_spec_key(metadata), "implements", member.proof,
                                                  "REFERENCE"))
            return position
        if has_body:
            _unbound_scope(result, member_index, links_start)
            result.gaps.append("ORACLE_NESTING_LIMIT")
            return len(tokens)
        return end + 1

    def sql(self, index, owner):
        tokens, result = self.tokens, self.result
        end = _statement_end(tokens, index)
        unit = tokens[index:end]
        if any(item.token_type not in {TokenType.STRING, TokenType.IDENTIFIER, TokenType.RAW_STRING}
               and (item.text == "@" or item.token_type == TokenType.PARAMETER) for item in unit):
            result.gaps.append("ORACLE_DB_LINK_UNRESOLVED")
            return end
        if not unit:
            return index + 1
        try:
            clauses = parse(self.text[unit[0].start:unit[-1].end + 1], read="oracle")
            if len(clauses) == 1 and isinstance(clauses[0], STATIC_SQL):
                _sql_dependencies(clauses[0], owner, unit[0], result)
            else:
                result.gaps.append("ORACLE_SQL_LINEAGE_UNRESOLVED")
        except (SqlglotError, RecursionError, ValueError, AttributeError):
            result.gaps.append("ORACLE_SQL_LINEAGE_UNRESOLVED")
        return end

    def call(self, position, owner):
        tokens = self.tokens
        if not _plsql_identifier(tokens[position]):
            return
        name, after = _native_name(tokens, position)
        if (not name or not 1 <= name.count(".") <= 2 or after >= len(tokens)
            or tokens[after].token_type not in {TokenType.L_PAREN, TokenType.SEMICOLON}):
            return
        if tokens[after].token_type == TokenType.L_PAREN:
            depth = 0
            for after, token in enumerate(tokens[after:], start=after):
                depth += int(token.token_type == TokenType.L_PAREN) - int(token.token_type == TokenType.R_PAREN)
                if depth == 0:
                    break
            if depth or after + 1 >= len(tokens) or tokens[after + 1].token_type != TokenType.SEMICOLON:
                return
        self.result.relations.append(Reference(owner.key, ("oracle_callable", name), "calls",
                                               _token_proof(tokens[position], f"{owner.display} → {name}"), "REFERENCE"))

    def region(self, index, owner, declaring, nesting):
        frames = []
        tokens = self.tokens
        while index < len(tokens):
            token = tokens[index]
            word = _word(token)
            if declaring and word in {"PROCEDURE", "FUNCTION"}:
                index = self.member(index, owner, nesting + 1)
                continue
            if word == "DECLARE" and frames and nesting < 24:
                index, closed = self.region(index + 1, owner, True, nesting + 1)
                if not closed:
                    return index, False
                continue
            if word in {"SELECT", "WITH", "INSERT", "UPDATE", "DELETE", "MERGE"}:
                index = max(index + 1, self.sql(index, owner))
                continue
            if word == "EXECUTE":
                self.result.gaps.append("ORACLE_DYNAMIC_SQL_UNRESOLVED")
            if word == "BEGIN":
                declaring = False
                frames.append("BEGIN")
            elif frames and word in {"IF", "CASE", "LOOP"}:
                frames.append(word)
            elif word == "END":
                following = _word(tokens[index + 1]) if index + 1 < len(tokens) else ""
                opened = frames.pop() if frames else None
                if following in {"IF", "CASE", "LOOP"}:
                    if opened != following:
                        return index + 2, False
                    index += 2
                    continue
                if not frames and opened in {None, "BEGIN"}:
                    end = _statement_end(tokens, index)
                    valid = end < len(tokens)
                    if valid and end > index + 1 and owner.properties.get("native_name") and _plsql_identifier(tokens[index + 1]):
                        terminator = normalized(tokens[index + 1].text, tokens[index + 1].token_type == TokenType.IDENTIFIER)
                        expected = owner.display if owner.kind == "routine" and nesting else owner.properties["native_name"].rsplit(".", 1)[-1]
                        valid = terminator == expected
                    return min(end + 1, len(tokens)), valid
                if opened == "CASE":
                    index += 1
                    continue
            if frames and index and _word(tokens[index - 1]) in {"BEGIN", ";", "THEN", "ELSE", "LOOP"}:
                self.call(index, owner)
            index += 1
        return index, False


def _plsql_header(tokens):
    if not tokens or tokens[0].token_type != TokenType.CREATE:
        return None
    start = 1
    while start < len(tokens) and _word(tokens[start]) in {"OR", "REPLACE", "EDITIONABLE", "NONEDITIONABLE"}:
        start += 1
    if start >= len(tokens):
        return None
    kind = _word(tokens[start])
    if kind not in {"PACKAGE", "PROCEDURE", "FUNCTION", "TRIGGER"}:
        return None
    start += 1
    if kind == "PACKAGE" and start < len(tokens) and _word(tokens[start]) == "BODY":
        kind, start = "PACKAGE BODY", start + 1
    return kind, start


def routine_spec_key(properties):
    return "oracle_routine_spec", f"{properties['native_name']}#{properties['heading_fingerprint']}"


def _unbound_scope(result, first_entity, first_link):
    result.entities[first_entity:] = [replace(entity, state="CANDIDATE") for entity in result.entities[first_entity:]]
    result.relations[first_link:] = [link for link in result.relations[first_link:] if link.kind == "declares"]


def _plsql_unit(text, tokens, start, kind):
    result = Analysis("oracle-plsql-v2")
    try:
        name, position = _native_name(tokens, start)
        if not name:
            raise ValueError("ORACLE_IDENTIFIER_UNSUPPORTED")
        qualified = any(token.token_type == TokenType.DOT for token in tokens[start:position])
        parameters, position = _routine_parameters(tokens, position)
    except ValueError as error:
        return Analysis(result.parser, gaps=[str(error)])
    part = {"PACKAGE": "spec", "PACKAGE BODY": "body"}.get(kind)
    signature = f"{name}({','.join(parameter['type'] for parameter in parameters)})" if not part else f"{name}#{part}"
    kind_name = "package" if part else "trigger" if kind == "TRIGGER" else "routine"
    root = Entity(kind_name, signature, name, _token_proof(tokens[start], f"{kind} {signature}"),
                  {"native_name": name, "routine_kind": kind, "parameters": parameters, "declaration_part": part,
                   "schema_qualified": qualified})
    result.entities.append(root)
    opening = _header_end(tokens, position)
    if opening == len(tokens) or _word(tokens[opening]) not in {"AS", "IS", "BEGIN"}:
        return Analysis(result.parser, gaps=["ORACLE_ROUTINE_BODY_UNRESOLVED"])
    cursor = opening if _word(tokens[opening]) == "BEGIN" else opening + 1
    end, closed = _PlsqlScope(text, tokens, result, part).region(cursor, root, True, 0)
    if not closed:
        _unbound_scope(result, 0, 0)
        result.gaps.append("ORACLE_ROUTINE_BOUNDARY_UNRESOLVED")
    elif part == "body" and qualified:
        result.relations.append(Reference(root.key, ("oracle_package_spec", name), "implements", root.proof, "REFERENCE"))
    elif part == "body":
        result.gaps.append("ORACLE_NAMESPACE_UNRESOLVED")
    if end < len(tokens):
        result.gaps.append("ORACLE_MULTIPLE_UNITS_PARTIAL")
    return result


def _plsql(text):
    if not re.search(r"(?i)\b(?:package|procedure|function|trigger)\b", text):
        return None
    try:
        tokens = Dialect.get_or_raise("oracle").tokenize(text)
    except (SqlglotError, RecursionError, ValueError):
        return None
    lines = text.splitlines()
    divisions = [-1, *(index for index, token in enumerate(tokens)
                       if token.token_type == TokenType.SLASH and lines[token.line - 1].strip() == "/"), len(tokens)]
    groups = [tokens[start + 1:end] for start, end in zip(divisions, divisions[1:]) if start + 1 < end]
    heads = [_plsql_header(group) for group in groups]
    if not any(heads):
        return None
    result = Analysis("oracle-plsql-v2")
    units = []
    roots = defaultdict(int)
    seen, repeated = set(), set()
    for group, header in zip(groups, heads):
        if header:
            kind, start = header
            unit = _plsql_unit(text, group, start, kind)
            root = unit.entities[0].key if unit.entities else None
        else:
            start = group[0]
            unit_text = "\n" * (start.line - 1) + text[start.start:group[-1].end + 1]
            unit = analyze_ddl(unit_text, detect_plsql=False)
            root = None
        units.append((root, unit))
        if root:
            roots[root] += 1
    for root, unit in units:
        if root and roots[root] > 1:
            repeated.add(root)
            continue
        for row in unit.entities:
            if row.key in seen:
                repeated.add(row.key)
            seen.add(row.key)
        result.entities.extend(unit.entities)
        result.gaps.extend(unit.gaps)
        result.relations.extend(unit.relations)
    if repeated:
        result.entities[:] = [row for row in result.entities if row.key not in repeated]
        result.relations[:] = [link for link in result.relations if link.origin not in repeated and link.target not in repeated]
        result.gaps.append("ORACLE_MULTIPLE_DECLARATIONS_UNRESOLVED")
    return result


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


def analyze_ddl(text, *, detect_plsql=True):
    result = Analysis("oracle-ddl-v1")
    if len(text) > 2_000_000:
        result.gaps.append("SQL_RESOURCE_LIMIT")
        return result
    if detect_plsql and (plsql := _plsql(text)):
        return plsql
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


def dependency_key(kind, name):
    if kind in PLSQL_EXPORT_KINDS:
        return "oracle_export_unit", f"{kind}:{name}"
    return KINDS[kind], name


def analyze_dependencies(text):
    result = Analysis("oracle-dependencies-v2")
    try:
        data = parse_json(text)
        if set(data) - {"schema", "object", "depends_on", "used_by"}:
            raise ValueError
        schema = normalized(data["schema"])
        owner = data["object"]
        if isinstance(owner, dict):
            if set(owner) != {"name", "type"}:
                raise ValueError
            name = f"{schema}.{normalized(owner['name'])}"
            origin = dependency_key(owner["type"], name)
        else:
            name = f"{schema}.{normalized(owner)}"
            origin = ("*", name)
        for direction in ("depends_on", "used_by"):
            entries = data.get(direction, [])
            if not isinstance(entries, list):
                raise ValueError
            for index, entry in enumerate(entries):
                try:
                    if not isinstance(entry, dict) or set(entry) != {"owner", "name", "type"}:
                        raise ValueError
                    target = f"{normalized(entry['owner'])}.{normalized(entry['name'])}"
                    dependency = dependency_key(entry["type"], target)
                except (KeyError, ValueError, TypeError):
                    result.gaps.append("DEPENDENCY_TARGET_UNRESOLVED")
                    continue
                first, second = origin, dependency
                if direction == "used_by":
                    first, second = second, first
                proof = Proof({"json_pointer": f"/{direction}/{index}"}, f"{first[1]} → {second[1]}")
                result.relations.append(Reference(first, second, "depends_on", proof, "REFERENCE"))
    except (TypeError, KeyError, ValueError, RecursionError):
        return Analysis(result.parser, gaps=["DEPENDENCY_SCHEMA_UNSUPPORTED"])
    return result
