"""Yerel GPU DDL revizyonunda PL/SQL paket bağlarını ve kolon kanıtını doğrular."""

import argparse
import json
import re
from bisect import bisect_right
from collections import Counter
from contextlib import closing
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlglot import Dialect, exp, parse_one
from sqlglot.tokens import TokenType

from apps.management.publication import validate_candidate
from packages.compiler.build import Source, build_package
from packages.compiler.ingest import import_archive
from packages.compiler.oracle import identifier, normalized, table_key
from packages.knowledge import file_digest, open_package
from packages.knowledge.catalog import Catalog
from tests.revision_pilot import DDL, archive_checkout


SCOPES = ("catalog:read", "catalog:source.read")
RELATIONS = ("implements", "calls", "reads", "writes", "reads_column", "writes_column", "filters_column", "joins_column",
             "transforms_to")


def require(condition, code):
    if not condition:
        raise ValueError(code)


def audit(database, manifest, files):
    counts = Counter()
    sample = None
    statement = ("SELECT r.kind,r.verification_status,a.id,a.kind,b.kind,a.properties_json,b.properties_json,"
                 "e.locator_json,f.relative_path FROM relation r JOIN entity a ON a.id=r.from_entity_id "
                 "JOIN entity b ON b.id=r.to_entity_id JOIN relation_evidence re ON re.relation_id=r.id "
                 "JOIN evidence e ON e.id=re.evidence_id JOIN source_file f ON f.id=e.source_file_id "
                 "WHERE f.parser_id='oracle-plsql-v2' AND r.kind IN (" + ",".join("?" for _ in RELATIONS) + ")")
    for kind, state, identifier, origin_kind, target_kind, origin, target, proof, path in database.execute(statement, RELATIONS):
        line = json.loads(proof)["line_start"]
        require(path in files and 1 <= line <= files[path], "PLSQL_ACCEPTANCE_LOCATOR_INVALID")
        if kind == "implements":
            sample = identifier
            first, second = json.loads(origin), json.loads(target)
            require(origin_kind == target_kind and first["native_name"] == second["native_name"] and
                    first["declaration_part"] == "body" and second["declaration_part"] == "spec" and state == "VERIFIED",
                    "PLSQL_ACCEPTANCE_IMPL_INVALID")
            if origin_kind == "routine":
                require(first["lexical_depth"] == second["lexical_depth"] == 1 and
                        first["heading_fingerprint"] == second["heading_fingerprint"], "PLSQL_ACCEPTANCE_HEADING_INVALID")
            counts[f"{origin_kind}_implements_proofs"] += 1
        else:
            require(state == "CANDIDATE", "PLSQL_ACCEPTANCE_RUNTIME_BINDING_UNPROVEN")
            if kind == "transforms_to":
                require(origin_kind == target_kind == "column", "PLSQL_ACCEPTANCE_TRANSFORM_INVALID")
            counts[f"{kind}_candidate_proofs"] += 1
    require(sample and counts["routine_implements_proofs"] and counts["reads_column_candidate_proofs"] and
            counts["writes_column_candidate_proofs"], "PLSQL_ACCEPTANCE_EMPTY")
    require(Catalog(manifest, database, SCOPES).entity(sample), "PLSQL_ACCEPTANCE_VISIBLE_MISSING")
    require(Catalog(manifest, database, SCOPES[:1]).entity(sample) is None, "PLSQL_ACCEPTANCE_SCOPE_INVALID")
    return dict(counts)


def audit_exported_dependencies(database, members):
    exports = {member.path: json.loads(member.text) for member in members
               if member.text and Path(member.path).name == "dependencies.json"}
    evidence = database.execute(
        "SELECT f.relative_path,e.locator_json,s.properties_json,t.properties_json,s.qualified_name,t.qualified_name "
        "FROM relation r JOIN entity s ON s.id=r.from_entity_id JOIN entity t ON t.id=r.to_entity_id "
        "JOIN relation_evidence re ON re.relation_id=r.id JOIN evidence e ON e.id=re.evidence_id "
        "JOIN source_file f ON f.id=e.source_file_id "
        "WHERE f.parser_id='oracle-dependencies-v2' AND r.kind='depends_on' AND r.verification_status='VERIFIED' "
        "AND (s.kind IN ('package','routine','trigger') OR t.kind IN ('package','routine','trigger'))")
    count = 0
    for path, proof, origin, target, first_name, second_name in evidence:
        payload = exports[path]
        _, direction, index = json.loads(proof)["json_pointer"].split("/")
        item = payload[direction][int(index)]
        self_ = payload["object"]
        first, second = json.loads(origin), json.loads(target)
        if direction == "used_by":
            first, second, first_name, second_name = second, first, second_name, first_name
        owner_name = f"{normalized(payload['schema'])}.{normalized(self_['name'])}"
        other_name = f"{normalized(item['owner'])}.{normalized(item['name'])}"
        require(first.get("native_name", first_name) == owner_name and second.get("native_name", second_name) == other_name
                and first.get("routine_kind", self_["type"]) == self_["type"]
                and second.get("routine_kind", item["type"]) == item["type"], "PLSQL_ACCEPTANCE_EXPORT_LINK_INVALID")
        count += 1
    require(count, "PLSQL_ACCEPTANCE_EXPORT_LINK_MISSING")
    return count


def declaration_schemas(text):
    tokens = Dialect.get_or_raise("oracle").tokenize(text)
    headings = []
    for index, token in enumerate(tokens):
        if token.token_type != TokenType.CREATE:
            continue
        pos = index + 1
        while pos < len(tokens) and tokens[pos].text.upper() in {"OR", "REPLACE", "EDITIONABLE", "NONEDITIONABLE"}:
            pos += 1
        if pos >= len(tokens) or tokens[pos].text.upper() not in {"PACKAGE", "FUNCTION", "PROCEDURE", "TRIGGER"}:
            continue
        pos += 2 if tokens[pos].text.upper() == "PACKAGE" and pos + 1 < len(tokens) and tokens[pos + 1].text.upper() == "BODY" else 1
        if pos + 2 < len(tokens) and tokens[pos + 1].token_type == TokenType.DOT:
            name = tokens[pos]
            headings.append((token.start, normalized(name.text, name.token_type == TokenType.IDENTIFIER)))
        else:
            headings.append((token.start, None))
    offsets, names = zip(*headings) if headings else ((), ())
    return offsets, names


def ancestry(node, container):
    while node is not None:
        if node is container:
            return True
        node = node.parent
    return False


def target_value(statement, column, clause):
    if clause == "insert_select" and isinstance(statement, exp.Insert) and isinstance(statement.this, exp.Schema):
        position = next((index for index, field in enumerate(statement.this.expressions) if field is column), None)
        if position is not None:
            pending = [statement.expression]
            projections = []
            while pending:
                node = pending.pop()
                if isinstance(node, exp.Union):
                    pending.extend((node.this, node.expression))
                elif isinstance(node, exp.Select) and position < len(node.expressions):
                    projections.append(node.expressions[position])
            return projections
    assignment = column.parent.parent if isinstance(column.parent, exp.Column) else column.parent
    if clause in {"merge_update", "update_set"} and isinstance(assignment, exp.EQ) and isinstance(assignment.parent, exp.Update):
        if assignment.this is column.parent:
            return [assignment.expression]
    if clause == "merge_insert":
        target = column.parent if isinstance(column.parent, exp.Column) else column
        if isinstance(target.parent, exp.Tuple) and isinstance(target.parent.parent, exp.Insert):
            insert = target.parent.parent
            pairs = zip(insert.this.expressions, insert.expression.expressions)
            return [value for field, value in pairs if field is target]
    return []


def audit_statement_lineage(database, manifest, members):
    raw = {member.path: member.text for member in members if member.text is not None}

    @lru_cache(maxsize=64)
    def headings(path):
        return declaration_schemas(raw[path])

    @lru_cache(maxsize=256)
    def locate(path, start, end):
        text = raw[path]
        require(0 <= start < end <= len(text), "PLSQL_LINEAGE_SQL_SPAN_INVALID")
        stmt = parse_one(text[start:end], read="oracle")
        nodes = {start + item.meta["start"]: item for item in stmt.find_all(exp.Identifier) if "start" in item.meta}
        return stmt, nodes

    def column_at(site, nodes, role, expected, owner):
        column, table = (nodes[site[f"{role}_{field}"]] for field in ("column", "table"))
        require(isinstance(table.parent, exp.Table) and table.parent.this is table, "PLSQL_LINEAGE_TABLE_SITE_INVALID")
        relation = table.parent
        if relation.db:
            name, basis = table_key(relation), "explicit_schema"
        else:
            require(owner, "PLSQL_LINEAGE_OWNER_MISSING")
            name, basis = f"{owner}.{identifier(table)}", "declaring_schema"
        require(f"{name}.{identifier(column)}" == expected and site[f"{role}_binding"] == basis,
                "PLSQL_LINEAGE_COLUMN_SITE_INVALID")
        if isinstance(column.parent, exp.Column) and (qualifier := column.parent.args.get("table")):
            alias = relation.args.get("alias")
            require(identifier(qualifier) == identifier(alias.this if alias else table), "PLSQL_LINEAGE_ALIAS_INVALID")
        require(column.find_ancestor(exp.Select) is table.find_ancestor(exp.Select), "PLSQL_LINEAGE_SELECT_SCOPE_INVALID")
        return column

    records = database.execute(
        "SELECT r.id,r.kind,a.id,a.qualified_name,b.qualified_name,f.relative_path,e.locator_json "
        "FROM relation r JOIN entity a ON a.id=r.from_entity_id JOIN entity b ON b.id=r.to_entity_id "
        "JOIN relation_evidence re ON re.relation_id=r.id JOIN evidence e ON e.id=re.evidence_id "
        "JOIN source_file f ON f.id=e.source_file_id WHERE f.parser_id='oracle-plsql-v2' "
        "AND r.kind IN ('joins_column','transforms_to') AND r.verification_status='CANDIDATE'").fetchall()
    counts, relations, sql_statements = Counter(), set(), set()
    sample = None
    for relation, kind, origin, first, second, path, proof in records:
        site = json.loads(proof)
        start, end = site["sql_start"], site["sql_end"]
        stmt, nodes = locate(path, start, end)
        require(len(re.findall(r"\r\n?|\n", raw[path][:start])) + 1 == site["line_start"]
                and len(re.findall(r"\r\n?|\n", raw[path][:end - 1])) + 1 == site["line_end"], "PLSQL_LINEAGE_LINE_SPAN_INVALID")
        offsets, owners = headings(path)
        index = bisect_right(offsets, start) - 1
        owner = owners[index] if index >= 0 else None
        column = column_at(site, nodes, "source", first if kind == "transforms_to" else second, owner)
        require(isinstance(column.parent, exp.Column), "PLSQL_LINEAGE_READ_SITE_INVALID")
        references = [nodes[position] for position in site.get("source_references", ())]
        require(all(isinstance(item.parent, exp.Column) for item in references), "PLSQL_LINEAGE_PROJECTION_SITE_INVALID")
        clause = site["clause"]
        if kind == "transforms_to":
            written = column_at(site, nodes, "target", second, owner)
            used = references[-1] if references else column
            require(any(ancestry(used, value) for value in target_value(stmt, written, clause)), "PLSQL_LINEAGE_VALUE_SITE_INVALID")
            sample = relation, origin
        else:
            ref = nodes[site["column_reference"]]
            if clause == "merge_on":
                valid = isinstance(stmt, exp.Merge) and ancestry(ref, stmt.args["on"])
            elif clause == "join_on":
                join = ref.find_ancestor(exp.Join)
                valid = bool(join and ancestry(ref, join.args.get("on")))
            else:
                predicate = ref.find_ancestor(exp.EQ)
                valid = clause == "where_join" and bool(predicate and predicate.find_ancestor(exp.Where))
            require(valid, "PLSQL_LINEAGE_JOIN_SITE_INVALID")
        counts[clause] += 1
        relations.add((kind, relation))
        sql_statements.add((kind, path, start))
    require(sample and any(kind == "joins_column" for kind, _ in relations), "PLSQL_LINEAGE_REAL_COVERAGE_MISSING")
    relation, origin = sample
    allowed, denied = Catalog(manifest, database, SCOPES), Catalog(manifest, database, SCOPES[:1])
    graph = allowed.relations(origin, "outgoing", 1, ["CANDIDATE"], ["transforms_to"], 100)
    require(graph and any(row["id"] == relation for row in graph[1]) and allowed.relation_evidence(relation),
            "PLSQL_LINEAGE_GRAPH_MISSING")
    require(denied.relations(origin, "outgoing", 1, ["CANDIDATE"], ["transforms_to"], 100) is None
            and not denied.relation_evidence(relation), "PLSQL_LINEAGE_GRAPH_ACL_INVALID")
    return dict(proofs_by_clause=dict(counts), relations_by_kind=dict(Counter(kind for kind, _ in relations)),
                statements_by_kind=dict(Counter(kind for kind, _, _ in sql_statements)), raw_locators_validated=True,
                graph_acl_validated=True)


def verify(checkout, revision):
    archive, snapshot = archive_checkout(checkout, ("gpu_user", "innova_odi"), DDL, revision=revision)
    members = import_archive(archive, kind="ddl_export")
    lines = {member.path: len(member.text.splitlines()) for member in members if member.text is not None}
    with TemporaryDirectory(prefix="cortex-gpu-plsql-") as directory:
        output = Path(directory) / "candidate"
        source = Source("gpu-db", "ddl_export", "db", snapshot["git_revision"], members, SCOPES)
        build_package(output, "gpu", "gpu-plsql-kabul", (source,))
        manifest = validate_candidate(output, "gpu", file_digest(output / "manifest.json"))
        _, database = open_package(output, "gpu")
        with closing(database):
            counts = audit(database, manifest, lines)
            counts["exported_plsql_dependency_proofs"] = audit_exported_dependencies(database, members)
            lineage = audit_statement_lineage(database, manifest, members)
            statuses = dict(database.execute("SELECT parse_status,count(*) FROM source_file "
                                             "WHERE parser_id='oracle-plsql-v2' GROUP BY parse_status"))
            entities = {f"{kind}:{state}": count for kind, state, count in database.execute(
                "SELECT e.kind,e.verification_status,count(*) FROM entity e JOIN source_file f ON f.id=e.source_file_id "
                "WHERE f.parser_id='oracle-plsql-v2' GROUP BY e.kind,e.verification_status ORDER BY e.kind,e.verification_status")}
    return dict(source=snapshot, plsql_files=statuses, entities=entities, proof_counts=counts, coverage=manifest["coverage"], lineage=lineage,
                package_validated=True, acl_validated=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = verify(args.checkout, args.revision)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
