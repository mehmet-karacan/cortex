import logging
import re
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import datetime

from sqlglot import Dialect, exp, parse
from sqlglot.errors import ParseError, SqlglotError
from sqlglot.tokens import TokenType

from packages.compiler.ingest import SIGNATURE, SENSITIVE_XML
from packages.compiler.model import Analysis, Entity, Proof, Reference, identity
from packages.contracts import parse_json


KINDS = {"TABLE": "table", "VIEW": "view", "SEQUENCE": "sequence", "INDEX": "index",
         "SYNONYM": "synonym", "TYPE": "oracle_type"}
PLSQL_EXPORT_KINDS = {"PROCEDURE", "FUNCTION", "PACKAGE", "PACKAGE BODY", "TRIGGER"}
STATIC_SQL = (exp.Select, exp.Union, exp.Insert, exp.Update, exp.Delete, exp.Merge)
SAFE_IDENTIFIER = re.compile(r"[A-Za-z][A-Za-z0-9_$#]*")
ORACLE_IDENTIFIERS = {TokenType.VAR, TokenType.IDENTIFIER}
SQL_NUMERIC_OPERATORS = {exp.EQ: "=", exp.NEQ: "<>", exp.LT: "<", exp.LTE: "<=", exp.GT: ">", exp.GTE: ">="}
SQL_AGGREGATES = {exp.Count: "COUNT", exp.Sum: "SUM", exp.Min: "MIN", exp.Max: "MAX", exp.Avg: "AVG"}
SQL_EVIDENCE_LIMIT = 64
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
    def __init__(self, owner, first, last, breaks, result, *, absolute_ast=False):
        self.owner, self.first, self.last, self.result = owner, first, last, result
        self.ast_offset = 0 if absolute_ast else first.start
        self.context = []
        self.schema = owner.properties.get("schema_name")
        self.line_start = 1 + bisect_right(breaks, first.start)
        self.line_end = 1 + bisect_right(breaks, last.end)

    def gap(self, code="ORACLE_COLUMN_SCOPE_UNRESOLVED"):
        if code not in self.result.gaps:
            self.result.gaps.append(code)

    def locator(self, clause, **nodes):
        return {"line_start": self.line_start, "line_end": self.line_end,
                "sql_start": self.first.start, "sql_end": self.last.end + 1, "clause": clause,
                **{key: self.ast_offset + node.meta["start"] for key, node in nodes.items()}}

    def syntactic_evidence(self, clause, kind, excerpt, *leaves):
        if len(self.context) >= SQL_EVIDENCE_LIMIT or SIGNATURE.search(excerpt):
            return
        if any(not isinstance(leaf.meta.get("start"), int) for leaf in leaves):
            return
        positions = [leaf.meta["start"] for leaf in leaves]
        locator = self.locator(clause) | {"context_kind": kind, "term_start": self.ast_offset + min(positions),
                                         "term_end": self.ast_offset + max(leaf.meta.get("end", leaf.meta["start"]) for leaf in leaves) + 1}
        item = Proof(locator, excerpt)
        if item not in self.context:
            self.context.append(item)

    @staticmethod
    def safe_column(node):
        if not isinstance(node, exp.Column) or not isinstance(node.this, exp.Identifier):
            return None
        name = node.this.name
        if SAFE_IDENTIFIER.fullmatch(name) and not SENSITIVE_XML.search(name):
            return name
        return None

    def projection_evidence(self, node):
        function = SQL_AGGREGATES.get(type(node))
        if function is None:
            return
        if function == "COUNT" and isinstance(node.this, exp.Star) and not any(node.this.args.values()):
            operand = "*"
        else:
            operand = self.safe_column(node.this)
        if operand is not None:
            arg = node.this.this if isinstance(node.this, exp.Column) else node.this
            self.syntactic_evidence("projection", "oracle_sql_aggregate",
                                    f"SQL izdüşümü: {function}({operand})", arg)

    def predicate_evidence(self, node):
        operator = SQL_NUMERIC_OPERATORS.get(type(node))
        if operator is None or (column := self.safe_column(node.this)) is None:
            return
        value = node.expression
        if isinstance(value, exp.Literal) and value.is_int and re.fullmatch(r"[0-9]{1,18}", value.this):
            self.syntactic_evidence("where", "oracle_sql_comparison",
                                    f"SQL karşılaştırması: {column} {operator} {value.this}", node.this.this, value)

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
                locator["source_references"] = [self.ast_offset + node.meta["start"] for node in binding.via]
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
                if (not term.table and not term.db and not term.catalog and isinstance(term.this, exp.Identifier)
                        and not term.this.quoted and term.name.upper() == "ROWNUM"):
                    continue
                found = self.resolve(term, sources, require_qualifier=require_qualifier)
                if found is None:
                    self.gap()
                    complete = False
                    continue
                for binding in found:
                    self.emit(kind, binding.name, clause, binding, term.this)
                inputs.extend(found)
            elif isinstance(term, exp.Count) and isinstance(term.this, exp.Star) and not any(term.this.args.values()):
                # COUNT(*) consumes rows. It has no physical column dependency of its own.
                pending.extend(child for child in term.iter_expressions() if child is not term.this)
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
            self.projection_evidence(term)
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
        self.predicate_evidence(node)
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


def _header_end(tokens, position, *, trigger=False):
    markers = {"AS", "IS", ";", "BEGIN", "END"}
    if trigger:
        markers.add("DECLARE")
    return next((index for index in range(position, len(tokens)) if _word(tokens[index]) in markers), len(tokens))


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
        self.static_context = defaultdict(list)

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
                lineage = _SqlLineage(owner, unit[0], unit[-1], self.breaks, statement)
                lineage.statement(clauses[0])
                contexts = self.static_context[owner.key]
                available = SQL_EVIDENCE_LIMIT - len(contexts)
                contexts.extend(lineage.context[:available])
                if len(lineage.context) > available and "ORACLE_SQL_CONTEXT_LIMIT" not in result.gaps:
                    result.gaps.append("ORACLE_SQL_CONTEXT_LIMIT")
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
    opening = _header_end(tokens, position, trigger=kind == "TRIGGER")
    allowed = {"AS", "IS", "BEGIN", "DECLARE"} if kind == "TRIGGER" else {"AS", "IS", "BEGIN"}
    if opening == len(tokens) or _word(tokens[opening]) not in allowed:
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
    if scopes.dynamic or scopes.static_context:
        result.entities[:] = [replace(entity, context_proofs=(
                                  *entity.context_proofs, *scopes.dynamic.get(entity.key, ()),
                                  *scopes.static_context.get(entity.key, ()),
                              )) if entity.state == "VERIFIED" else entity for entity in result.entities]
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
    if any(_word(token) == "REFERENCES" for token in element[:state]):
        clause = tuple(_word(token) for token in element[max(0, state - 4):state])
        if clause[-3:] == ("ON", "DELETE", "CASCADE") or clause == ("ON", "DELETE", "SET", "NULL"):
            return element[state].start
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


_STORAGE_NUMERIC = {"INITIAL", "NEXT", "MINEXTENTS", "MAXEXTENTS", "PCTINCREASE", "FREELISTS", "OPTIMAL", "MAXSIZE"}
_STORAGE_CACHE = {"BUFFER_POOL", "FLASH_CACHE", "CELL_FLASH_CACHE"}


def _storage_end(tokens, start):
    if start >= len(tokens) or tokens[start].token_type != TokenType.L_PAREN:
        return None
    position = start + 1
    while position + 1 < len(tokens):
        name = _word(tokens[position])
        position += 1
        if name == "FREELIST" and _word(tokens[position]) == "GROUPS":
            name = "FREELISTS"
            position += 1
        if position >= len(tokens):
            return None
        token = tokens[position]
        word = _word(token)
        if name in _STORAGE_NUMERIC and token.token_type == TokenType.NUMBER:
            position += 1
            if name in {"INITIAL", "NEXT", "OPTIMAL", "MAXSIZE"} and position < len(tokens) and _word(tokens[position]) in {"K", "M", "G", "T"}:
                position += 1
        elif ((name in {"MAXEXTENTS", "MAXSIZE"} and word == "UNLIMITED")
              or (name == "OPTIMAL" and word == "NULL")):
            position += 1
        elif name in _STORAGE_CACHE and word in {"DEFAULT", "KEEP", "RECYCLE", "NONE"}:
            position += 1
        else:
            return None
        if position < len(tokens) and tokens[position].token_type == TokenType.R_PAREN:
            return position + 1
    return None


def _physical_properties_end(tokens, position):
    while position < len(tokens):
        name = _word(tokens[position])
        value = tokens[position + 1] if position + 1 < len(tokens) else None
        if name in {"LOGGING", "NOLOGGING", "NOCOMPRESS"}:
            position += 1
        elif (name in {"PCTFREE", "PCTUSED", "INITRANS", "MAXTRANS"} and value
              and value.token_type == TokenType.NUMBER and value.text.isascii() and value.text.isdecimal()):
            position += 2
        elif name == "TABLESPACE" and value and _plsql_identifier(value):
            position += 2
        elif name == "COMPUTE" and value is not None and _word(value) == "STATISTICS":
            position += 2
        elif name == "STORAGE" and (end := _storage_end(tokens, position + 1)) is not None:
            position = end
        else:
            break
    return position


def _words_at(tokens, position, *words):
    return tuple(_word(token) for token in tokens[position:position + len(words)]) == words


def _parenthesized_end(tokens, position):
    if position >= len(tokens) or tokens[position].token_type != TokenType.L_PAREN:
        return None
    depth = 1
    for index in range(position + 1, len(tokens)):
        token = tokens[index]
        if token.token_type in {TokenType.SEMICOLON, TokenType.CREATE, TokenType.ALTER, TokenType.DROP, TokenType.SELECT,
                                TokenType.INSERT, TokenType.UPDATE, TokenType.DELETE, TokenType.MERGE}:
            return None
        depth += int(token.token_type == TokenType.L_PAREN) - int(token.token_type == TokenType.R_PAREN)
        if depth == 0:
            return index + 1 if index > position + 1 else None
    return None


def _column_names_end(tokens, position):
    end = _parenthesized_end(tokens, position)
    if end is None:
        return None
    names = tokens[position + 1:end - 1]
    if len(names) % 2 == 1 and all(t.token_type in ORACLE_IDENTIFIERS for t in names[::2]) and all(
            t.token_type == TokenType.COMMA for t in names[1::2]):
        return end
    return None


def _lob_storage_end(tokens, position):
    end = _column_names_end(tokens, position + 1)
    if end is None or not _words_at(tokens, end, "STORE", "AS"):
        return None
    end += 2
    if _words_at(tokens, end, "SECUREFILE") or _words_at(tokens, end, "BASICFILE"):
        end += 1
    if end < len(tokens) and _plsql_identifier(tokens[end]):
        end += 1
    finish = _parenthesized_end(tokens, end)
    if finish is None:
        return None
    options = tokens[end + 1:finish - 1]
    position = 0
    while position < len(options):
        next_option = _physical_properties_end(options, position)
        if next_option > position:
            position = next_option
        elif (_words_at(options, position, "ENABLE", "STORAGE", "IN", "ROW")
              or _words_at(options, position, "DISABLE", "STORAGE", "IN", "ROW")):
            position += 4
        elif _words_at(options, position, "CHUNK") and position + 1 < len(options) and options[position + 1].token_type == TokenType.NUMBER:
            position += 2
        elif _word(options[position]) in {"CACHE", "NOCACHE", "KEEP_DUPLICATES", "DEDUPLICATE"}:
            position += 1
        else:
            return None
    return finish


def _segment_properties_end(tokens, position):
    if (_words_at(tokens, position, "SEGMENT", "CREATION", "IMMEDIATE")
            or _words_at(tokens, position, "SEGMENT", "CREATION", "DEFERRED")):
        position += 3
    return _physical_properties_end(tokens, position)


def _range_partition_end(tokens, position):
    if not _words_at(tokens, position, "PARTITION BY", "RANGE"):
        return None
    end = _column_names_end(tokens, position + 2)
    if end is not None and _words_at(tokens, end, "INTERVAL"):
        end = _parenthesized_end(tokens, end + 1)
    if end is None:
        return None
    stop = _parenthesized_end(tokens, end)
    if stop is None:
        return None
    cursor = end + 1
    while cursor < stop - 1:
        if (not _words_at(tokens, cursor, "PARTITION") or cursor + 1 >= len(tokens)
                or not _plsql_identifier(tokens[cursor + 1]) or not _words_at(tokens, cursor + 2, "VALUES", "LESS", "THAN")):
            return None
        bound_end = _parenthesized_end(tokens, cursor + 5)
        if bound_end is None or bound_end >= stop:
            return None
        cursor = _segment_properties_end(tokens, bound_end)
        while _words_at(tokens, cursor, "LOB"):
            lob_end = _lob_storage_end(tokens, cursor)
            if lob_end is None:
                return None
            cursor = lob_end
        if cursor == stop - 1:
            return stop
        if cursor >= stop - 2 or tokens[cursor].token_type != TokenType.COMMA:
            return None
        cursor += 1
    return None


def _inline_index_storage(element):
    depth = 0
    key_constraint = False
    for index, token in enumerate(element[:-2]):
        word = _word(token)
        if depth == 0 and word in {"PRIMARY KEY", "UNIQUE"}:
            key_constraint = True
        if (depth == 0 and key_constraint and word == "USING" and _word(element[index + 1]) == "INDEX"):
            first = index + 2
            end = _physical_properties_end(element, first)
            if end > first and (end == len(element) or _word(element[end]) in {"ENABLE", "DISABLE"}):
                return token.start, element[end - 1].end + 1
            return None
        depth += int(token.token_type == TokenType.L_PAREN) - int(token.token_type == TokenType.R_PAREN)
    return None


_IDENTITY_NUMBER = {"MINVALUE", "MAXVALUE", "CACHE"}
_IDENTITY_FLAGS = {"NOMINVALUE", "NOMAXVALUE", "NOCACHE", "CYCLE", "NOCYCLE", "ORDER", "NOORDER",
                   "KEEP", "NOKEEP", "SCALE", "NOSCALE"}


def _identity_options_end(tokens, position):
    while position < len(tokens):
        word = _word(tokens[position])
        if word in _IDENTITY_FLAGS:
            position += 1
            continue
        if _words_at(tokens, position, "START", "WITH") or _words_at(tokens, position, "INCREMENT", "BY"):
            value = position + 2
        elif word in _IDENTITY_NUMBER:
            value = position + 1
        else:
            break
        if value < len(tokens) and tokens[value].token_type in {TokenType.PLUS, TokenType.DASH}:
            value += 1
        if value >= len(tokens) or tokens[value].token_type != TokenType.NUMBER:
            break
        position = value + 1
    return position


def _column_generation_span(tokens):
    for index, token in enumerate(tokens):
        if _word(token) != "GENERATED":
            continue
        if _words_at(tokens, index, "GENERATED", "ALWAYS", "AS"):
            marker = index + 3
        elif _words_at(tokens, index, "GENERATED", "BY", "DEFAULT", "ON", "NULL", "AS"):
            marker = index + 6
        elif _words_at(tokens, index, "GENERATED", "BY", "DEFAULT", "AS"):
            marker = index + 4
        else:
            continue
        if _words_at(tokens, marker, "IDENTITY"):
            options = marker + 1
            group = _parenthesized_end(tokens, options)
            if group is not None:
                inner = tokens[options + 1:group - 1]
                stop = group if _identity_options_end(inner, 0) == len(inner) else options
            else:
                stop = _identity_options_end(tokens, options)
            if stop > options and (stop == len(tokens) or _word(tokens[stop]) in {"NOT", "NULL", "CONSTRAINT", "PRIMARY KEY", "UNIQUE"}):
                return tokens[options].start, tokens[stop - 1].end + 1, "ORACLE_IDENTITY_OPTIONS_UNRESOLVED"
        elif marker == index + 3:
            expression_end = _parenthesized_end(tokens, marker)
            if expression_end is not None and _words_at(tokens, expression_end, "VIRTUAL") and expression_end + 1 == len(tokens):
                return token.start, tokens[index + 1].end + 1, None
    return None


def _same_table_auxiliary_ddl(tokens, position, tablename):
    found = False
    while position < len(tokens):
        if tokens[position].token_type == TokenType.SEMICOLON:
            position += 1
            continue
        if _words_at(tokens, position, "CREATE"):
            index = position + 1
            if _words_at(tokens, index, "UNIQUE") or _words_at(tokens, index, "BITMAP"):
                index += 1
            if not _words_at(tokens, index, "INDEX"):
                return False
            index_name, end = _native_name(tokens, index + 1)
            if not index_name or not _words_at(tokens, end, "ON"):
                return False
            owner, end = _native_name(tokens, end + 1)
            if owner != tablename or (index_columns := _parenthesized_end(tokens, end)) is None:
                return False
            position = _segment_properties_end(tokens, index_columns)
        elif _words_at(tokens, position, "ALTER", "TABLE"):
            owner, end = _native_name(tokens, position + 2)
            if owner != tablename or not _words_at(tokens, end, "ADD"):
                return False
            end += 1
            if _words_at(tokens, end, "CONSTRAINT"):
                name, end = _native_name(tokens, end + 1)
                if not name:
                    return False
            if end >= len(tokens) or _word(tokens[end]) not in {"PRIMARY KEY", "UNIQUE"}:
                return False
            position = _column_names_end(tokens, end + 1)
            if position is None:
                return False
            if _words_at(tokens, position, "USING", "INDEX"):
                first = position + 2
                position = _physical_properties_end(tokens, first)
                if position == first:
                    name, position = _native_name(tokens, first)
                    if not name:
                        return False
            if position < len(tokens) and _word(tokens[position]) in {"ENABLE", "DISABLE"}:
                position += 1
            if position < len(tokens) and _word(tokens[position]) in {"VALIDATE", "NOVALIDATE"}:
                position += 1
        else:
            return False
        found = True
    return found


def _table_without_storage_attributes(text, *, gaps=None):
    tokens = Dialect.get_or_raise("oracle").tokenize(text)
    elements = _table_elements(tokens)
    if not elements:
        return text
    closing = elements[-1][1]
    tail = tokens[closing + 1:]
    if tail and tail[-1].token_type == TokenType.SEMICOLON:
        tail = tail[:-1]
    position = _segment_properties_end(tail, 0)
    layout = False
    while position < len(tail):
        if _words_at(tail, position, "LOB"):
            clause_end = _lob_storage_end(tail, position)
        elif _words_at(tail, position, "PARTITION BY"):
            clause_end = _range_partition_end(tail, position)
        elif layout and (_words_at(tail, position, "ENABLE", "ROW", "MOVEMENT")
                         or _words_at(tail, position, "DISABLE", "ROW", "MOVEMENT")):
            clause_end = position + 3
        else:
            break
        if clause_end is None:
            break
        layout = True
        position = clause_end
    auxiliary = False
    if position < len(tail):
        name_index = next(index for index, token in enumerate(tokens[:4]) if token.token_type == TokenType.TABLE) + 1
        tablename, _ = _native_name(tokens, name_index)
        if tablename:
            auxiliary = _same_table_auxiliary_ddl(tail, position, tablename)
    if tail and (position == len(tail) or auxiliary):
        text = text[:tokens[closing].end + 1]
        if gaps is not None:
            if layout:
                gaps.append("ORACLE_PHYSICAL_LAYOUT_UNRESOLVED")
            if auxiliary:
                gaps.append("ORACLE_AUXILIARY_DDL_UNRESOLVED")
    for start, stop in reversed(elements):
        element = tokens[start:stop]
        if span := _inline_index_storage(element):
            first, end = span
            text = text[:first] + re.sub(r"[^\r\n]", " ", text[first:end]) + text[end:]
        elif generation := _column_generation_span(element):
            first, end, gap = generation
            text = text[:first] + re.sub(r"[^\r\n]", " ", text[first:end]) + text[end:]
            if gap and gaps is not None:
                gaps.append(gap)
    return text


def definition_excerpt(lines, proof):
    start = proof.locator.get("line_start", 1)
    if not 1 <= start <= len(lines):
        return None
    selected = lines[start - 1:start + 10]
    excerpt = "\n".join(selected)[:2000].strip()
    return Proof({"line_start": start, "line_end": start + excerpt.count("\n"), "ddl_excerpt": True}, excerpt) if excerpt else None


_CREATE_TYPE = re.compile(r"(?is)\A\s*CREATE\s+(?:OR\s+REPLACE\s+)?(?:(?:NON)?EDITIONABLE\s+)?TYPE\b")
_CREATE_INDEX = re.compile(r"(?is)\A\s*CREATE\s+(?:(?:UNIQUE|BITMAP)\s+)?INDEX\b")
_INDEX_FUNCTION_ARITY = {
    "UPPER": (1,), "LOWER": (1,), "TRIM": (1,), "SUBSTR": (2, 3), "TRUNC": (1, 2),
    "TO_CHAR": (1, 2, 3), "TO_NUMBER": (1, 2, 3), "TO_DATE": (1, 2, 3),
}
_INDEX_FALLBACK_ARITY = {"NVL": (2,), "COALESCE": range(2, 9)}


def _comma_groups(tokens):
    groups, first, depth = [], 0, 0
    for position, token in enumerate(tokens):
        if token.token_type == TokenType.COMMA and depth == 0:
            groups.append(tokens[first:position])
            first = position + 1
        depth += int(token.token_type == TokenType.L_PAREN) - int(token.token_type == TokenType.R_PAREN)
    groups.append(tokens[first:])
    return groups


def _type_datatype(tokens, start):
    name, end = _native_name(tokens, start)
    if not name or end - start not in {1, 3}:
        return False
    if end == len(tokens):
        return True
    if _parenthesized_end(tokens, end) != len(tokens):
        return False
    precision = tokens[end + 1:-1]
    if _word(precision[-1]) in {"BYTE", "CHAR"}:
        precision = precision[:-1]
    return len(precision) in {1, 3} and all(
        value.token_type == TokenType.NUMBER and value.text.isascii() and value.text.isdecimal()
        for value in precision[::2]
    ) and all(value.token_type == TokenType.COMMA for value in precision[1::2])


def _exported_type(text, parser):
    tokens = Dialect.get_or_raise("oracle").tokenize(text)
    result = Analysis(parser, gaps=["ORACLE_TYPE_DEFINITION_UNRESOLVED"])
    start = next((index for index, token in enumerate(tokens[:5]) if _word(token) == "TYPE"), None)
    if start is None or _words_at(tokens, start + 1, "BODY"):
        return result
    name, end = _native_name(tokens, start + 1)
    if not name or end - start not in {2, 4} or end >= len(tokens) or _word(tokens[end]) not in {"AS", "IS"}:
        return result
    definition = tokens[end + 1:]
    if definition and definition[-1].text == "/":
        definition = definition[:-1]
    if definition and definition[-1].token_type == TokenType.SEMICOLON:
        definition = definition[:-1]
    if not definition:
        return result
    shape = _word(definition[0])
    properties = {"type_form": shape.lower()}
    if shape == "OBJECT":
        closing = _parenthesized_end(definition, 1)
        if closing is None:
            return result
        items = _comma_groups(definition[2:closing - 1])
        if not all(item and _plsql_identifier(item[0]) and _type_datatype(item, 1) for item in items):
            return result
        tail = definition[closing:]
        modifiers = {(), ("FINAL",), ("NOT", "FINAL")}
        if tuple(_word(t) for t in tail) not in modifiers:
            if _words_at(tail, 0, "NOT", "FINAL"):
                tail = tail[2:]
            elif _words_at(tail, 0, "FINAL"):
                tail = tail[1:]
            if tail and tail[0].token_type == TokenType.SEMICOLON:
                tail = tail[1:]
            if not _object_type_amendment(tail, name, items):
                return result
            properties["attribute_amendment"] = "modify_cascade"
    elif _words_at(definition, 0, "TABLE", "OF"):
        if not _type_datatype(definition, 2):
            return result
    elif shape == "VARRAY":
        if (_parenthesized_end(definition, 1) != 4 or definition[2].token_type != TokenType.NUMBER
                or not definition[2].text.isascii() or not definition[2].text.isdecimal()
                or not _words_at(definition, 4, "OF") or not _type_datatype(definition, 5)):
            return result
    else:
        return result
    proof = _token_proof(tokens[end - 1], f"TYPE {name} {shape}")
    return Analysis(parser, entities=[Entity("oracle_type", name, tokens[end - 1].text, proof,
                                             properties)])


def _object_type_amendment(tokens, original, attributes):
    if not _words_at(tokens, 0, "ALTER", "TYPE"):
        return False
    name, end = _native_name(tokens, 2)
    if name != original or not _words_at(tokens, end, "MODIFY", "ATTRIBUTE"):
        return False
    closing = _parenthesized_end(tokens, end + 2)
    if closing is None or tuple(_word(t) for t in tokens[closing:]) != ("CASCADE",):
        return False
    names = {normalized(item[0].text, item[0].token_type == TokenType.IDENTIFIER) for item in attributes}
    modified = _comma_groups(tokens[end + 3:closing - 1])
    return bool(modified) and all(
        item and _plsql_identifier(item[0]) and _type_datatype(item, 1)
        and normalized(item[0].text, item[0].token_type == TokenType.IDENTIFIER) in names for item in modified
    )


def _index_literal(tokens):
    return (len(tokens) == 1 and tokens[0].token_type in {TokenType.NUMBER, TokenType.STRING, TokenType.NULL}
            or len(tokens) == 2 and tokens[0].token_type in {TokenType.PLUS, TokenType.DASH}
            and tokens[1].token_type == TokenType.NUMBER)


def _index_columns(tokens, depth=0):
    if not tokens or depth > 8:
        return None
    if _index_literal(tokens):
        return ()
    if len(tokens) == 1:
        token = tokens[0]
        if token.token_type in ORACLE_IDENTIFIERS and _word(token) not in {"ROWNUM", "SYSDATE", "USER"}:
            return (token,)
        return None
    if tokens[0].token_type in {TokenType.IDENTIFIER, TokenType.STRING}:
        return None
    name = _word(tokens[0])
    arity = _INDEX_FUNCTION_ARITY.get(name) or _INDEX_FALLBACK_ARITY.get(name)
    if arity is None or _parenthesized_end(tokens, 1) != len(tokens):
        return None
    arguments = _comma_groups(tokens[2:-1])
    if len(arguments) not in arity:
        return None
    if name in _INDEX_FALLBACK_ARITY:
        children = [_index_columns(arg, depth + 1) for arg in arguments]
        return tuple(column for child in children for column in child) if all(child is not None for child in children) else None
    if not all(_index_literal(arg) for arg in arguments[1:]):
        return None
    return _index_columns(arguments[0], depth + 1)


def _named_oracle_object(text, *, export_columns=False):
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
        if export_columns:
            closing = _parenthesized_end(tokens, stop)
            expressions = _comma_groups(tokens[stop + 1:closing - 1]) if closing is not None else [()]
            indexed = False
            for expression in expressions:
                if expression and _word(expression[-1]) in {"ASC", "DESC"}:
                    expression = expression[:-1]
                columns = _index_columns(expression)
                if columns is None:
                    if "ORACLE_INDEX_EXPRESSION_UNRESOLVED" not in result.gaps:
                        result.gaps.append("ORACLE_INDEX_EXPRESSION_UNRESOLVED")
                    continue
                for column in columns:
                    label = normalized(column.text, column.token_type == TokenType.IDENTIFIER)
                    qualified = f"{target}.{label}"
                    indexed = True
                    result.relations.append(Reference(
                        entity.key, ("oracle_column", qualified), "indexes_column",
                        _token_proof(column, f"{name} {qualified}"), "REFERENCE",
                    ))
            if not indexed and not result.gaps:
                result.gaps.append("ORACLE_INDEX_EXPRESSION_UNRESOLVED")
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
            members = (entry.this.expressions if isinstance(entry, exp.UniqueColumnConstraint)
                       and isinstance(entry.this, exp.Schema) else entry.expressions)
            columns = inline or tuple(node for node in members if isinstance(node, exp.Identifier))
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


_VIEW_MODIFIERS = re.compile(
    r"(?is)\A\s*CREATE\s+(?:OR\s+REPLACE\s+)?"
    r"(?P<modifiers>(?:NO\s+)?FORCE\s+(?:(?:NON)?EDITIONABLE\s+)?|(?:NON)?EDITIONABLE\s+)(?=VIEW\b)"
)


def _without_oracle_view_modifiers(text):
    match = _VIEW_MODIFIERS.match(text)
    if match is None:
        return text
    start, end = match.span("modifiers")
    return text[:start] + re.sub(r"[^\r\n]", " ", text[start:end]) + text[end:]


MAX_STRUCTURAL_DDL = 8 * 1024**2


def _oracle_units(text):
    try:
        return parse(text, read="oracle"), []
    except ParseError as error:
        if not any(item.get("highlight", "").upper() in {"DISABLE", "ENABLE", "GROUP", "VALIDATE", "NOVALIDATE"}
                   for item in error.errors):
            raise
        normalized_ddl, uncovered = _structural_oracle_ddl(text)
        if not uncovered:
            raise
        return parse(normalized_ddl, read="oracle"), uncovered


def _exported_table_structure(text):
    gaps = []
    normalized = _table_without_storage_attributes(text, gaps=gaps)
    if "ORACLE_PHYSICAL_LAYOUT_UNRESOLVED" not in gaps or "ORACLE_AUXILIARY_DDL_UNRESOLVED" in gaps:
        return None
    try:
        units, uncovered = _oracle_units(normalized)
    except (SqlglotError, RecursionError, ValueError):
        return None
    units = [unit for unit in units if unit is not None]
    if len(units) != 1:
        return None
    unit = units[0]
    if (not isinstance(unit, exp.Create) or unit.args.get("kind") != "TABLE" or not isinstance(unit.this, exp.Schema)
            or not any(isinstance(element, exp.ColumnDef) for element in unit.this.expressions)):
        return None
    return units, [*gaps, *uncovered]


def analyze_ddl(text, *, detect_plsql=True, structural_metadata=False, exported_ddl=False):
    result = Analysis("oracle-ddl-v2" if structural_metadata else "oracle-ddl-v1")
    limit = MAX_STRUCTURAL_DDL if structural_metadata else 2_000_000
    if len(text) > limit:
        result.gaps.append("SQL_RESOURCE_LIMIT")
        return result
    if detect_plsql and (plsql := _plsql(text)):
        return plsql
    try:
        if (exported_ddl or structural_metadata) and _CREATE_TYPE.match(text):
            return _exported_type(text, result.parser)
        if exported_ddl and _CREATE_INDEX.match(text):
            named = _named_oracle_object(text, export_columns=True)
            if named is not None:
                named.parser = result.parser
                return named
        if structural_metadata and re.match(r"(?is)\s*CREATE\b[^;]{0,180}\b(?:INDEX|SYNONYM)\b", text):
            named = _named_oracle_object(text)
            if named is not None:
                return named
        if exported_ddl:
            text = _without_oracle_view_modifiers(text)
        if structural_metadata:
            text = _table_without_storage_attributes(_without_oracle_view_modifiers(text), gaps=result.gaps)
        try:
            units, uncovered = _oracle_units(text)
        except ParseError:
            structure = _exported_table_structure(text) if exported_ddl and not structural_metadata else None
            if structure is None:
                raise
            units, uncovered = structure
        else:
            if exported_ddl and not structural_metadata and len(units) == 1 and isinstance(units[0], exp.Command):
                if structure := _exported_table_structure(text):
                    units, uncovered = structure
        result.gaps.extend(uncovered)
    except (SqlglotError, RecursionError, ValueError):
        result.gaps.append("ORACLE_SYNTAX_UNSUPPORTED")
        return result
    units = [unit for unit in units if unit is not None]
    if exported_ddl and len(units) == 1 and isinstance(units[0], exp.Command):
        named = _named_oracle_object(text, export_columns=True)
        if named is not None:
            named.parser = result.parser
            return named
    for unit in units:
        if exported_ddl and _technical_ddl(unit):
            result.technical_metadata = True
            continue
        kind = KINDS.get(unit.args.get("kind")) if isinstance(unit, exp.Create) else None
        if not kind:
            result.gaps.append("ORACLE_STATEMENT_UNSUPPORTED")
            continue
        try:
            schema = unit.this if isinstance(unit.this, exp.Schema) else None
            table = schema.this if schema else unit.this
            name = table_key(table)
            key = (kind, name)
            record = Entity(kind, name, table.name, _proof(table.this, f"{unit.args['kind']} {name}"))
            result.entities.append(record)
            if schema and kind == "table":
                if structural_metadata or exported_ddl:
                    _table_constraints(result, table, key, schema.expressions)
                if exported_ddl and len(units) == 1:
                    _exported_table_metadata(result, record, schema, text)
                for parent in schema.expressions:
                    if isinstance(parent, exp.ColumnDef):
                        column = f"{name}.{identifier(parent.this)}"
                        proof = _proof(parent.this, f"{column} {parent.kind.sql(dialect='oracle')}")
                        entity = Entity("column", column, parent.name, proof)
                        result.entities.append(entity)
                        result.relations.append(Reference(key, entity.key, "contains", proof))
            if kind == "view":
                query = unit.expression
                if exported_ddl and len(units) == 1 and isinstance(query, (exp.Select, exp.Union)):
                    view_index = len(result.entities) - 1
                    result.entities[view_index] = _exported_view_lineage(record, table, schema, query, text, result)
                else:
                    result.gaps.append("ORACLE_BODY_LINEAGE_UNRESOLVED")
        except (KeyError, ValueError, AttributeError):
            result.gaps.append("ORACLE_IDENTIFIER_UNSUPPORTED")
    if result.technical_metadata and not (result.entities or result.relations):
        result.parser = "oracle-export-auxiliary-ddl-v1"
    return result


def _exported_table_metadata(result, table, schema, text):
    tokens = Dialect.get_or_raise("oracle").tokenize(text)
    columns = {identifier(item.this) for item in schema.expressions if isinstance(item, exp.ColumnDef)}
    constraints = [item for item in result.entities if item.kind == "constraint"]
    proofs, names = [], set()
    states, supported_states, logs, supported_logs = 0, 0, 0, 0
    for first, end in _table_elements(tokens):
        element = tokens[first:end]
        if _supplemental_log_group(element):
            logs += 1
            label = normalized(element[3].text, element[3].token_type == TokenType.IDENTIFIER)
            name = f"{table.name}.{label}"
            always = _word(element[-1]) == "ALWAYS"
            items = element[5:-2 if always else -1:2]
            member_names = [normalized(token.text, token.token_type == TokenType.IDENTIFIER) for token in items]
            if name in names or len(member_names) != len(set(member_names)) or not set(member_names) <= columns:
                continue
            names.add(name)
            supported_logs += 1
            proof = _token_proof(element[3], f"SUPPLEMENTAL LOG GROUP {name}")
            group = Entity("oracle_supplemental_log_group", name, label, proof, properties={"always": always})
            result.entities.append(group)
            result.relations.append(Reference(table.key, group.key, "contains", proof))
            for token, member in zip(items, member_names):
                qualified = f"{table.name}.{member}"
                result.relations.append(Reference(group.key, ("column", qualified), "logs_column",
                                                  _token_proof(token, f"{name} {qualified}")))
        elif (start := _constraint_state_start(element)) is not None:
            states += 1
            index = next(index for index, token in enumerate(element) if token.start == start)
            label = _export_constraint_label(element[:index], columns, constraints)
            if label:
                supported_states += 1
                state = " ".join(_word(token) for token in element[index:])
                proofs.append(_token_proof(element[index], f"CONSTRAINT {table.name} {label} {state}"))
    if logs and logs == supported_logs and "ORACLE_SUPPLEMENTAL_LOG_UNSUPPORTED" in result.gaps:
        result.gaps.remove("ORACLE_SUPPLEMENTAL_LOG_UNSUPPORTED")
    if states and states == supported_states and "ORACLE_CONSTRAINT_STATE_UNSUPPORTED" in result.gaps:
        result.gaps.remove("ORACLE_CONSTRAINT_STATE_UNSUPPORTED")
    if proofs:
        index = result.entities.index(table)
        result.entities[index] = replace(table, context_proofs=tuple(proofs))


def _export_constraint_label(tokens, columns, constraints):
    for index, token in enumerate(tokens[:-1]):
        if token.token_type == TokenType.CONSTRAINT and tokens[index + 1].token_type in ORACLE_IDENTIFIERS:
            label = tokens[index + 1]
            name = normalized(label.text, label.token_type == TokenType.IDENTIFIER)
            if any(item.display == name for item in constraints):
                return name
    if tuple(token.token_type for token in tokens[-2:]) == (TokenType.NOT, TokenType.NULL):
        label = tokens[0]
        name = normalized(label.text, label.token_type == TokenType.IDENTIFIER)
        if label.token_type in ORACLE_IDENTIFIERS and name in columns:
            return f"{name} NOT NULL"
    kind = _word(tokens[0])
    if kind in {"PRIMARY KEY", "UNIQUE", "FOREIGN KEY"}:
        closing = _parenthesized_end(tokens, 1)
        if closing is None:
            return None
        members = _comma_groups(tokens[2:closing - 1])
        if not all(len(member) == 1 and member[0].token_type in ORACLE_IDENTIFIERS for member in members):
            return None
        names = [normalized(member[0].text, member[0].token_type == TokenType.IDENTIFIER) for member in members]
        identities = [item for item in constraints if item.properties["constraint_type"] == kind
                      and item.properties["columns"] == names and item.display == kind.replace(" ", "_")
                      and tokens[0].line <= item.proof.locator["line_start"] <= tokens[closing - 1].line]
        if len(identities) == 1 and set(names) <= columns:
            return f"{kind} ({', '.join(names)})"
    return None


def _technical_ddl(unit):
    if isinstance(unit, exp.Comment):
        return (unit.args.get("kind") in {"TABLE", "COLUMN", "VIEW"}
                and isinstance(unit.this, (exp.Table, exp.Column))
                and isinstance(unit.expression, (exp.Literal, exp.Null)))
    if isinstance(unit, exp.Grant):
        # Söz dizimi envantere girer. Etkin roller ve yetkiler DDL dosyasından çıkarılmaz.
        return (isinstance(unit.args.get("securable"), exp.Table)
                and bool(unit.args.get("privileges")) and bool(unit.args.get("principals")))
    return False


def _exported_view_lineage(record, table, schema, query, text, result):
    tokens = Dialect.get_or_raise("oracle").tokenize(text)
    if any(token.token_type == TokenType.PARAMETER or "@" in _word(token) for token in tokens):
        result.gaps.append("ORACLE_DB_LINK_UNRESOLVED")
        return record
    if table.db:
        record = replace(record, properties={"schema_name": identifier(table.args["db"])})
    breaks = [match.start() for match in re.finditer("\\n", text)]
    lineage = _SqlLineage(record, tokens[0], tokens[-1], breaks, result, absolute_ast=True)
    projections = lineage.select(query, {})
    labels = schema.expressions if schema else (
        [item.args.get("alias") if isinstance(item, exp.Alias) else item.this
         if isinstance(item, exp.Column) else None for item in query.expressions]
        if isinstance(query, exp.Select) else []
    )
    if labels and len(labels) == len(projections) and all(isinstance(label, exp.Identifier) for label in labels):
        names = [identifier(label) for label in labels]
        if len(names) == len(set(names)):
            for label, name, projection in zip(labels, names, projections):
                qualified = f"{record.name}.{name}"
                proof = _proof(label, qualified)
                column = Entity("column", qualified, label.name, proof)
                result.entities.append(column)
                result.relations.append(Reference(record.key, column.key, "contains", proof))
                target = _ColumnInput(qualified, table, label)
                for binding in projection.inputs or ():
                    lineage.emit("transforms_to", qualified, "projection", binding, destination=target)
        else:
            lineage.gap()
    else:
        lineage.gap()
    return replace(record, context_proofs=tuple(lineage.context))


def _export_timestamp(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\\.\d+)?(?:Z|[+-]\d{2}:\d{2})?", value):
        return False
    try:
        datetime.fromisoformat(value)
        return True
    except ValueError:
        return False


def export_inventory(text):
    try:
        data = parse_json(text)
        if not isinstance(data, dict):
            return None
        if set(data) == {"schema", "layout", "layout_version", "object_count", "counts"}:
            counts = data["counts"]
            if (type(data["layout_version"]) is int and data["layout_version"] == 1
                    and isinstance(data["schema"], str) and data["schema"].strip()
                    and isinstance(data["layout"], str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", data["layout"])
                    and type(data["object_count"]) is int and isinstance(counts, dict)
                    and all(type(count) is int and count >= 0 for count in counts.values())
                    and sum(counts.values()) == data["object_count"]):
                return Analysis("oracle-export-inventory-v1", technical_metadata=True)
        if set(data) == {"version", "full_refresh_at", "objects"}:
            objects = data["objects"]
            if (type(data["version"]) is int and data["version"] == 1 and _export_timestamp(data["full_refresh_at"])
                    and isinstance(objects, dict) and all(_export_timestamp(value) for value in objects.values())):
                return Analysis("oracle-export-state-v1", technical_metadata=True)
    except (ValueError, TypeError, RecursionError):
        pass
    return None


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
