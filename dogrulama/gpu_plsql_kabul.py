"""Yerel GPU DDL revizyonunda PL/SQL paket bağlarını ve kolon kanıtını doğrular."""

import argparse
import json
from collections import Counter
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from apps.management.publication import validate_candidate
from packages.compiler.build import Source, build_package
from packages.compiler.ingest import import_archive
from packages.compiler.oracle import normalized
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
            statuses = dict(database.execute("SELECT parse_status,count(*) FROM source_file "
                                             "WHERE parser_id='oracle-plsql-v2' GROUP BY parse_status"))
            entities = {f"{kind}:{state}": count for kind, state, count in database.execute(
                "SELECT e.kind,e.verification_status,count(*) FROM entity e JOIN source_file f ON f.id=e.source_file_id "
                "WHERE f.parser_id='oracle-plsql-v2' GROUP BY e.kind,e.verification_status ORDER BY e.kind,e.verification_status")}
    return dict(source=snapshot, plsql_files=statuses, entities=entities, proof_counts=counts, coverage=manifest["coverage"],
                package_validated=True, acl_validated=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    result = verify(args.checkout, args.revision)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
