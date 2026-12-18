import unittest
import sqlite3
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from apps.management.publication import validate_candidate
from packages.compiler.build import Source, build_package
from packages.compiler.ingest import SourceFile, digest, import_file
from packages.knowledge import file_digest

from packages.compiler.odi import analyze_odi, sanitize_odi


def object_xml(kind, **fields):
    elements = "".join(f'<Field name="{name}">{value}</Field>' for name, value in fields.items())
    return f'<Object class="com.sunopsis.dwg.dbobj.{kind}">{elements}</Object>'


class OdiTests(unittest.TestCase):
    def test_dataset_resolves_even_without_direct_mapping_id(self):
        xml = [
            object_xml("SnpSourceTab", ISourceTab=2, IDataSet=5, ITable=7, Password="omit-me"),
            object_xml("SnpDataSet", IDataSet=5, IPop=3),
            object_xml("SnpPop", IPop=3, PopName="Interface"),
            object_xml("SnpTable", ITable=7, TableName="Source"),
        ]
        output = analyze_odi("<SunopsisExport>" + "".join(xml) + "</SunopsisExport>")
        self.assertEqual([(item.kind, item.target) for item in output.relations], [("reads", ("odi_datastore", "SnpTable.7"))])
        self.assertNotIn("omit-me", repr(output))

    def test_package_and_scenario_step_identity(self):
        xml = [
            object_xml("SnpPackage", IPackage=8),
            object_xml("SnpStep", IPackage=8, IStep=4, Nno=2, OkNextStep=9),
            object_xml("SnpStep", IPackage=8, IStep=9, Nno=3),
            object_xml("SnpScen", ScenNo=8),
            object_xml("SnpScenStep", ScenNo=8, Nno=2, OkNextStep=3),
            object_xml("SnpScenStep", ScenNo=8, Nno=3),
        ]
        result = analyze_odi("<Root>" + "".join(xml) + "</Root>")
        self.assertEqual([item.target[1] for item in result.relations if item.kind == "routes_to"],
                         ["SnpStep.8.9", "SnpScenStep.8.3"])
        self.assertEqual(len(result.entities), 6)

    def test_ambiguous_reference_and_xml_rejected(self):
        result = analyze_odi("<!DOCTYPE a><a/>")
        self.assertEqual(result.gaps, ["ODI_PARSE_REJECTED"])
        row = object_xml("SnpTable", ITable=1)
        result = analyze_odi(f"<a>{row}{row}</a>")
        self.assertIn("ODI_DUPLICATE_IDENTITIES", result.gaps)
        self.assertFalse(result.entities)

    def test_newer_export_header_rejects_overlapping_11g_objects(self):
        row = object_xml("SnpPop", IPop=1, PopName="LegacyOnly")
        for header in ('RepositoryVersion="05.02.02.09" OdiVersion="12.2.1"',
                       'RepositoryVersion="05.02.02.09"', 'OdiVersion="12.2.1"'):
            with self.subTest(header=header):
                xml = f'<SunopsisExport><Admin {header}/>{row}</SunopsisExport>'
                result = analyze_odi(xml)
                self.assertEqual(result.gaps, ["ODI_VERSION_UNSUPPORTED"])
                self.assertFalse(result.entities)
                with self.assertRaisesRegex(ValueError, "^ODI_VERSION_UNSUPPORTED$"):
                    sanitize_odi(xml.encode())

    def test_11g_export_header_is_accepted(self):
        row = object_xml("SnpTable", ITable=1, TableName="LegacyName")
        xml = (f'<SunopsisExport><Admin RepositoryVersion="04.03.04.02" '
               f'OdiVersion="11.1.1.9.0 - 27/04/2015"/>{row}</SunopsisExport>')
        result = analyze_odi(sanitize_odi(xml.encode()))
        self.assertEqual([entity.name for entity in result.entities], ["SnpTable.1"])

    def test_product_import_rejects_12c_even_with_a_legacy_header(self):
        modern = object_xml("SnpMapping", IMapping=10, Name="ModernMapping")
        legacy = object_xml("SnpTable", ITable=1, TableName="LegacyTable")
        for header in ('OdiVersion="12.2.1" RepositoryVersion="05.02.02.09"',
                       'OdiVersion="11.1.1.9.0" RepositoryVersion="04.03.04.02"'):
            with self.subTest(header=header):
                data = f"<SunopsisExport><Admin {header}/>{legacy}{modern}</SunopsisExport>".encode()
                with self.assertRaisesRegex(ValueError, "^ODI_VERSION_UNSUPPORTED$"):
                    import_file(BytesIO(data), "export.xml", kind="odi_export")

    def test_legacy_12c_snapshot_cannot_build_a_new_candidate(self):
        data = ('<SunopsisExport><Admin OdiVersion="12.2.1" RepositoryVersion="05.02.02.09"/>'
                + object_xml("SnpMapping", IMapping=10, Name="ModernMapping") + "</SunopsisExport>").encode()
        historical = SourceFile("export.xml", digest(data), sanitize_odi(data), "ACCEPTED")
        with TemporaryDirectory() as directory:
            package = Path(directory) / "candidate"
            with self.assertRaisesRegex(ValueError, "^ODI_VERSION_UNSUPPORTED$"):
                build_package(package, "gpu", "snapshot", [
                    Source("odi", "odi_export", "odi", "revision", (historical,), ("catalog:read",)),
                ])
            self.assertFalse(package.exists())

    def test_historical_12c_package_is_rejected_at_the_publication_gate(self):
        data = ('<SunopsisExport><Admin OdiVersion="12.2.1" RepositoryVersion="05.02.02.09"/>'
                + object_xml("SnpMapping", IMapping=10, Name="ModernMapping") + "</SunopsisExport>").encode()
        historical = SourceFile("export.xml", digest(data), sanitize_odi(data), "ACCEPTED")
        with TemporaryDirectory() as directory:
            package = Path(directory) / "candidate"
            manifest = build_package(package, "gpu", "snapshot", [
                Source("renamed-source", "odi_export", "workflow", "revision", (historical,), ("catalog:read",)),
            ], analyze_file=lambda entry, _kind: analyze_odi(entry.text))
            fingerprint = file_digest(package / "manifest.json")
            self.assertEqual(validate_candidate(package, "gpu", fingerprint), manifest)
            with self.assertRaisesRegex(ValueError, "^ODI_VERSION_UNSUPPORTED$"):
                validate_candidate(package, "gpu", fingerprint, for_publication=True)

    def test_12c_connectors_require_common_owner_and_strip_literals(self):
        rows = [
            '<Admin RepositoryVersion="05.02.02.09" OdiVersion="12.2.1"/>',
            object_xml("SnpMapping", IMapping=10, Name="Flow"),
            object_xml("SnpMapComp", IMapComp=20, IOwnerMapping=10, Name="Source"),
            object_xml("SnpMapComp", IMapComp=21, IOwnerMapping=10, Name="Destination"),
            object_xml("SnpMapCp", IMapCp=30, IOwnerMapComp=20),
            object_xml("SnpMapCp", IMapCp=31, IOwnerMapComp=21),
            object_xml("SnpMapConn", IMapConn=40, IOwnerMapping=10, IStartMapCp=30, IEndMapCp=31),
            object_xml("SnpMapConn", IMapConn=41, IOwnerMapping=11, IStartMapCp=30, IEndMapCp=31),
            object_xml("SnpMapAttr", IMapAttr=50, IOwnerMapCp=31, Name="KEY"),
            object_xml("SnpMapExpr", IMapExpr=60, IOwnerMapAttr=50, Txt="NVL(SOURCE.KEY, 'hidden-literal')"),
        ]
        raw = ("<SunopsisExport>" + "".join(rows) + "</SunopsisExport>").encode()
        sanitized = sanitize_odi(raw)
        self.assertNotIn("hidden-literal", sanitized)
        result = analyze_odi(sanitized)
        self.assertEqual(result.parser, "odi-12c-v4")
        self.assertEqual(len([link for link in result.relations if link.origin == ("odi_connector_port", "SnpMapCp.30")]), 1)
        self.assertIn("ODI_REFERENCES_UNRESOLVED", result.gaps)
        expression = next(entity.proof.excerpt for entity in result.entities if entity.kind == "odi_expression")
        self.assertIn("SOURCE.KEY", expression)
        self.assertIn("?", expression)

    def test_11g_physical_column_lineage_needs_mapping_context(self):
        tagged = object_xml
        rows = [tagged("SnpContext", IContext=1, ContextCode="DEV"),
                tagged("SnpLschema", ILschema=2, LschemaName="LOGICAL"),
                tagged("SnpConnect", IConnect=3, ConName="SERVER", Pass="excluded-password"),
                tagged("SnpPschema", IPschema=4, IConnect=3, SchemaName="APP"),
                tagged("SnpPschemaCont", IContext=1, ILschema=2, IPschema=4),
                tagged("SnpModel", IMod=5, ModName="MODEL", LschemaName="LOGICAL", TechIntName="ORACLE"),
                tagged("SnpTable", ITable=6, IMod=5, ResName="T_IN", TableName="INPUT"),
                tagged("SnpTable", ITable=7, IMod=5, ResName="T_OUT", TableName="OUTPUT"),
                tagged("SnpCol", ICol=8, ITable=6, ColName="ID"), tagged("SnpCol", ICol=9, ITable=7, ColName="ID"),
                tagged("SnpPop", IPop=10, ITable=7, OptCtxCode="DEV", LschemaName="LOGICAL"),
                tagged("SnpDataSet", IDataSet=11, IPop=10),
                tagged("SnpSourceTab", ISourceTab=12, IDataSet=11, ITable=6, SrcTabAlias="SRC", LschemaName="LOGICAL"),
                tagged("SnpPopCol", IPopCol=13, IPop=10, ICol=9),
                tagged("SnpPopMapping", IPopCol=13, IDataSet=11, ISourceTab=12, ITxtMap=14),
                tagged("SnpTxtHeader", ITxt=14, Txt="NVL(SRC.ID, 'secret-literal')")]
        for context, expected in (("DEV", True), ("OTHER", False)):
            with self.subTest(context=context):
                xml = ("<Root>" + "".join(rows).replace('name="OptCtxCode">DEV', f'name="OptCtxCode">{context}') + "</Root>")
                sanitized = sanitize_odi(xml.encode())
                self.assertNotIn("excluded-password", sanitized)
                self.assertNotIn("secret-literal", sanitized)
                result = analyze_odi(sanitized)
                self.assertTrue(any(r.origin == ("odi_column", "SnpCol.8") and r.target == ("odi_column", "SnpCol.9")
                                    for r in result.relations))
                self.assertEqual(any(r.origin[0] == r.target[0] == "odi_physical_column" for r in result.relations), expected)
        original = "<Root>" + "".join(rows) + "</Root>"
        ddl = "CREATE TABLE APP.T_IN (ID NUMBER); CREATE TABLE APP.T_OUT (ID NUMBER);"
        xml = sanitize_odi(original.encode())
        with TemporaryDirectory() as directory:
            sources = [Source("odi", "odi_export", "odi", "fixture", (SourceFile("sample.xml", digest(xml.encode()), xml, "ACCEPTED"),), ("catalog:read",)),
                       Source("ddl", "ddl_export", "ddl", "fixture", (SourceFile("schema.sql", digest(ddl.encode()), ddl, "ACCEPTED"),), ("catalog:read",))]
            package = Path(directory) / "package"
            build_package(package, "gpu", "fixture", sources)
            with closing(sqlite3.connect(package / "knowledge.sqlite")) as database:
                matches = database.execute("SELECT a.kind,b.kind,r.verification_status,count(DISTINCT l.evidence_id) "
                                           "FROM relation r JOIN entity a ON a.id=r.from_entity_id JOIN entity b ON b.id=r.to_entity_id "
                                           "JOIN relation_evidence l ON l.relation_id=r.id WHERE r.kind='maps_to' AND b.kind IN ('table','column') "
                                           "GROUP BY r.id ORDER BY a.kind").fetchall()
                self.assertEqual(len(matches), 4)
                self.assertTrue(all(status == "VERIFIED" and proofs >= 2 for _, _, status, proofs in matches))
                from apps.management.analysis_repair import _deterministic_odi
                origin, target, proof = database.execute("SELECT r.from_entity_id,r.to_entity_id,l.evidence_id FROM relation r "
                    "JOIN relation_evidence l ON l.relation_id=r.id JOIN evidence e ON e.id=l.evidence_id "
                    "WHERE r.kind='transforms_to' AND json_extract(e.locator_json,'$.field')='ITxtMap' AND r.verification_status='VERIFIED' LIMIT 1").fetchone()
                completed, count = _deterministic_odi(database, {"batches": [{"units": [{"id": "repair-fixture", "state": "OPEN",
                    "reason": "ANALYSIS_OUTPUT_SHAPE", "kind": "odi_mapping", "entities": [origin, target], "evidence_ids": [proof]}]}]})
                self.assertEqual(completed, {"repair-fixture"})
                self.assertEqual(count, 1)
                self.assertEqual(database.execute("SELECT verification_status FROM entity WHERE kind='transformation'").fetchone(), ("VERIFIED",))
        for qualified, expected in (("APP.T_IN.ID", True), ("OTHER.T_IN.ID", False), ("APP.T_OUT.ID", False)):
            with self.subTest(qualified=qualified):
                result = analyze_odi(sanitize_odi(original.replace("SRC.ID", qualified).encode()))
                edges = [r for r in result.relations if r.origin == ("odi_column", "SnpCol.8")
                         and r.target == ("odi_column", "SnpCol.9") and r.kind == "transforms_to"]
                self.assertEqual(bool(edges), expected)
                if edges:
                    self.assertIn(["SnpPschema", "4"], edges[0].proof.locator["via"])


    def test_11g_distinguishes_declared_staging_from_existing_target_model(self):
        rows = [
            object_xml("SnpContext", IContext=1, ContextCode="DEV"),
            object_xml("SnpLschema", ILschema=2, LschemaName="TARGET"),
            object_xml("SnpLschema", ILschema=3, LschemaName="STAGING"),
            object_xml("SnpConnect", IConnect=4, ConName="SERVER"),
            object_xml("SnpPschema", IPschema=5, IConnect=4, SchemaName="APPLICATION"),
            object_xml("SnpPschema", IPschema=6, IConnect=4, SchemaName="TEMPORARY"),
            object_xml("SnpPschemaCont", IContext=1, ILschema=2, IPschema=5),
            object_xml("SnpPschemaCont", IContext=1, ILschema=3, IPschema=6),
            object_xml("SnpModel", IMod=10, ModName="APP", LschemaName="TARGET", TechIntName="ORACLE"),
            object_xml("SnpTable", ITable=11, IMod=10, ResName="T_OUT", TableName="Output"),
            object_xml("SnpPop", IPop=12, ITable=11, LschemaName="STAGING", IndWorkTarg=0, OptCtxCode="DEV"),
            object_xml("SnpPop", IPop=13, ITable=11, LschemaName="STAGING", OptCtxCode="DEV"),
        ]
        result = analyze_odi(sanitize_odi(("<Root>" + "".join(rows) + "</Root>").encode()))
        target = next(edge for edge in result.relations if edge.kind == "writes_physical")
        self.assertEqual(target.origin, ("odi_mapping", "SnpPop.12"))
        self.assertEqual(target.target, ("odi_physical_datastore", "physical_table.1.5.11"))
        stage = next(edge for edge in result.relations if edge.kind == "stages_in")
        self.assertEqual(stage.target, ("odi_physical_schema", "SnpPschema.6"))
        self.assertNotIn(("odi_mapping", "SnpPop.13"), {edge.origin for edge in result.relations if edge.kind == "writes_physical"})

    def test_11g_file_binding_is_symbolic_and_does_not_disclose_resource_path(self):
        rows = [
            object_xml("SnpContext", IContext=1, ContextCode="DEV"),
            object_xml("SnpLschema", ILschema=2, LschemaName="FILES"),
            object_xml("SnpConnect", IConnect=3, ConName="SERVER"),
            object_xml("SnpPschema", IPschema=4, IConnect=3, SchemaName="DIRECTORY"),
            object_xml("SnpPschemaCont", IContext=1, ILschema=2, IPschema=4),
            object_xml("SnpModel", IMod=5, ModName="FILES", LschemaName="FILES", TechIntName="FILE"),
            object_xml("SnpTable", ITable=6, IMod=5, ResName="/private/#PROJECT.INPUT", TableName="Input"),
            object_xml("SnpPop", IPop=10, OptCtxCode="DEV"),
            object_xml("SnpDataSet", IDataSet=11, IPop=10),
            object_xml("SnpSourceTab", ISourceTab=12, IDataSet=11, ITable=6, LschemaName="FILES"),
        ]
        raw = ("<Root>" + "".join(rows) + "</Root>").encode()
        sanitized = sanitize_odi(raw)
        self.assertNotIn("/private/", sanitized)
        result = analyze_odi(sanitized)
        datastore = next(e for e in result.entities if e.kind == "odi_physical_datastore")
        self.assertEqual(datastore.properties["technology"], "FILE")
        self.assertFalse(datastore.properties["resource_name_resolved"])
        self.assertTrue(any(edge.kind == "reads_physical" and edge.target == datastore.key for edge in result.relations))
        self.assertIn("ODI_FILE_RESOURCE_UNRESOLVED", result.gaps)
        other = analyze_odi(sanitized.replace('name="OptCtxCode">DEV', 'name="OptCtxCode">OTHER'))
        self.assertFalse(any(edge.kind == "reads_physical" for edge in other.relations))

    def test_odi_masks_unicode_in_literals_without_admitting_raw_references(self):
        from packages.compiler.odi import _safe_expression

        result = _safe_expression("NVL(SRC.ID, 'ölçüm: eski değer')")
        self.assertIsNotNone(result)
        self.assertIn("SRC.ID", result)
        self.assertNotIn("eski", result)
        self.assertIsNone(_safe_expression("NVL(SRC.ID, 'value@blocked')"))
        self.assertIsNone(_safe_expression("SRC.ID; SELECT HIDDEN.VALUE FROM HIDDEN"))

    def test_odi_qualified_variables_are_values_and_never_expanded(self):
        from packages.compiler.odi import _safe_expression

        result = _safe_expression("NVL(SRC.ID, #GLOBAL.LAST_ID)")
        self.assertIsNotNone(result)
        self.assertIn("SRC.ID", result)
        self.assertNotIn("LAST_ID", result)
        self.assertEqual(_safe_expression("NVL(SRC.ID, #LAST_ID)"), result)
        self.assertIsNone(_safe_expression("NVL(SRC.ID, #GLOBAL.LAST_ID.FIELD)"))
        self.assertIsNone(_safe_expression("NVL(SRC.ID, <% dynamic_script %>)"))

    def test_odi_distinct_projection_requires_one_column(self):
        from packages.compiler.odi import _safe_expression
        from packages.compiler.odi_lineage import _columns

        expression = _safe_expression("DISTINCT(SRC.ID)")
        self.assertEqual(_columns(expression), [(None, "SRC", "ID")])
        self.assertIsNone(_safe_expression("DISTINCT(SRC.ID, SRC.VALUE)"))
        self.assertIsNone(_safe_expression("DISTINCT(SELECT SRC.ID FROM SRC)"))

    def test_odi_count_star_has_no_column_dependency(self):
        from packages.compiler.odi_lineage import _columns

        self.assertEqual(_columns("COUNT(*)"), [])
        self.assertEqual(_columns("NVL(COUNT(*), SRC.ID)"), [(None, "SRC", "ID")])
        self.assertIsNone(_columns("COUNT(SRC.*)"))
        self.assertIsNone(_columns("(SELECT COUNT(*) FROM SRC)"))

    def test_12c_expression_checks_datastore_owner_and_deployment(self):
        rows = ['<Admin RepositoryVersion="05.02.02.09" OdiVersion="12.2.1"/>']
        objects = [
            ("SnpContext", {"IContext": 1}), ("SnpConnect", {"IConnect": 2}),
            ("SnpLschema", {"ILschema": 3, "LschemaName": "LOGICAL"}),
            ("SnpPschema", {"IPschema": 4, "IConnect": 2, "SchemaName": "APP"}),
            ("SnpPschemaCont", {"IContext": 1, "ILschema": 3, "IPschema": 4}),
            ("SnpModel", {"IMod": 5, "LschemaName": "LOGICAL", "TechIntName": "ORACLE"}),
            ("SnpMapping", {"IMapping": 6}), ("SnpMapping", {"IMapping": 99}),
            ("SnpDeploySpec", {"IDeploySpec": 7, "IOwnerMapping": 6, "IMapRef": 8}),
            ("SnpExecUnit", {"IExecUnit": 9, "IOwnerDs": 7, "ILschemaRef": 10}),
        ]
        for key, target, kind in [(8, 1, "IContext"), (10, 3, "ILogicalSchema"),
                                  (11, 21, "IDataStore"), (12, 22, "IDataStore"),
                                  (13, 23, "IColumn"), (14, 24, "IColumn")]:
            objects.append(("SnpMapRef", {"IMapRef": key, "IRefId": target, "IOwnerMapping": 6,
                                          "AdapterName": "ODI", "AdapterIntfType": kind}))
        for table, column, reference, attr_ref, component, port, attribute in ((21, 23, 11, 13, 31, 41, 51), (22, 24, 12, 14, 32, 42, 52)):
            objects.extend([("SnpTable", {"ITable": table, "IMod": 5, "ResName": f"T{table}"}),
                            ("SnpCol", {"ICol": column, "ITable": table, "ColName": "ID"}),
                            ("SnpMapComp", {"IMapComp": component, "IOwnerMapping": 6, "IMapRef": reference, "TypeName": "DATASTORE"}),
                            ("SnpMapCp", {"IMapCp": port, "IOwnerMapComp": component}),
                            ("SnpMapAttr", {"IMapAttr": attribute, "IOwnerMapCp": port, "IMapRef": attr_ref}),
                            ("SnpPhyNode", {"IPhyNode": component, "IMapCp": port, "IMapComp": component, "IExecUnit": 9, "IOwnerDs": 7})])
        objects.extend([("SnpMapConn", {"IMapConn": 61, "IStartMapCp": 41, "IEndMapCp": 42, "IOwnerMapping": 6}),
                        ("SnpMapExpr", {"IMapExpr": 62, "IOwnerMapAttr": 52, "Txt": "SOURCE.ID"}),
                        ("SnpMapExprRef", {"IMapExprRef": 63, "IOwnerMapExpr": 62, "IRefMapAttr": 51})])
        rows.extend(object_xml(kind, **fields) for kind, fields in objects)
        well_formed = "<Root>" + "".join(rows) + "</Root>"
        wrong = well_formed.replace('name="IRefId">24', 'name="IRefId">23')
        for xml, expected in ((well_formed, 1), (wrong, 0)):
            result = analyze_odi(sanitize_odi(xml.encode()))
            physical = [edge for edge in result.relations if edge.kind == "transforms_to" and edge.origin[0] == "odi_physical_column"]
            self.assertEqual(len(physical), expected)
        conflicting = well_formed.replace('<Field name="IRefId">24</Field>',
                                          '<Field name="IRefId">23</Field><Field name="IRefId">24</Field>')
        with self.assertRaisesRegex(ValueError, "ODI_PARSE_REJECTED"):
            sanitize_odi(conflicting.encode())
