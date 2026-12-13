"""GPU ODI adayındaki fiziksel ilişkileri ham export kimlikleriyle karşılaştırır."""

import argparse
import json
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from defusedxml.ElementTree import iterparse
from sqlglot import exp, parse_one

from apps.management.publication import validate_candidate
from packages.compiler.build import Source, build_package
from packages.compiler.ingest import Limits, import_file
from packages.compiler.odi import _mask_odi_variables
from packages.compiler.odi_lineage import file_resource_name
from packages.compiler.oracle import identifier
from packages.knowledge import file_digest, open_package
from packages.knowledge.catalog import Catalog, oracle_key


IDS = dict(SnpModel="IMod", SnpTable="ITable", SnpCol="ICol", SnpContext="IContext", SnpLschema="ILschema",
           SnpPschema="IPschema", SnpPop="IPop", SnpSourceTab="ISourceTab", SnpDataSet="IDataSet", SnpPopCol="IPopCol",
           SnpMapExpr="IMapExpr", SnpMapExprRef="IMapExprRef", SnpMapAttr="IMapAttr", SnpMapRef="IMapRef",
           SnpMapConn="IMapConn", SnpMapCp="IMapCp", SnpMapComp="IMapComp", SnpPhyNode="IPhyNode",
           SnpExecUnit="IExecUnit", SnpDeploySpec="IDeploySpec", SnpTxtHeader="ITxt")
FIELDS = set(IDS.values()) | {"IConnect", "LschemaName", "SchemaName", "TechIntName", "ResName", "ContextCode", "OptCtxCode",
                            "IOwnerMapping", "IRefId", "IOwnerMapComp", "IOwnerMapCp", "IOwnerMapExpr", "IOwnerMapAttr",
                            "IRefMapAttr", "IStartMapCp", "IEndMapCp", "IOwnerDs", "ITxtMap", "AdapterIntfType",
                            "SrcTabAlias", "ColName", "ISrcSet", "IndWorkTarg", "Txt"}
SCOPES = ("catalog:read", "catalog:source.read")


def _index(path):
    records = {}
    with path.open("rb") as stream:
        for _, node in iterparse(stream, forbid_dtd=True, forbid_entities=True, forbid_external=True):
            if node.tag != "Object":
                continue
            kind = node.get("class", "").rsplit(".", 1)[-1]
            if kind in IDS or kind in {"SnpPschemaCont", "SnpPopMapping"}:
                row = {field.get("name"): (field.text or "").strip() for field in node.findall("Field")
                       if field.get("name") in FIELDS}
                names = (("IContext", "ILschema") if kind == "SnpPschemaCont" else
                         ("IPopCol", "IDataSet") if kind == "SnpPopMapping" else (IDS[kind],))
                values = tuple(row.get(name) for name in names)
                if all(values):
                    key = (kind, *values)
                    if key in records:
                        raise ValueError("ODI_ACCEPTANCE_DUPLICATE")
                    records[key] = row
            node.clear()
    return records


def _require(condition, code):
    if not condition:
        raise ValueError(code)


def _legacy_proof(original, datasets, columns, kind, row, src_col, dst_col, context, proof):
    output = original["SnpPopCol", row["IPopCol"]] if kind == "SnpPopMapping" else row
    dataset = row.get("IDataSet") if kind == "SnpPopMapping" else next(iter(datasets[output["IPop"]]), None)
    text_ref, input_ref, *support = (tuple(ref) for ref in proof["via"])
    input_row = original[input_ref]
    _require(output["ICol"] == dst_col and original["SnpDataSet", dataset]["IPop"] == output["IPop"]
             and input_row["IDataSet"] == dataset and text_ref == ("SnpTxtHeader", row["ITxtMap"]),
             "ODI_11G_NATIVE_ATTRIBUTE_MISMATCH")
    expression = _mask_odi_variables(original[text_ref]["Txt"])
    statement = "SELECT " + expression if expression.upper().startswith("DISTINCT") else expression
    tree = parse_one(statement, read="oracle")
    name = oracle_key(original["SnpCol", src_col]["ColName"])
    for node in tree.find_all(exp.Column):
        if identifier(node.this) == name and not node.catalog:
            qualifier = identifier(node.args["table"]) if node.args.get("table") else None
            matches = []
            missing = {None, "", "0", "-1", "null"}
            for source_id, fields in columns[dataset]:
                if row.get("ISrcSet") not in missing and fields.get("ISrcSet") not in missing | {row["ISrcSet"]}:
                    continue
                if node.db and not _qualified_source(original, fields, context, node, support):
                    continue
                if not node.db:
                    if support or (qualifier is not None and oracle_key(fields.get("SrcTabAlias", "")) != qualifier):
                        continue
                if qualifier is None and row.get("ISourceTab") not in missing | {source_id}:
                    continue
                matches.append((source_id, fields["ITable"]))
            if qualifier is not None and len(matches) != 1:
                continue
            candidates = [(source_id, found) for source_id, table in matches for found in columns[table, name]]
            if candidates == [(input_ref[1], src_col)]:
                return
    raise ValueError("ODI_11G_INPUT_EXPRESSION_MISMATCH")


def _qualified_source(original, fields, context, column, support):
    if len(support) != 4:
        return False
    table, model, binding, schema = support
    if table != ("SnpTable", fields.get("ITable")) or not all(key in original for key in support):
        return False
    datastore, source_model, context_binding, physical = (original[key] for key in support)
    logical = original.get(("SnpLschema", context_binding.get("ILschema")), {})
    return (
        model == ("SnpModel", datastore.get("IMod"))
        and binding == ("SnpPschemaCont", context, context_binding.get("ILschema"))
        and schema == ("SnpPschema", context_binding.get("IPschema"))
        and source_model.get("TechIntName") == "ORACLE"
        and logical.get("LschemaName") == source_model.get("LschemaName")
        and fields.get("LschemaName") in {None, "", "0", "-1", source_model.get("LschemaName")}
        and oracle_key(datastore.get("ResName", "")) == identifier(column.args["table"])
        and oracle_key(physical.get("SchemaName", "")) == identifier(column.args["db"])
    )


def audit(database, manifest, original):
    counts = Counter()
    datasets, columns, logical_schemas = defaultdict(list), defaultdict(list), defaultdict(list)
    for (kind, index, *rest), row in original.items():
        if kind == "SnpDataSet":
            datasets[row.get("IPop")].append(index)
        elif kind == "SnpSourceTab":
            columns[row.get("IDataSet")].append((index, row))
        elif kind == "SnpCol" and row.get("ColName"):
            columns[row.get("ITable"), oracle_key(row["ColName"])].append(index)
        elif kind == "SnpLschema":
            logical_schemas[row.get("LschemaName")].append(index)
    contexts = defaultdict(list)
    for (kind, index, *_), row in original.items():
        if kind == "SnpContext":
            contexts[row.get("ContextCode")].append(index)
    query = "SELECT qualified_name,display_name,properties_json,id FROM entity WHERE kind='odi_physical_datastore'"
    for name, label, data, identifier in database.execute(query):
        row = json.loads(data)
        ctx, schema, table = (row[field] for field in ("context_id", "physical_schema_id", "datastore_id"))
        source = original["SnpTable", table]
        model = original["SnpModel", source["IMod"]]
        logical, = logical_schemas[model["LschemaName"]]
        technology = model["TechIntName"]
        _require(original["SnpPschemaCont", ctx, logical]["IPschema"] == schema and technology in {"ORACLE", "FILE"},
                 "ODI_PHYSICAL_BINDING_MISMATCH")
        if technology == "FILE":
            resource = file_resource_name(source.get("ResName"))
            _require(row.get("technology") == "FILE" and row.get("resource_name_resolved") is (resource is not None)
                     and label == (resource or "Dosya veri deposu"), "ODI_FILE_RESOURCE_MISMATCH")
            counts["file_datastores"] += 1
        else:
            owner = original["SnpPschema", schema]["SchemaName"]
            _require(label == oracle_key(owner) + "." + oracle_key(source["ResName"]), "ODI_ORACLE_DATASTORE_MISMATCH")
        _require(name == f"physical_table.{ctx}.{schema}.{table}", "ODI_PHYSICAL_KEY_MISMATCH")
        counts["physical_datastores"] += 1
        sample = identifier
    query = ("SELECT e.locator_json FROM relation r JOIN relation_evidence re ON re.relation_id=r.id "
             "JOIN evidence e ON e.id=re.evidence_id WHERE r.kind='stages_in' AND r.verification_status='VERIFIED'")
    for (data,) in database.execute(query):
        proof = json.loads(data)
        mapping = original["SnpPop", *proof["native_key"]]
        context, = contexts[mapping["OptCtxCode"]]
        logical, = logical_schemas[mapping["LschemaName"]]
        _require(mapping["IndWorkTarg"] == "0" and proof["via"] == [["SnpPschemaCont", context, logical]]
                 and ("SnpPschemaCont", context, logical) in original, "ODI_STAGING_BINDING_MISMATCH")
        counts["verified_stages_in"] += 1
    query = ("SELECT a.qualified_name,b.qualified_name,e.locator_json FROM relation r JOIN entity a ON a.id=r.from_entity_id "
             "JOIN entity b ON b.id=r.to_entity_id JOIN relation_evidence re ON re.relation_id=r.id "
             "JOIN evidence e ON e.id=re.evidence_id WHERE a.kind='odi_physical_column' AND b.kind='odi_physical_column' "
             "AND r.kind='transforms_to' AND r.verification_status='VERIFIED'")
    for origin, target, proof in database.execute(query):
        _, ctx1, _, src_table, src_col = origin.split(".")
        _, ctx2, _, dst_table, dst_col = target.split(".")
        stored = json.loads(proof)
        _require(ctx1 == ctx2 and original["SnpCol", src_col]["ITable"] == src_table
                 and original["SnpCol", dst_col]["ITable"] == dst_table, "ODI_COLUMN_BINDING_MISMATCH")
        kind = stored["xml_class"]
        source = original[kind, *stored["native_key"]]
        if kind == "SnpMapExprRef":
            expression = original["SnpMapExpr", source["IOwnerMapExpr"]]
            for attribute, column in ((source["IRefMapAttr"], src_col), (expression["IOwnerMapAttr"], dst_col)):
                native = original["SnpMapAttr", attribute]["IMapRef"]
                _require(original["SnpMapRef", native]["IRefId"] == column, "ODI_12C_NATIVE_ATTRIBUTE_MISMATCH")
        else:
            _legacy_proof(original, datasets, columns, kind, source, src_col, dst_col, ctx1, stored)
        counts["physical_column_proofs"] += 1
    _require(counts["physical_datastores"] and counts["physical_column_proofs"], "ODI_EMPTY_LINEAGE")
    allowed = Catalog(manifest, database, SCOPES)
    _require(allowed.entity(sample) is not None, "ODI_VISIBLE_LINEAGE_MISSING")
    denied = Catalog(manifest, database, SCOPES[:1])
    _require(denied.entity(sample) is None, "ODI_LINEAGE_VISIBILITY_MISMATCH")
    counts.update(dict(database.execute("SELECT 'verified_'||kind,count(*) FROM relation WHERE verification_status='VERIFIED' "
                                        "AND kind IN ('reads_physical','writes_physical','transforms_to','feeds_expression','uses_expression',"
                                        "'used_in_condition') GROUP BY kind")))
    return dict(counts)


def verify(path):
    original = _index(path)
    with path.open("rb") as stream:
        member = import_file(stream, "export.xml", Limits(file=64 * 1024**2), kind="odi_export")
    with TemporaryDirectory(prefix="cortex-odi-lineage-") as directory:
        output = Path(directory) / "candidate"
        source = Source("gpu-odi", "odi_export", "odi", member.sha256, (member,), SCOPES)
        build_package(output, "gpu", "gpu-odi-lineage", (source,))
        manifest = validate_candidate(output, "gpu", file_digest(output / "manifest.json"))
        _, database = open_package(output, "gpu")
        with closing(database):
            counts = audit(database, manifest, original)
            parser = database.execute("SELECT parser_id FROM source_file").fetchone()[0]
        return dict(input_sha256=member.sha256, profile=parser, counts=counts, coverage=manifest["coverage"],
                    qualified_scope="local_export_topology", package_validated=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exports", nargs="+", type=Path)
    args = parser.parse_args()
    print(json.dumps([verify(path) for path in args.exports], indent=2, ensure_ascii=False))
