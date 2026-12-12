"""Ham GPU ODI 11g kayıtlarıyla katalog ilişki ve kanıtlarını karşılaştırır."""
import argparse
import json
import re
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from defusedxml import ElementTree

from apps.management.publication import validate_candidate
from packages.compiler.build import Source, build_package
from packages.compiler.ingest import Limits, import_file
from packages.knowledge import file_digest, open_package
from packages.knowledge.catalog import Catalog


FIELDS = {
    "SnpPop": ("IPop", "ITable"),
    "SnpTable": ("ITable",),
    "SnpDataSet": ("IDataSet", "IPop"),
    "SnpSourceTab": ("ISourceTab", "IDataSet", "ITable"),
}
SCOPES = ("catalog:read", "catalog:source.read")
NUMERIC_ID = re.compile(r"[0-9]{1,18}")


def require(condition, code):
    if not condition:
        raise ValueError(code)


def read_source(path):
    records = {kind: {} for kind in FIELDS}
    with path.open("rb") as stream:
        for _, node in ElementTree.iterparse(stream, forbid_dtd=True, forbid_entities=True, forbid_external=True):
            if node.tag != "Object":
                continue
            kind = node.get("class", "").rsplit(".", 1)[-1]
            if kind in FIELDS:
                fields = {field.get("name"): (field.text or "").strip()
                          for field in node.findall("Field") if field.get("name") in FIELDS[kind]}
                values = [fields.get(name, "") for name in FIELDS[kind]]
                key, *references = (int(value) if NUMERIC_ID.fullmatch(value) else None for value in values)
                require(key is not None and key not in records[kind], "ODI_ORACLE_AMBIGUOUS_KEY")
                records[kind][key] = references
            node.clear()
    return records


def expected_edges(records):
    mappings, tables = records["SnpPop"], records["SnpTable"]
    datasets, source_tables = records["SnpDataSet"], records["SnpSourceTab"]
    expected, unresolved = defaultdict(set), Counter()
    for mapping, (target,) in mappings.items():
        if target in {0, None}:
            continue
        if target in tables:
            expected[mapping, "writes", target].add(("SnpPop", mapping, "TargetTable"))
        else:
            unresolved["writes"] += 1
    for source_id, (dataset, table) in source_tables.items():
        mapping, = datasets.get(dataset, (None,))
        if mapping in mappings and table in tables:
            expected[mapping, "reads", table].add(("SnpSourceTab", source_id, "IDataSet"))
        else:
            unresolved["reads"] += 1
    return expected, unresolved


def locator(item, source_hash):
    require(item["source_key"] == "gpu-odi" and item["revision"] == source_hash, "ODI_PROOF_SOURCE_MISMATCH")
    observed = json.loads(item["locator_json"])
    native, = observed["native_key"]
    return observed["xml_class"], int(native), observed.get("field")


def compare_catalog(catalog, denied, mappings, expected, digest):
    observed = {}
    for mapping in sorted(mappings):
        name = f"SnpPop.{mapping}"
        hits, _ = catalog.search(name, ["odi_mapping"], limit=1)
        require(hits and hits[0]["qualified_name"] == name, "ODI_MAPPING_SEARCH_MISMATCH")
        identifier = hits[0]["id"]
        proofs = catalog.evidence([row[0] for row in catalog.entity_evidence(identifier, 10)])
        require({locator(proof, digest) for proof in proofs} == {("SnpPop", mapping, None)}, "ODI_MAPPING_PROOF_MISMATCH")
        require(denied.entity(identifier) is None and not denied.evidence([row["id"] for row in proofs]),
                "ODI_VISIBILITY_MISMATCH")
        nodes, edges, _, partial = catalog.relations(identifier, "outgoing", 1, ["VERIFIED"], ["reads", "writes"], 100)
        require(not partial, "ODI_RELATION_PAGE_INCOMPLETE")
        targets = {row["id"]: row["qualified_name"] for row in nodes}
        for edge in edges:
            target = targets[edge["to_entity_id"]]
            require(target.startswith("SnpTable."), "ODI_TARGET_TYPE_MISMATCH")
            evidence = catalog.evidence([row[0] for row in catalog.relation_evidence(edge["id"])])
            observed[mapping, edge["kind"], int(target.split(".")[1])] = {locator(row, digest) for row in evidence}
    require(observed == expected, "ODI_RELATION_OR_PROOF_MISMATCH")


def run(path, expected_hash):
    require(path.stat().st_size <= 64 * 1024**2 and file_digest(path) == expected_hash, "ODI_INPUT_HASH_MISMATCH")
    records = read_source(path)
    mappings = records["SnpPop"]
    expected, unresolved = expected_edges(records)
    require(mappings and {kind for _, kind, _ in expected} == {"reads", "writes"}, "ODI_INPUT_COVERAGE_EMPTY")
    with path.open("rb") as stream:
        member = import_file(stream, "gpu-odi.xml", Limits(file=64 * 1024**2), kind="odi_export")
    require(member.sha256 == expected_hash, "ODI_IMPORT_HASH_MISMATCH")
    source = Source("gpu-odi", "odi_export", "odi", member.sha256, (member,), SCOPES)
    with TemporaryDirectory(prefix="cortex-odi-kabul-") as scratch:
        candidate = Path(scratch) / "candidate"
        build_package(candidate, "gpu", "gpu-odi-kabul", (source,))
        manifest = validate_candidate(candidate, "gpu", file_digest(candidate / "manifest.json"))
        require(not manifest["compatibility"]["activation_allowed"], "ODI_PACKAGE_ACTIVATION_MISMATCH")
        _, database = open_package(candidate, "gpu")
        with closing(database):
            catalog, denied = (Catalog(manifest, database, scopes) for scopes in (SCOPES, SCOPES[:1]))
            count = database.execute("SELECT count(*) FROM entity WHERE kind='odi_mapping'").fetchone()[0]
            require(count == len(mappings), "ODI_MAPPING_COUNT_MISMATCH")
            compare_catalog(catalog, denied, mappings, expected, member.sha256)
            missing_key = f"SnpPop.{max(mappings) + 1}"
            hits, _ = catalog.search(missing_key, ["odi_mapping"], limit=1)
            require(not hits, "ODI_UNKNOWN_MAPPING_REJECTED_INCORRECTLY")
    return {
        "status": "PASS",
        "input_sha256": expected_hash,
        "compiler_version": manifest["provenance"]["compiler_version"],
        "exact_mapping_with_evidence": len(mappings),
        "verified_relations_by_kind": Counter(kind for _, kind, _ in expected),
        "verified_relation_proofs": sum(map(len, expected.values())),
        "unresolved_read_write_references": {kind: unresolved[kind] for kind in ("reads", "writes")},
        "known_limitations": manifest["coverage"]["known_limitations"],
        "states": {"unauthorized_proof": "DENIED", "unknown_mapping": "NO_MATCH", "activation": "DISABLED"},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.export, args.sha256), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
