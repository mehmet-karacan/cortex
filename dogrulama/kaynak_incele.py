#!/usr/bin/env python3
"""Read-only preparation inventory. Never prints source text or credential values.

This is an inspection aid, not the production compiler or a lineage proof. The
XML parser rejects DTD/entity declarations and retains only selected integer
identifiers. SQL/Java/TS observations are explicitly lexical signal counts.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.parsers.expat


REPOSITORIES = (
    "katalog-mcp", "gpu-fusion", "gpu-db", "sky-db",
    "sky-microservis", "sky-spring-ui", "arastirma",
)
TEXT_EXTENSIONS = {".sql", ".java", ".ts", ".tsx", ".js", ".jsx", ".jrxml", ".py"}
SIGNALS = {
    "sql_dynamic_execute_immediate": re.compile(r"\bEXECUTE\s+IMMEDIATE\b", re.I),
    "sql_dbms_sql": re.compile(r"\bDBMS_SQL\s*\.", re.I),
    "sql_database_link_syntax": re.compile(r"\b[A-Za-z][\w$#]*\s*@\s*[A-Za-z][\w$#]*"),
    "java_spring_mapping": re.compile(r"@(?:Request|Get|Post|Put|Delete|Patch)Mapping\b"),
    "java_scheduled": re.compile(r"@Scheduled\b"),
    "java_jpa_table": re.compile(r"@Table\b"),
    "java_native_query": re.compile(r"\bnativeQuery\s*=\s*true\b"),
    "java_procedure_annotation": re.compile(r"@Procedure\b"),
    "java_simple_jdbc_call": re.compile(r"\bSimpleJdbcCall\b"),
    "java_batch_job_or_step_builder": re.compile(r"\b(?:JobBuilder|StepBuilder|JobBuilderFactory|StepBuilderFactory)\b"),
    "ui_fetch_or_axios": re.compile(r"\b(?:fetch\s*\(|axios\s*[.(])"),
    "ui_rtk_query": re.compile(r"\b(?:createApi|fetchBaseQuery|injectEndpoints)\b"),
}
PRIMARY_KEYS = {
    "SnpProject": ("IProject",), "SnpFolder": ("IFolder",),
    "SnpModel": ("IMod",), "SnpSubModel": ("ISmod",),
    "SnpTable": ("ITable",), "SnpCol": ("ICol",), "SnpKey": ("IKey",),
    "SnpJoin": ("IJoin",), "SnpPop": ("IPop",),
    "SnpDataSet": ("IDataSet",), "SnpSrcSet": ("ISrcSet",),
    "SnpSourceTab": ("ISourceTab",), "SnpPopCol": ("IPopCol",),
    "SnpPopMapping": ("IPopCol", "IDataSet"),
    "SnpPopClause": ("IPopClause",), "SnpPackage": ("IPackage",),
    "SnpStep": ("IStep",), "SnpTrt": ("ITrt",),
    "SnpScen": ("ScenNo",), "SnpScenStep": ("ScenNo", "Nno"),
    "SnpScenTask": ("ScenNo", "Nno", "ScenTaskNo"),
    "SnpTxtHeader": ("ITxt",), "SnpExpTxtHeader": ("ITxt",),
    "SnpConnect": ("IConnect",), "SnpLschema": ("ILschema",),
    "SnpPschema": ("IPschema",), "SnpContext": ("IContext",),
}
REFERENCE_RULES = (
    ("SnpCol", "ITable", "SnpTable", "ITable"),
    ("SnpTable", "IMod", "SnpModel", "IMod"),
    ("SnpKeyCol", "IKey", "SnpKey", "IKey"),
    ("SnpKeyCol", "ICol", "SnpCol", "ICol"),
    ("SnpJoin", "ITableFk", "SnpTable", "ITable"),
    ("SnpJoin", "ITablePk", "SnpTable", "ITable"),
    ("SnpJoinCol", "IColFk", "SnpCol", "ICol"),
    ("SnpJoinCol", "IColPk", "SnpCol", "ICol"),
    ("SnpPop", "ITable", "SnpTable", "ITable"),
    ("SnpDataSet", "IPop", "SnpPop", "IPop"),
    ("SnpSrcSet", "IPop", "SnpPop", "IPop"),
    ("SnpSrcSet", "IDataSet", "SnpDataSet", "IDataSet"),
    ("SnpSourceTab", "IPop", "SnpPop", "IPop"),
    ("SnpSourceTab", "ITable", "SnpTable", "ITable"),
    ("SnpSourceTab", "IDataSet", "SnpDataSet", "IDataSet"),
    ("SnpSourceTab", "IPopSub", "SnpPop", "IPop"),
    ("SnpPopCol", "IPop", "SnpPop", "IPop"),
    ("SnpPopCol", "ICol", "SnpCol", "ICol"),
    ("SnpPopCol", "ITxtMap", "SnpTxtHeader", "ITxt"),
    ("SnpPopMapping", "IPopCol", "SnpPopCol", "IPopCol"),
    ("SnpPopMapping", "IDataSet", "SnpDataSet", "IDataSet"),
    ("SnpPopMapping", "ISourceTab", "SnpSourceTab", "ISourceTab"),
    ("SnpPopMapping", "ITxtMap", "SnpTxtHeader", "ITxt"),
    ("SnpPopClause", "IPop", "SnpPop", "IPop"),
    ("SnpPopClause", "ITxtSql", "SnpTxtHeader", "ITxt"),
    ("SnpStep", "IPackage", "SnpPackage", "IPackage"),
    ("SnpStep", "IPop", "SnpPop", "IPop"),
    ("SnpStep", "ITrt", "SnpTrt", "ITrt"),
    ("SnpScen", "IPackage", "SnpPackage", "IPackage"),
    ("SnpScen", "IPop", "SnpPop", "IPop"),
    ("SnpScenStep", "ScenNo", "SnpScen", "ScenNo"),
    ("SnpScenTask", "ScenNo", "SnpScen", "ScenNo"),
    ("SnpLineTrt", "ITrt", "SnpTrt", "ITrt"),
    ("SnpLineTrt", "ColITxt", "SnpTxtHeader", "ITxt"),
    ("SnpLineTrt", "DefITxt", "SnpTxtHeader", "ITxt"),
    ("SnpPschemaCont", "IContext", "SnpContext", "IContext"),
    ("SnpPschemaCont", "ILschema", "SnpLschema", "ILschema"),
    ("SnpPschemaCont", "IPschema", "SnpPschema", "IPschema"),
)
ID_FIELDS = set().union(*PRIMARY_KEYS.values())
ID_FIELDS.update(x for rule in REFERENCE_RULES for x in (rule[1], rule[3]))
ID_FIELDS.update({"Nno", "OrdTrt", "ScenTaskNo", "OkNextStep", "KoNextStep"})


def digest_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def classify_path(relative: Path) -> str:
    parts = set(relative.parts)
    lowered = str(relative).lower()
    if "_next" in parts or "node_modules" in parts or "target" in parts or "dist" in parts:
        return "generated_or_dependency"
    if any(x in parts for x in (".git", ".idea", ".vscode")):
        return "tool_metadata"
    if relative.name.startswith(".env") or relative.suffix.lower() in {".p12", ".pem", ".key", ".jks"}:
        return "sensitive_config_excluded"
    if "test" in parts or "tests" in parts or "security-tests" in parts or ".test." in lowered or ".spec." in lowered:
        return "test_material"
    if relative.suffix.lower() in TEXT_EXTENSIONS or relative.suffix.lower() in {".md", ".json", ".xml", ".toml"}:
        return "candidate_source"
    return "other_or_asset"


def inspect_repository(path: Path) -> dict:
    files = sorted((x for x in path.rglob("*") if x.is_file() and not x.is_symlink()), key=lambda x: x.as_posix())
    extensions, scopes, signals = Counter(), Counter(), Counter()
    manifest_summaries, dependency_shape_counts = [], Counter()
    hash_tree = hashlib.sha256()
    total_bytes = 0
    for file in files:
        relative = file.relative_to(path)
        size = file.stat().st_size
        total_bytes += size
        extensions[file.suffix.lower() or "[none]"] += 1
        scope = classify_path(relative)
        scopes[scope] += 1
        # Aggregate tree digest provides reproducibility without publishing each file hash.
        hash_tree.update(relative.as_posix().encode("utf-8") + b"\0")
        hash_tree.update(bytes.fromhex(digest_file(file)))
        if file.name == "_manifest.json":
            data = json.loads(file.read_text(encoding="utf-8"))
            manifest_summaries.append({
                "path": relative.as_posix(),
                "object_count": data.get("object_count"),
                "counts": data.get("counts"),
                "layout_version": data.get("layout_version"),
            })
        if file.name == "dependencies.json":
            data = json.loads(file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                dependency_shape_counts["documents"] += 1
                for key in ("depends_on", "used_by"):
                    if isinstance(data.get(key), list):
                        dependency_shape_counts[key + "_entries"] += len(data[key])
        if scope in {"candidate_source", "test_material"} and file.suffix.lower() in TEXT_EXTENSIONS:
            content = file.read_text(encoding="utf-8", errors="replace")
            for label, pattern in SIGNALS.items():
                if label.startswith("sql_") and file.suffix.lower() != ".sql":
                    continue
                if label.startswith("java_") and file.suffix.lower() != ".java":
                    continue
                if label.startswith("ui_") and file.suffix.lower() not in {".ts", ".tsx", ".js", ".jsx"}:
                    continue
                # Number of files containing a lexical signal; not relation count.
                if pattern.search(content):
                    signals[label + "_files"] += 1
    return {
        "repository": path.name, "file_count": len(files), "bytes": total_bytes,
        "aggregate_tree_sha256": hash_tree.hexdigest(),
        "extensions": dict(sorted(extensions.items())),
        "classification_counts": dict(sorted(scopes.items())),
        "lexical_signal_file_counts": dict(sorted(signals.items())),
        "database_manifests": manifest_summaries,
        "dependency_metadata_counts": dict(dependency_shape_counts),
        "sql_definition_file_counts": dict(Counter(x.name for x in files if x.name in {"ddl.sql", "spec.sql", "body.sql", "dependencies.json"})),
    }


def inspect_catalog_python(path: Path) -> dict:
    items = []
    for file in sorted(path.rglob("*.py")):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                imports.add(node.module or "")
        items.append({
            "path": file.relative_to(path).as_posix(),
            "imports": sorted(imports),
            "functions": [{"name": node.name, "line_start": node.lineno, "line_end": node.end_lineno}
                          for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))],
        })
    return {"method": "Python AST only; modules not imported or executed", "files": items}


def inspect_odi(path: Path) -> dict:
    if path.stat().st_size > 512 * 1024 * 1024:
        raise ValueError("XML_SIZE_LIMIT")
    parser = xml.parsers.expat.ParserCreate()
    records = defaultdict(list)
    tags, class_counts, fields, field_value_kinds = Counter(), Counter(), Counter(), Counter()
    depth = 0
    current_class = current_field = None
    current_record = None
    value_parts = []
    value_size = 0
    root_name = None

    def forbidden(*args):
        raise ValueError("XML_DTD_OR_ENTITY_REJECTED")

    def start(name, attributes):
        nonlocal depth, current_class, current_field, current_record, value_parts, value_size, root_name
        depth += 1
        if depth > 64:
            raise ValueError("XML_DEPTH_LIMIT")
        tags[name if name in {"SunopsisExport", "Object", "Field", "Admin", "Include", "SmartExportList"} else "[other]"] += 1
        if root_name is None:
            root_name = name if name == "SunopsisExport" else "[other]"
        if name == "Object":
            raw_class = attributes.get("class", "")
            suffix = raw_class.rsplit(".", 1)[-1]
            current_class = suffix if re.fullmatch(r"Snp[A-Za-z0-9]{1,60}", suffix) else "[unrecognized]"
            current_record = {}
            class_counts[current_class] += 1
        elif name == "Field" and current_record is not None:
            raw_name = attributes.get("name", "")
            current_field = raw_name if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", raw_name) else "[unrecognized]"
            fields[current_field] += 1
            value_parts = []
            value_size = 0

    def text(value):
        nonlocal value_size
        if current_field:
            value_size += len(value.encode("utf-8"))
            if value_size > 8 * 1024 * 1024:
                raise ValueError("XML_FIELD_SIZE_LIMIT")
            if current_field in ID_FIELDS and value_size <= 512:
                value_parts.append(value)

    def end(name):
        nonlocal depth, current_class, current_field, current_record, value_parts
        if name == "Field" and current_field:
            if current_field in ID_FIELDS:
                value = "".join(value_parts).strip()
                if value_size <= 512 and re.fullmatch(r"[+-]?\d{1,30}", value):
                    number = int(value)
                    current_record[current_field] = number
                    kind = "positive" if number > 0 else "zero" if number == 0 else "negative"
                else:
                    current_record[current_field] = None
                    kind = "null_empty_or_noninteger"
                field_value_kinds[kind] += 1
            current_field = None
            value_parts = []
        elif name == "Object" and current_record is not None:
            records[current_class].append(current_record)
            current_record = None
            current_class = None
        depth -= 1

    parser.StartElementHandler = start
    parser.CharacterDataHandler = text
    parser.EndElementHandler = end
    parser.StartDoctypeDeclHandler = forbidden
    parser.EntityDeclHandler = forbidden
    parser.ExternalEntityRefHandler = forbidden
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            parser.Parse(block, False)
        parser.Parse(b"", True)

    primary_checks = {}
    for cls, key_fields in PRIMARY_KEYS.items():
        keys = [tuple(row.get(k) for k in key_fields) for row in records[cls]]
        present = [key for key in keys if all(value is not None for value in key)]
        primary_checks[cls] = {"key_fields": key_fields, "rows": len(keys), "keys_present": len(present),
                               "distinct_keys": len(set(present)), "duplicate_rows": len(present) - len(set(present))}
    references = []
    for src, field, target, target_key in REFERENCE_RULES:
        target_counts = Counter(row[target_key] for row in records[target] if row.get(target_key) is not None)
        count = Counter()
        for row in records[src]:
            value = row.get(field)
            if value is None or value <= 0:
                count["absent_or_nonpositive"] += 1
            elif target_counts[value] == 1:
                count["resolved_unique"] += 1
            elif target_counts[value] > 1:
                count["ambiguous"] += 1
            else:
                count["unresolved"] += 1
        references.append({"rule": f"{src}.{field} -> {target}.{target_key}", "source_rows": len(records[src]),
                           **{key: count[key] for key in ("resolved_unique", "unresolved", "ambiguous", "absent_or_nonpositive")}})

    control = []
    for cls, parent, id_field in (("SnpStep", "IPackage", "IStep"), ("SnpScenStep", "ScenNo", "Nno")):
        by_nno = Counter((row.get(parent), row.get("Nno")) for row in records[cls])
        by_id = Counter((row.get(parent), row.get(id_field)) for row in records[cls])
        for field in ("OkNextStep", "KoNextStep"):
            counts = Counter()
            for row in records[cls]:
                value = row.get(field)
                if value is None or value <= 0:
                    counts["absent_or_nonpositive"] += 1
                else:
                    key = (row.get(parent), value)
                    counts["positive_values"] += 1
                    counts["matches_parent_nno"] += by_nno[key] == 1
                    counts["matches_parent_id"] += by_id[key] == 1
            control.append({"source_class": cls, "field": field, "parent_field": parent,
                            "id_field": id_field, **dict(counts)})

    dataset_by_id = {row.get("IDataSet"): row for row in records["SnpDataSet"]}
    pop_by_id = {row.get("IPop"): row for row in records["SnpPop"]}
    col_by_id = {row.get("ICol"): row for row in records["SnpCol"]}
    popcol_by_id = {row.get("IPopCol"): row for row in records["SnpPopCol"]}
    contextual = []
    for cls in ("SnpSourceTab", "SnpSrcSet", "SnpPopClause"):
        resolved = sum(dataset_by_id.get(row.get("IDataSet"), {}).get("IPop") in pop_by_id for row in records[cls])
        contextual.append({"rule": f"{cls}.IDataSet -> SnpDataSet.IPop -> SnpPop", "rows": len(records[cls]), "resolved_chain": resolved})
    matches = sum(col_by_id.get(row.get("ICol"), {}).get("ITable") == pop_by_id.get(row.get("IPop"), {}).get("ITable")
                  and row.get("ICol") in col_by_id and row.get("IPop") in pop_by_id for row in records["SnpPopCol"])
    contextual.append({"rule": "SnpPopCol.ICol owning table equals SnpPop target table", "rows": len(records["SnpPopCol"]), "matching_parent": matches})
    matches = sum(popcol_by_id.get(row.get("IPopCol"), {}).get("IPop") == dataset_by_id.get(row.get("IDataSet"), {}).get("IPop")
                  and row.get("IPopCol") in popcol_by_id and row.get("IDataSet") in dataset_by_id for row in records["SnpPopMapping"])
    contextual.append({"rule": "SnpPopMapping target column and dataset have same SnpPop", "rows": len(records["SnpPopMapping"]), "matching_parent": matches})

    return {
        "file_bytes": path.stat().st_size, "sha256": digest_file(path), "root": root_name,
        "object_count": tags["Object"], "field_count": tags["Field"], "class_count": len(class_counts),
        "class_counts": dict(sorted(class_counts.items())), "field_name_counts": dict(sorted(fields.items())),
        "retained_id_value_kinds": dict(field_value_kinds),
        "primary_key_checks": primary_checks, "reference_checks": references,
        "control_flow_candidate_key_checks": control,
        "contextual_reference_checks": contextual,
        "interpretation": "Only integer reference consistency checked inside this XML. Resolution is not deployed-state, executed-flow, physical-binding, or column-lineage proof.",
        "sensitive_values_emitted": False,
    }


def main():
    argument_parser = argparse.ArgumentParser(description=__doc__)
    argument_parser.add_argument("--sources-root", type=Path, required=True)
    argument_parser.add_argument("--odi-xml", type=Path, required=True)
    argument_parser.add_argument("--output", type=Path, required=True)
    args = argument_parser.parse_args()
    result = {
        "report_format": "project_intelligence_source_inspection_v1",
        "method": "Read-only source hashing, safe aggregate inventory, Python AST structure, and streaming ODI numeric-ID consistency. No application, SQL, Git hook, or model executed.",
        "repositories": [inspect_repository(args.sources_root / repo) for repo in REPOSITORIES],
        "catalog_python_structure": inspect_catalog_python(args.sources_root / "katalog-mcp"),
        "odi": inspect_odi(args.odi_xml),
        "scope_limits": [
            "Archive contents do not prove Git commit or production deployment.",
            "Path classification is a preparation heuristic, not a final allowlist.",
            "Lexical signals can include comments and tests; no AST-level relation claim.",
            "No real model or embedding endpoint was called.",
            "All XML text/credential/host/user values omitted from report.",
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"repositories": len(result["repositories"]),
                      "files": sum(item["file_count"] for item in result["repositories"]),
                      "odi_objects": result["odi"]["object_count"],
                      "odi_classes": result["odi"]["class_count"],
                      "report_written": True}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        # Avoid logging source snippets, raw decoder errors, or XML values.
        print(json.dumps({"error_type": type(error).__name__, "inspection_failed": True}), file=sys.stderr)
        raise SystemExit(1)
