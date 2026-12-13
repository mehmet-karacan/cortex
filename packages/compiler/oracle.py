import logging
import re
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, replace

from sqlglot import Dialect, exp, parse
from sqlglot.errors import ParseError, SqlglotError
from sqlglot.tokens import TokenType

from packages.compiler.model import Analysis, Entity, Proof, Reference, identity
from packages.contracts import parse_json


KINDS = {"TABLE": "table", "VIEW": "view", "SEQUENCE": "sequence", "INDEX": "index", "SYNONYM": "synonym"}
PLSQL_EXPORT_KINDS = {"PROCEDURE", "FUNCTION", "PACKAGE", "PACKAGE BODY", "TRIGGER"}
STATIC_SQL = (exp.Select, exp.Union, exp.Insert, exp.Update, exp.Delete, exp.Merge)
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


@dataclass(frozen=True)
class _ColumnInput:
    name: str
    table: exp.Table
    column: exp.Identifier
    via: tuple[exp.Identifier, ...] = ()


@dataclass
class _SqlSource:
    node: exp.Expression
    alias: str | None
    table: str | None = None
    outputs: dict | None = None


@dataclass(frozen=True)
class _Projection:
    name: str | None
    inputs: tuple[_ColumnInput, ...] | None


class _SqlLineage:
    def __init__(self, owner, first, last, breaks, result):
        self.owner, self.first, self.last, self.result = owner, first, last, result
        self.schema = owner.properties.get("schema_name")
        self.line_start = 1 + bisect_right(breaks, first.start)
        self.line_end = 1 + bisect_right(breaks, last.end)

    def gap(self, code="ORACLE_COLUMN_SCOPE_UNRESOLVED"):
        if code not in self.result.gaps:
            self.result.gaps.append(code)

    def locator(self, clause, **nodes):
        return {"line_start": self.line_start, "line_end": self.line_end,
                "sql_start": self.first.start, "sql_end": self.last.end + 1, "clause": clause,
                **{key: self.first.start + node.meta["start"] for key, node in nodes.items()}}

    def emit(self, kind, target, clause, binding=None, reference=None, destination=None, shape=""):
        nodes = {}
        if binding:
            nodes.update(source_column=binding.column, source_table=binding.table.this)
        if reference is not None:
            nodes["column_reference"] = reference
        if destination:
            nodes.update(target_column=destination.column, target_table=destination.table.this)
        if any("start" not in node.meta for node in nodes.values()):
            self.gap()
            return
        locator = self.locator(clause, **nodes)
        if binding:
            locator["source_binding"] = "explicit_schema" if binding.table.db else "declaring_schema"
            if binding.via:
                if any("start" not in node.meta for node in binding.via):
                    self.gap()
                    return
                locator["source_references"] = [self.first.start + node.meta["start"] for node in binding.via]
        if destination:
            locator["target_binding"] = "explicit_schema" if destination.table.db else "declaring_schema"
        origin = ("oracle_column", binding.name) if destination else self.owner.key
        category = "oracle_object" if kind in {"reads", "writes"} else "oracle_column"
        if destination:
            target = destination.name
            excerpt = f"{self.owner.display} · {binding.name} → {target}"
        else:
            excerpt = f"{self.owner.name} {kind} {target} {shape}".strip()
        self.result.relations.append(Reference(origin, (category, target), kind, Proof(locator, excerpt), "REFERENCE"))

    def source(self, node, ctes, *, write=False, shape=""):
        alias_node = node.args.get("alias")
        alias = alias_node.this if isinstance(alias_node, exp.TableAlias) else node.this
        name = identifier(alias) if isinstance(alias, exp.Identifier) else None
        if (any(node.args.get(key) for key in ("pivots", "sample", "laterals", "joins")) or
            alias_node and alias_node.args.get("columns")):
            self.gap()
            return _SqlSource(node, name)
        if isinstance(node, exp.Table) and isinstance(node.this, exp.Identifier):
            native = identifier(node.this)
            if not node.db and native in ctes and not write:
                return _SqlSource(node, name, outputs=ctes[native])
            if node.catalog or "@" in node.name or not (node.db or self.schema) or not node.db and native in ctes:
                self.gap("ORACLE_NAMESPACE_UNRESOLVED")
                return _SqlSource(node, name)
            table = table_key(node) if node.db else f"{self.schema}.{native}"
            self.emit("writes" if write else "reads", table, "target" if write else "source", shape=shape)
            return _SqlSource(node, name, table=table)
        if isinstance(node, exp.Subquery) and not write:
            projections = self.select(node.this, ctes)
            return _SqlSource(node, name, outputs=self.outputs(projections))
        self.gap()
        return _SqlSource(node, name)

    @staticmethod
    def outputs(projections):
        output = {}
        for projection in projections:
            if projection.name:
                output[projection.name] = projection.inputs if projection.name not in output else None
        return output

    def resolve(self, column, sources, *, require_qualifier=False):
        if column.catalog or not isinstance(column.this, exp.Identifier):
            return None
        if column.table:
            name = identifier(column.args["table"])
            matches = [source for source in sources if source.alias == name]
        else:
            matches = sources if not require_qualifier else []
        if len(matches) != 1:
            return None
        source = matches[0]
        name = identifier(column.this)
        if column.db and (not source.table or source.node.args.get("alias")
                          or source.table != f'{identifier(column.args["db"])}.{source.alias}'):
            return None
        if source.table:
            return (_ColumnInput(f"{source.table}.{name}", source.node, column.this),)
        matches = source.outputs.get(name) if source.outputs is not None else None
        return tuple(replace(binding, via=(*binding.via, column.this)) for binding in matches) if matches is not None else None

    def expression(self, node, sources, ctes, *, clause, kind, require_qualifier=False):
        inputs, complete = [], True
        pending = [node]
        while pending:
            term = pending.pop()
            if isinstance(term, exp.Column):
                found = self.resolve(term, sources, require_qualifier=require_qualifier)
                if found is None:
                    self.gap()
                    complete = False
                    continue
                for binding in found:
                    self.emit(kind, binding.name, clause, binding, term.this)
                inputs.extend(found)
            elif isinstance(term, exp.Subquery):
                columns = self.select(term.this, ctes, nested=True)
                if len(columns) != 1 or columns[0].inputs is None:
                    self.gap()
                    complete = False
                else:
                    inputs.extend(columns[0].inputs)
            elif isinstance(term, (exp.Query, exp.Star, exp.Dot)):
                self.gap()
                complete = False
            else:
                pending.extend(reversed(list(term.iter_expressions())))
        return tuple(dict.fromkeys(inputs)) if complete else None

    def select(self, query, ctes, *, nested=False):
        if not isinstance(query, (exp.Select, exp.Union)) or any(query.args.get(key) for key in ("laterals", "connect", "match")):
            self.gap()
            return []
        ctes = self.ctes(query, ctes)
        if isinstance(query, exp.Union):
            left, right = (self.select(arm, ctes, nested=nested) for arm in (query.this, query.expression))
            if len(left) == len(right) and left:
                return [_Projection(a.name, a.inputs + b.inputs if a.inputs is not None and b.inputs is not None else None)
                        for a, b in zip(left, right)]
            self.gap()
            return []
        from_ = query.args.get("from_")
        sources = [self.source(from_.this, ctes)] if from_ else []
        for join in query.args.get("joins") or ():
            sources.append(self.source(join.this, ctes))
            if join.args.get("using") or join.args.get("method") == "NATURAL":
                self.gap()
            if on := join.args.get("on"):
                self.expression(on, sources, ctes, clause="join_on", kind="joins_column", require_qualifier=nested)
        expressions = []
        for entry in query.expressions:
            alias = entry.args.get("alias") if isinstance(entry, exp.Alias) else None
            term = entry.this if alias else entry
            label = alias if alias else term.this if isinstance(term, exp.Column) else None
            name = identifier(label) if isinstance(label, exp.Identifier) else None
            inputs = self.expression(term, sources, ctes, clause="projection", kind="reads_column",
                                     require_qualifier=nested)
            expressions.append(_Projection(name, inputs))
        if where := query.args.get("where"):
            self.where(where.this, sources, ctes, require_qualifier=nested)
        for key, kind in (("having", "filters_column"), ("group", "reads_column")):
            if node := query.args.get(key):
                self.expression(node, sources, ctes, clause=key, kind=kind, require_qualifier=nested)
        if any(isinstance(entry, exp.Star) or isinstance(entry, exp.Column) and entry.is_star for entry in query.expressions):
            return []
        return expressions

    def ctes(self, query, inherited):
        with_clause = query.args.get("with_")
        if not with_clause:
            return inherited
        # CTE adları fiziksel tabloları gölgeler. Yalnız sıralı, özyinelemesiz tanımlar çözülür.
        declared = {identifier(item.args["alias"].this): None for item in with_clause.expressions}
        ctes = inherited | declared
        if with_clause.args.get("recursive") or len(declared) != len(with_clause.expressions):
            self.gap()
            return ctes
        for item in with_clause.expressions:
            alias = item.args["alias"]
            if alias.args.get("columns"):
                self.gap()
            else:
                ctes[identifier(alias.this)] = self.outputs(self.select(item.this, ctes))
        return ctes

    def where(self, node, sources, ctes, *, require_qualifier=False):
        if isinstance(node, (exp.And, exp.Paren)):
            for term in node.iter_expressions():
                self.where(term, sources, ctes, require_qualifier=require_qualifier)
            return
        is_join = (isinstance(node, exp.EQ) and isinstance(node.this, exp.Column) and isinstance(node.expression, exp.Column)
                   and node.this.table and node.expression.table
                   and identifier(node.this.args["table"]) != identifier(node.expression.args["table"]))
        if is_join:
            is_join = all(self.resolve(term, sources, require_qualifier=True) for term in (node.this, node.expression))
        clause, kind = ("where_join", "joins_column") if is_join else ("where", "filters_column")
        self.expression(node, sources, ctes, clause=clause, kind=kind, require_qualifier=require_qualifier)

    def write(self, dest, column, sources, clause, *, value=None, inputs=None):
        if not dest.table or not isinstance(column, (exp.Column, exp.Identifier)):
            self.gap()
            return
        if isinstance(column, exp.Column):
            resolved = self.resolve(column, [dest])
            if not resolved:
                self.gap()
                return
            target = resolved[0]
        else:
            target = _ColumnInput(f"{dest.table}.{identifier(column)}", dest.node, column)
        self.emit("writes_column", target.name, clause, target, target.column)
        if value is not None:
            inputs = self.expression(value, sources, {}, clause=clause, kind="reads_column")
        for binding in inputs or ():
            self.emit("transforms_to", target.name, clause, binding, destination=target)

    def statement(self, statement):
        if isinstance(statement, (exp.Select, exp.Union)):
            self.select(statement, {})
            return
        if (any(statement.args.get(key) for key in ("with_", "from_", "joins"))
            or statement.args.get("using") and not isinstance(statement, exp.Merge)):
            self.gap()
            return
        write = statement.this
        insert_columns = []
        if isinstance(write, exp.Schema):
            insert_columns = write.expressions
            write = write.this
        shape = " ".join(identifier(column) for column in insert_columns)
        if isinstance(statement, exp.Insert) and not insert_columns:
            shape = "konumsal INSERT"
        dest = self.source(write, {}, write=True, shape=shape)
        if isinstance(statement, exp.Insert):
            projections = self.select(statement.expression, {}) if isinstance(statement.expression, exp.Query) else []
            if not insert_columns or projections and len(projections) != len(insert_columns):
                self.gap()
            for index, column in enumerate(insert_columns):
                value = projections[index].inputs if len(projections) == len(insert_columns) else None
                self.write(dest, column, [], "insert_select" if projections else "insert_values", inputs=value)
            return
        sources = [dest]
        if isinstance(statement, exp.Merge):
            sources.append(self.source(statement.args["using"], {}))
            self.expression(statement.args["on"], sources, {}, clause="merge_on", kind="joins_column")
            for when in statement.args["whens"].expressions:
                if condition := when.args.get("condition"):
                    self.expression(condition, sources, {}, clause="merge_when", kind="filters_column")
                action = when.args["then"]
                if isinstance(action, exp.Update):
                    self.assignments(dest, action, sources, "merge_update")
                elif isinstance(action, exp.Insert):
                    columns, values = action.this, action.expression
                    if not isinstance(columns, exp.Tuple) or not isinstance(values, exp.Tuple) or len(columns.expressions) != len(values.expressions):
                        self.gap()
                        continue
                    for column, value in zip(columns.expressions, values.expressions):
                        self.write(dest, column, sources, "merge_insert", value=value)
                else:
                    self.gap()
            return
        if isinstance(statement, exp.Update):
            self.assignments(dest, statement, sources, "update_set")
        if where := statement.args.get("where"):
            self.where(where.this, sources, {})

    def assignments(self, dest, action, sources, clause):
        for item in action.expressions:
            if isinstance(item, exp.EQ):
                self.write(dest, item.this, sources, clause, value=item.expression)
            else:
                self.gap()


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


IMMEDIATE_KEYWORD = re.compile(r"\s*(?P<keyword>IMMEDIATE)\b", re.IGNORECASE | re.ASCII)


class _PlsqlScope:
    def __init__(self, text, tokens, result, part):
        self.text, self.tokens, self.result, self.part = text, tokens, result, part
        self.breaks = [match.end() for match in re.finditer(r"\r\n?|\n", text)]
        self.dynamic = defaultdict(list)

    def dynamic_site(self, index, owner):
        token = self.tokens[index]
        start = token.end + 1
        # Oracle komut tokenlayıcısı kalan satırı tek STRING olarak verir. Yalnız sabit başlık okunur.
        if not (match := IMMEDIATE_KEYWORD.match(self.text, start, start + 128)):
            return
        proofs = self.dynamic[owner.key]
        if len(proofs) >= 64:
            self.result.gaps.append("ORACLE_DYNAMIC_SITE_LIMIT")
            return
        line_end = bisect_right(self.breaks, match.start("keyword")) + 1
        proof = Proof({"line_start": token.line, "line_end": line_end,
                       "context_kind": "oracle_dynamic_sql"},
                      "Dinamik SQL hedefi statik olarak çözülemedi.")
        if proof not in proofs:
            proofs.append(proof)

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
                    "lexical_depth": nesting, "schema_qualified": parent.properties["schema_qualified"],
                    "schema_name": parent.properties.get("schema_name")}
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
        if any("@" in _word(item) or item.token_type == TokenType.PARAMETER for item in unit):
            result.gaps.append("ORACLE_DB_LINK_UNRESOLVED")
            return end
        if not unit:
            return index + 1
        try:
            clauses = parse(self.text[unit[0].start:unit[-1].end + 1], read="oracle")
            if len(clauses) == 1 and isinstance(clauses[0], STATIC_SQL):
                statement = Analysis(result.parser)
                _SqlLineage(owner, unit[0], unit[-1], self.breaks, statement).statement(clauses[0])
                result.relations.extend(statement.relations)
                result.gaps.extend(statement.gaps)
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
                self.dynamic_site(index, owner)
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
        if not name or position - start not in {1, 3}:
            raise ValueError("ORACLE_IDENTIFIER_UNSUPPORTED")
        qualified = position == start + 3 and tokens[start + 1].token_type == TokenType.DOT
        schema = normalized(tokens[start].text, tokens[start].token_type == TokenType.IDENTIFIER) if qualified else None
        parameters, position = _routine_parameters(tokens, position)
    except ValueError as error:
        return Analysis(result.parser, gaps=[str(error)])
    part = {"PACKAGE": "spec", "PACKAGE BODY": "body"}.get(kind)
    signature = f"{name}({','.join(parameter['type'] for parameter in parameters)})" if not part else f"{name}#{part}"
    kind_name = "package" if part else "trigger" if kind == "TRIGGER" else "routine"
    root = Entity(kind_name, signature, name, _token_proof(tokens[start], f"{kind} {signature}"),
                  {"native_name": name, "routine_kind": kind, "parameters": parameters, "declaration_part": part,
                   "schema_qualified": qualified, "schema_name": schema})
    result.entities.append(root)
    opening = _header_end(tokens, position)
    if opening == len(tokens) or _word(tokens[opening]) not in {"AS", "IS", "BEGIN"}:
        return Analysis(result.parser, gaps=["ORACLE_ROUTINE_BODY_UNRESOLVED"])
    cursor = opening if _word(tokens[opening]) == "BEGIN" else opening + 1
    scopes = _PlsqlScope(text, tokens, result, part)
    end, closed = scopes.region(cursor, root, True, 0)
    if not closed:
        _unbound_scope(result, 0, 0)
        result.gaps.append("ORACLE_ROUTINE_BOUNDARY_UNRESOLVED")
    elif part == "body" and qualified:
        result.relations.append(Reference(root.key, ("oracle_package_spec", name), "implements", root.proof, "REFERENCE"))
    elif part == "body":
        result.gaps.append("ORACLE_NAMESPACE_UNRESOLVED")
    if end < len(tokens):
        result.gaps.append("ORACLE_MULTIPLE_UNITS_PARTIAL")
    if scopes.dynamic:
        result.entities[:] = [replace(entity, context_proofs=tuple(scopes.dynamic[entity.key]))
                              if entity.state == "VERIFIED" and entity.key in scopes.dynamic else entity
                              for entity in result.entities]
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


def _constraint_state_start(element):
    state = len(element) - 1
    tail = element[state]
    if tail.token_type == TokenType.VAR and tail.text.upper() in {"VALIDATE", "NOVALIDATE"}:
        state -= 1
    if (state < 2 or element[state].token_type != TokenType.VAR
            or element[state].text.upper() not in {"DISABLE", "ENABLE"}):
        return None
    previous, modifier = element[state - 1].token_type, element[state - 2].token_type
    if (
        (previous == TokenType.NULL and modifier == TokenType.NOT)
        or (previous == TokenType.INDEX and modifier == TokenType.USING)
        or (
            previous == TokenType.R_PAREN
            and any(
                token.token_type not in {TokenType.IDENTIFIER, TokenType.STRING}
                and token.text.upper() in {"CONSTRAINT", "PRIMARY KEY", "CHECK", "REFERENCES", "UNIQUE"}
                for token in element[:state]
            )
        )
    ):
        return element[state].start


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
        if index in skipped:
            edits.extend((token.start, token.end + 1) for token in element)
            gaps.add("ORACLE_SUPPLEMENTAL_LOG_UNSUPPORTED")
        elif (state := _constraint_state_start(element)) is not None:
            edits.append((state, element[-1].end + 1))
            gaps.add("ORACLE_CONSTRAINT_STATE_UNSUPPORTED")
        separator = tokens[stop]
        if separator.token_type == TokenType.COMMA and (index in skipped or index >= last_retained):
            edits.append((separator.start, separator.end + 1))
    # Boşluklar fiziksel nitelikleri maskelerken kaynak konumlarını korur.
    for start, end in reversed(edits):
        text = text[:start] + re.sub(r"[^\r\n]", " ", text[start:end]) + text[end:]
    return text, sorted(gaps)


def _table_without_storage_attributes(text):
    tokens = Dialect.get_or_raise("oracle").tokenize(text)
    elements = _table_elements(tokens)
    if not elements:
        return text
    closing = elements[-1][1]
    tail = tokens[closing + 1:]
    if tail and tail[-1].token_type == TokenType.SEMICOLON:
        tail = tail[:-1]
    words = [_word(token) for token in tail]
    if len(words) < 3 or words[:2] != ["SEGMENT", "CREATION"] or words[2] not in {"IMMEDIATE", "DEFERRED"}:
        return text
    position = 3
    while position < len(tail):
        name = words[position]
        value = tail[position + 1] if position + 1 < len(tail) else None
        if name in {"LOGGING", "NOLOGGING", "NOCOMPRESS"}:
            position += 1
        elif (name in {"PCTFREE", "PCTUSED", "INITRANS", "MAXTRANS"} and value
              and value.token_type == TokenType.NUMBER and value.text.isascii() and value.text.isdecimal()):
            position += 2
        elif name == "TABLESPACE" and value and _plsql_identifier(value):
            position += 2
        else:
            return text
    return text[:tokens[closing].end + 1]


def definition_excerpt(lines, proof):
    start = proof.locator.get("line_start", 1)
    if not 1 <= start <= len(lines):
        return None
    selected = lines[start - 1:start + 10]
    excerpt = "\n".join(selected)[:2000].strip()
    return Proof({"line_start": start, "line_end": start + excerpt.count("\n"), "ddl_excerpt": True}, excerpt) if excerpt else None


def _named_oracle_object(text):
    tokens = Dialect.get_or_raise("oracle").tokenize(text)
    if not tokens or tokens[0].token_type != TokenType.CREATE:
        return None
    start = 1
    while start < len(tokens) and _word(tokens[start]) in {
        "OR", "REPLACE", "EDITIONABLE", "NONEDITIONABLE", "UNIQUE", "BITMAP",
    }:
        start += 1
    if start >= len(tokens) or _word(tokens[start]) not in {"INDEX", "SYNONYM"}:
        return None
    kind = _word(tokens[start])
    result = Analysis("oracle-ddl-v2")
    name, end = _native_name(tokens, start + 1)
    separator = "ON" if kind == "INDEX" else "FOR"
    if not name or end - start - 1 not in {1, 3} or end >= len(tokens) or _word(tokens[end]) != separator:
        result.gaps.append("ORACLE_IDENTIFIER_UNSUPPORTED")
        return result
    target, stop = _native_name(tokens, end + 1)
    remainder = [token for token in tokens[stop:] if token.token_type != TokenType.SEMICOLON]
    supported = (
        bool(remainder) and remainder[0].token_type == TokenType.L_PAREN
        and all(token.token_type != TokenType.CREATE for token in remainder)
        if kind == "INDEX" else not remainder
    )
    if not target or stop - end - 1 not in {1, 3} or not supported:
        result.gaps.append("ORACLE_OBJECT_TARGET_UNSUPPORTED")
        return result
    proof = Proof({"line_start": tokens[start].line, "line_end": tokens[stop - 1].line},
                  f"{kind} {name} {separator} {target}")
    entity = Entity(KINDS[kind], name, tokens[end - 1].text, proof)
    result.entities.append(entity)
    if kind == "INDEX":
        if stop - end - 1 == 1 and end - start - 1 == 3:
            target = f"{normalized(tokens[start + 1].text, tokens[start + 1].token_type == TokenType.IDENTIFIER)}.{target}"
        result.relations.append(Reference(entity.key, ("table", target), "depends_on", proof, "REFERENCE"))
    # Sinonimin hedef türü sözdiziminde yer almadığından ilişki sözlük kanıtıyla çözülür.
    return result


def _table_constraints(result, table, key, elements):
    for parent in elements:
        if isinstance(parent, exp.ColumnDef):
            entries = [(entry.kind, entry.this or parent.this, (parent.this,), parent.name) for entry in parent.constraints]
        elif isinstance(parent, exp.Constraint):
            entries = [(entry, parent.this, (), parent.name) for entry in parent.expressions]
        else:
            entries = [(parent, None, (), "")]
        for entry, locator, inline, label in entries:
            if isinstance(entry, (exp.PrimaryKey, exp.PrimaryKeyColumnConstraint)):
                kind, reference = "PRIMARY KEY", None
            elif isinstance(entry, (exp.ForeignKey, exp.Reference)):
                kind = "FOREIGN KEY"
                reference = entry if isinstance(entry, exp.Reference) else entry.args.get("reference")
            elif isinstance(entry, (exp.UniqueColumnConstraint, exp.CheckColumnConstraint)):
                kind = "UNIQUE" if isinstance(entry, exp.UniqueColumnConstraint) else "CHECK"
                reference = None
            else:
                continue
            columns = inline or tuple(node for node in entry.expressions if isinstance(node, exp.Identifier))
            anchor = locator or next(iter(columns), None)
            if anchor is None:
                result.gaps.append("ORACLE_CONSTRAINT_LOCATOR_UNSUPPORTED")
                continue
            names = [identifier(node) for node in columns]
            label = identifier(locator) if label else kind.replace(" ", "_")
            name = f"{key[1]}.{label}#{identity(kind, names, entry.sql(dialect='oracle'))[:12]}"
            proof = _proof(anchor, f"{kind} {key[1]} ({', '.join(names)})")
            entity = Entity("constraint", name, label, proof, properties={"constraint_type": kind, "columns": names})
            result.entities.append(entity)
            result.relations.append(Reference(key, entity.key, "contains", proof))
            schema = reference.this if isinstance(reference, exp.Reference) else None
            if isinstance(schema, exp.Schema):
                target = table_key(schema.this)
                if not schema.this.db and table.db:
                    target = f"{identifier(table.args['db'])}.{target}"
                link = _proof(schema.this.this, f"{key[1]} ({', '.join(names)}) REFERENCES {target}")
                result.relations.append(Reference(entity.key, ("table", target), "depends_on", link, "REFERENCE"))
            elif kind == "FOREIGN KEY":
                result.gaps.append("ORACLE_CONSTRAINT_TARGET_UNRESOLVED")


def analyze_ddl(text, *, detect_plsql=True, structural_metadata=False):
    result = Analysis("oracle-ddl-v2" if structural_metadata else "oracle-ddl-v1")
    if len(text) > 2_000_000:
        result.gaps.append("SQL_RESOURCE_LIMIT")
        return result
    if detect_plsql and (plsql := _plsql(text)):
        return plsql
    try:
        if structural_metadata and re.match(r"(?is)\s*CREATE\b[^;]{0,180}\b(?:INDEX|SYNONYM)\b", text):
            named = _named_oracle_object(text)
            if named is not None:
                return named
        if structural_metadata:
            text = _table_without_storage_attributes(text)
        try:
            units = parse(text, read="oracle")
        except ParseError as error:
            if not any(item.get("highlight", "").upper() in {"DISABLE", "ENABLE", "GROUP", "VALIDATE", "NOVALIDATE"}
                       for item in error.errors):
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
                if structural_metadata:
                    _table_constraints(result, table, key, schema.expressions)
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
