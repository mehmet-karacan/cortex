import json
import unittest
from contextlib import closing
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

from packages.compiler.build import Source, build_package
from packages.compiler.ingest import import_file
from packages.compiler.model import identity
from packages.compiler.oracle import analyze_ddl, analyze_dependencies, export_inventory
from packages.knowledge import open_package


class OracleTests(unittest.TestCase):
    def test_count_star_and_rownum_do_not_require_physical_column_bindings(self):
        result = analyze_ddl(
            'CREATE VIEW APP.V (TOTAL) AS SELECT COUNT(*) FROM APP.T WHERE ROWNUM <= 20;',
            exported_ddl=True,
        )
        self.assertEqual(result.gaps, [])
        self.assertEqual([(edge.kind, edge.target) for edge in result.relations if edge.kind == "reads"],
                         [("reads", ("oracle_object", "APP.T"))])
        self.assertFalse(any(edge.target[0] == "oracle_column" for edge in result.relations))
        self.assertIn("SQL izdüşümü: COUNT(*)", [proof.excerpt for entity in result.entities
                                               for proof in entity.context_proofs])
        stored = analyze_ddl(
            'CREATE VIEW APP.V (TOTAL) AS SELECT COUNT(t."ROWNUM") FROM APP.T t;', exported_ddl=True,
        )
        self.assertTrue(any(edge.origin == ("oracle_column", "APP.T.ROWNUM")
                            and edge.kind == "transforms_to" for edge in stored.relations))
        wildcard = analyze_ddl("CREATE VIEW APP.V AS SELECT t.* FROM APP.T t;", exported_ddl=True)
        self.assertIn("ORACLE_COLUMN_SCOPE_UNRESOLVED", wildcard.gaps)

    def test_exported_force_view_preserves_source_offsets_and_lineage_direction(self):
        ddl = (
            'CREATE OR REPLACE FORCE EDITIONABLE VIEW APP.V (TOTAL) AS\n'
            'SELECT SUM(s.AMOUNT) FROM APP.SALES s WHERE s.AMOUNT > 1;'
        )
        result = analyze_ddl(ddl, exported_ddl=True)
        self.assertEqual(result.gaps, [])
        self.assertEqual([item.name for item in result.entities], ["APP.V", "APP.V.TOTAL"])
        lineage = next(link for link in result.relations if link.kind == "transforms_to")
        self.assertEqual(lineage.origin, ("oracle_column", "APP.SALES.AMOUNT"))
        self.assertEqual(lineage.target, ("oracle_column", "APP.V.TOTAL"))
        self.assertTrue(ddl[lineage.proof.locator["source_column"]:].startswith("AMOUNT"))
        self.assertTrue(ddl[lineage.proof.locator["target_column"]:].startswith("TOTAL"))
        ambiguous = analyze_ddl(
            "CREATE VIEW APP.V AS SELECT ID FROM APP.A JOIN APP.B ON A.ID=B.ID", exported_ddl=True
        )
        self.assertIn("ORACLE_COLUMN_SCOPE_UNRESOLVED", ambiguous.gaps)
        self.assertFalse(any(link.kind == "transforms_to" for link in ambiguous.relations))

    def test_exported_table_preserves_constraint_state_and_supplemental_membership(self):
        ddl = (
            'CREATE TABLE APP.T (\n'
            '  ID NUMBER NOT NULL ENABLE,\n'
            '  CONSTRAINT T_PK PRIMARY KEY (ID) DISABLE NOVALIDATE,\n'
            '  SUPPLEMENTAL LOG GROUP T_LOG (ID) ALWAYS\n'
            ');'
        )
        result = analyze_ddl(ddl, exported_ddl=True)
        self.assertEqual(result.gaps, [])
        table = next(item for item in result.entities if item.kind == "table")
        group = next(item for item in result.entities if item.kind == "oracle_supplemental_log_group")
        self.assertTrue(group.properties["always"])
        self.assertEqual([proof.excerpt for proof in table.context_proofs],
                         ["CONSTRAINT APP.T ID NOT NULL ENABLE", "CONSTRAINT APP.T T_PK DISABLE NOVALIDATE"])
        self.assertEqual([proof.locator["line_start"] for proof in table.context_proofs], [2, 3])
        member, = [link for link in result.relations if link.kind == "logs_column"]
        self.assertEqual((member.origin, member.target), (group.key, ("column", "APP.T.ID")))
        bad = analyze_ddl(ddl.replace("T_LOG (ID)", "T_LOG (MISSING)"), exported_ddl=True)
        self.assertIn("ORACLE_SUPPLEMENTAL_LOG_UNSUPPORTED", bad.gaps)
        self.assertFalse(any(link.kind == "logs_column" for link in bad.relations))

    def test_exported_index_and_export_administration_records(self):
        index = analyze_ddl(
            "CREATE UNIQUE INDEX APP.I ON APP.T(ID) TABLESPACE TS STORAGE (INITIAL 64K);",
            exported_ddl=True,
        )
        self.assertEqual([item.key for item in index.entities], [("index", "APP.I")])
        self.assertEqual(index.relations[0].target, ("table", "APP.T"))
        self.assertEqual(index.relations[1].target, ("oracle_column", "APP.T.ID"))
        expression = analyze_ddl("CREATE INDEX APP.F ON APP.T(UPPER(ID)) TABLESPACE TS;", exported_ddl=True)
        self.assertEqual(expression.gaps, [])
        self.assertEqual([link.target for link in expression.relations if link.kind == "indexes_column"],
                         [("oracle_column", "APP.T.ID")])
        for statement in ("COMMENT ON COLUMN APP.T.ID IS 'A note';", "GRANT SELECT ON APP.T TO READER;"):
            result = analyze_ddl(statement, exported_ddl=True)
            self.assertTrue(result.technical_metadata)
            self.assertEqual((result.entities, result.relations, result.gaps), ([], [], []))
        mixed = analyze_ddl("COMMENT ON TABLE APP.T IS 'A note'; DROP TABLE APP.T;", exported_ddl=True)
        self.assertIn("ORACLE_STATEMENT_UNSUPPORTED", mixed.gaps)
        data = {"schema": "APP", "layout": "test", "layout_version": 1, "object_count": 2, "counts": {"TABLE": 2}}
        self.assertTrue(export_inventory(json.dumps(data)).technical_metadata)
        self.assertIsNone(export_inventory(json.dumps(data | {"object_count": 3})))
        state = {"version": 1, "full_refresh_at": "2026-12-01T00:00:00", "objects": {"T": "2026-12-01T00:00:00"}}
        self.assertTrue(export_inventory(json.dumps(state)).technical_metadata)
        self.assertIsNone(export_inventory(json.dumps(state | {"objects": {"T": "2026-10-99T12:00:00"}})))

    def test_plsql_numeric_filter_and_aggregate_have_bounded_static_evidence(self):
        ddl = """CREATE OR REPLACE FUNCTION APP.MEASURED RETURN NUMBER AS
  total NUMBER;
BEGIN
  SELECT SUM(d.amount) INTO total
    FROM APP.DATA_TAB d
    WHERE ROWNUM < 100 AND d.token = 7 AND (d.amount = 12 OR d.amount = 34);
  RETURN total;
END;
"""
        routine, = analyze_ddl(ddl).entities
        self.assertEqual(routine.state, "VERIFIED")
        self.assertEqual({proof.locator["context_kind"]: proof.excerpt for proof in routine.context_proofs}, {
            "oracle_sql_aggregate": "SQL izdüşümü: SUM(amount)",
            "oracle_sql_comparison": "SQL karşılaştırması: ROWNUM < 100",
        })
        self.assertTrue(all(0 < p.locator["term_start"] < p.locator["term_end"] <= len(ddl)
                            for p in routine.context_proofs))

    def test_oracle_enable_preserves_table_column_and_source_location(self):
        output = analyze_ddl(
            'CREATE TABLE "APP"."T" (\n'
            '  ID NUMBER NOT NULL ENABLE,\n'
            '  "ENABLE" VARCHAR2(30) DEFAULT \'ENABLE\',\n'
            '  CONSTRAINT PK_T PRIMARY KEY (ID) USING INDEX ENABLE\n'
            ');'
        )
        self.assertEqual([entity.name for entity in output.entities], ["APP.T", "APP.T.ID", "APP.T.ENABLE"])
        self.assertEqual([entity.proof.locator["line_start"] for entity in output.entities], [1, 2, 3])
        self.assertEqual(len(output.relations), 2)
        self.assertEqual(output.gaps, ["ORACLE_CONSTRAINT_STATE_UNSUPPORTED"])

    def test_oracle_temporary_table_retains_columns_with_enable(self):
        output = analyze_ddl(
            "CREATE GLOBAL TEMPORARY TABLE APP.T (ID NUMBER NOT NULL ENABLE) ON COMMIT PRESERVE ROWS;"
        )
        self.assertEqual([entity.name for entity in output.entities], ["APP.T", "APP.T.ID"])
        self.assertIn("ORACLE_CONSTRAINT_STATE_UNSUPPORTED", output.gaps)

    def test_oracle_supplemental_logging_groups_do_not_hide_columns(self):
        output = analyze_ddl(
            "CREATE TABLE APP.T (\n"
            "  ID NUMBER NOT NULL ENABLE,\n"
            '  "SUPPLEMENTAL" VARCHAR2(30),\n'
            '  SUPPLEMENTAL LOG GROUP T_LOG1 (ID) ALWAYS,\n'
            '  SUPPLEMENTAL LOG GROUP T_LOG2 (ID, "SUPPLEMENTAL") ALWAYS\n'
            ");"
        )
        self.assertEqual([entity.name for entity in output.entities], ["APP.T", "APP.T.ID", "APP.T.SUPPLEMENTAL"])
        self.assertEqual([entity.proof.locator["line_start"] for entity in output.entities], [1, 2, 3])
        self.assertEqual(output.gaps, ["ORACLE_CONSTRAINT_STATE_UNSUPPORTED", "ORACLE_SUPPLEMENTAL_LOG_UNSUPPORTED"])

    def test_malformed_oracle_logging_group_is_not_treated_as_metadata(self):
        output = analyze_ddl("CREATE TABLE APP.T (ID NUMBER, SUPPLEMENTAL LOG GROUP T_LOG (ID,,ID) ALWAYS);")
        self.assertFalse(output.entities)
        self.assertEqual(output.gaps, ["ORACLE_SYNTAX_UNSUPPORTED"])

    def test_oracle_check_constraint_with_enable_preserves_column(self):
        output = analyze_ddl("CREATE TABLE APP.T (ID NUMBER CHECK (ID > 0) ENABLE);")
        self.assertEqual([entity.name for entity in output.entities], ["APP.T", "APP.T.ID"])
        self.assertEqual(output.gaps, ["ORACLE_CONSTRAINT_STATE_UNSUPPORTED"])

    def test_oracle_enable_validation_suffix_keeps_structural_foreign_key_table(self):
        for state in ("VALIDATE", "NOVALIDATE"):
            with self.subTest(state=state):
                output = analyze_ddl(
                    'CREATE TABLE "APP"."CHILD" (\n'
                    '  PARENT_ID NUMBER NOT NULL ENABLE,\n'
                    '  "NOVALIDATE" VARCHAR2(30) DEFAULT \'ENABLE NOVALIDATE\',\n'
                    '  CONSTRAINT FK_CHILD FOREIGN KEY (PARENT_ID) REFERENCES APP.PARENT (ID)\n'
                    f'    ENABLE {state}\n'
                    ');'
                )
                self.assertEqual([entity.name for entity in output.entities],
                                 ["APP.CHILD", "APP.CHILD.PARENT_ID", "APP.CHILD.NOVALIDATE"])
                self.assertEqual([entity.proof.locator["line_start"] for entity in output.entities], [1, 2, 3])
                self.assertEqual({link.kind for link in output.relations}, {"contains"})
                self.assertEqual(output.gaps, ["ORACLE_CONSTRAINT_STATE_UNSUPPORTED"])

    def test_oracle_enable_validation_without_constraint_is_not_masked(self):
        output = analyze_ddl("CREATE TABLE APP.T (ID NUMBER ENABLE NOVALIDATE);")
        self.assertFalse(output.entities)
        self.assertEqual(output.gaps, ["ORACLE_SYNTAX_UNSUPPORTED"])

    def test_oracle_mixed_constraint_states_keep_declared_table_and_offsets(self):
        output = analyze_ddl(
            'CREATE TABLE APP.T (\n'
            '  ID NUMBER NOT NULL ENABLE,\n'
            '  "DISABLE" VARCHAR2(20) DEFAULT \'DISABLE\',\n'
            '  CONSTRAINT T_PK PRIMARY KEY (ID) DISABLE\n'
            ');'
        )
        self.assertEqual([entity.name for entity in output.entities], ["APP.T", "APP.T.ID", "APP.T.DISABLE"])
        self.assertEqual([entity.proof.locator["line_start"] for entity in output.entities], [1, 2, 3])
        self.assertEqual({link.kind for link in output.relations}, {"contains"})
        self.assertEqual(output.gaps, ["ORACLE_CONSTRAINT_STATE_UNSUPPORTED"])
        invalid = analyze_ddl("CREATE TABLE APP.T (ID NUMBER DISABLE NOVALIDATE);")
        self.assertFalse(invalid.entities)
        self.assertEqual(invalid.gaps, ["ORACLE_SYNTAX_UNSUPPORTED"])

    def test_distinct_schema_and_quoted_identifiers(self):
        output = analyze_ddl('CREATE TABLE "MiX".t ("a" NUMBER,a NUMBER); CREATE TABLE B.t (a NUMBER);')
        self.assertFalse(output.gaps)
        self.assertEqual([entity.name for entity in output.entities],
                         ['"MiX".T', '"MiX".T."a"', '"MiX".T.A', 'B.T', 'B.T.A'])
        self.assertEqual(len(output.relations), 3)
        self.assertNotEqual(identity("gpu", *output.entities[0].key), identity("sky", *output.entities[0].key))

    def test_oracle_live_table_preserves_ddl_locations_with_generated_storage_attributes(self):
        ddl = (
            '\nCREATE TABLE "APP"."T" (\n  ID NUMBER,\n  "VALUE" VARCHAR2(30)\n)'
            '\nSEGMENT CREATION DEFERRED\nPCTFREE 10 PCTUSED 40 INITRANS 1 MAXTRANS 255'
            '\nNOCOMPRESS LOGGING\nTABLESPACE "DATA"'
        )
        output = analyze_ddl(ddl, structural_metadata=True)
        self.assertEqual([(item.name, item.proof.locator["line_start"]) for item in output.entities],
                         [("APP.T", 2), ("APP.T.ID", 3), ("APP.T.VALUE", 4)])
        self.assertEqual(output.gaps, [])
        mixed = analyze_ddl(ddl + "; CREATE TABLE APP.OTHER (ID NUMBER);", structural_metadata=True)
        self.assertIn("ORACLE_STATEMENT_UNSUPPORTED", mixed.gaps)
        self.assertNotIn("APP.T", {item.name for item in mixed.entities})

    def test_oracle_live_view_preserves_force_declaration_and_lineage_gap(self):
        ddl = '\nCREATE OR REPLACE FORCE EDITIONABLE VIEW "APP"."V" (ID) AS SELECT ID FROM APP.T'
        result = analyze_ddl(ddl, structural_metadata=True)
        self.assertEqual([(e.kind, e.name, e.proof.locator["line_start"]) for e in result.entities], [("view", "APP.V", 2)])
        self.assertEqual(result.gaps, ["ORACLE_BODY_LINEAGE_UNRESOLVED"])
        self.assertFalse(result.relations)

    def test_oracle_live_storage_group_preserves_core_table(self):
        ddl = ('CREATE TABLE APP.T (ID NUMBER NOT NULL ENABLE) SEGMENT CREATION IMMEDIATE PCTFREE 10 '
               'STORAGE (INITIAL 65536 NEXT 1M MAXEXTENTS UNLIMITED FREELIST GROUPS 1 BUFFER_POOL DEFAULT) '
               'TABLESPACE "DATA"')
        result = analyze_ddl(ddl, structural_metadata=True)
        self.assertEqual([e.name for e in result.entities], ["APP.T", "APP.T.ID"])
        self.assertIn("ORACLE_CONSTRAINT_STATE_UNSUPPORTED", result.gaps)
        mixed = analyze_ddl(ddl + "; CREATE TABLE APP.EXTRA (X NUMBER)", structural_metadata=True)
        self.assertEqual([e.name for e in mixed.entities], ["APP.EXTRA", "APP.EXTRA.X"])
        self.assertIn("ORACLE_STATEMENT_UNSUPPORTED", mixed.gaps)

    def test_oracle_live_primary_key_keeps_columns_with_inline_index_storage(self):
        ddl = ('CREATE TABLE APP.T (ID NUMBER, CONSTRAINT T_PK PRIMARY KEY (ID) '
               'USING INDEX PCTFREE 10 INITRANS 2 COMPUTE STATISTICS STORAGE (INITIAL 65536) TABLESPACE "DATA" ENABLE)')
        result = analyze_ddl(ddl, structural_metadata=True)
        self.assertEqual({e.kind for e in result.entities}, {"table", "column", "constraint"})
        self.assertEqual(next(e.properties["columns"] for e in result.entities if e.kind == "constraint"), ["ID"])
        rejected = ddl.replace("PCTFREE 10", "UNRECOGNIZED_OPTION 10")
        self.assertFalse(analyze_ddl(rejected, structural_metadata=True).entities)

    def test_oracle_live_lob_storage_preserves_columns_and_evidence(self):
        ddl = ("CREATE TABLE APP.T (\n  ID NUMBER NOT NULL ENABLE,\n  PAYLOAD CLOB\n) "
               'SEGMENT CREATION IMMEDIATE TABLESPACE "DATA" '
               'LOB (PAYLOAD) STORE AS SECUREFILE (TABLESPACE "LOB_DATA" ENABLE STORAGE IN ROW '
               "CHUNK 8192 NOCACHE LOGGING NOCOMPRESS KEEP_DUPLICATES STORAGE (BUFFER_POOL DEFAULT))")
        result = analyze_ddl(ddl, structural_metadata=True)
        self.assertEqual([(e.name, e.proof.locator["line_start"]) for e in result.entities],
                         [("APP.T", 1), ("APP.T.ID", 2), ("APP.T.PAYLOAD", 3)])
        self.assertIn("ORACLE_PHYSICAL_LAYOUT_UNRESOLVED", result.gaps)
        unknown = ddl.replace("CHUNK 8192", "UNKNOWN_ATTRIBUTE 8192")
        self.assertNotIn("ORACLE_PHYSICAL_LAYOUT_UNRESOLVED", analyze_ddl(unknown, structural_metadata=True).gaps)

    def test_oracle_live_range_interval_preserves_logical_table(self):
        ddl = ("CREATE TABLE APP.T (ID NUMBER, TS TIMESTAMP) PCTFREE 10 "
               "PARTITION BY RANGE (TS) INTERVAL (NUMTOYMINTERVAL(1, 'MONTH')) "
               " (PARTITION P1 VALUES LESS THAN (TIMESTAMP '2020-01-01 00:00:00') "
               "SEGMENT CREATION DEFERRED TABLESPACE DATA, PARTITION P2 VALUES LESS THAN (MAXVALUE)) "
               "ENABLE ROW MOVEMENT")
        result = analyze_ddl(ddl, structural_metadata=True)
        self.assertEqual([e.name for e in result.entities], ["APP.T", "APP.T.ID", "APP.T.TS"])
        self.assertIn("ORACLE_PHYSICAL_LAYOUT_UNRESOLVED", result.gaps)

    def test_oracle_live_foreign_key_keeps_delete_rule_and_explicit_state_gap(self):
        ddl = ("CREATE TABLE APP.T (ID NUMBER, CONSTRAINT T_FK FOREIGN KEY (ID) "
               "REFERENCES APP.P (ID) ON DELETE CASCADE DISABLE)")
        result = analyze_ddl(ddl, structural_metadata=True)
        self.assertEqual([link.target for link in result.relations if link.kind == "depends_on"], [("table", "APP.P")])
        self.assertIn("ORACLE_CONSTRAINT_STATE_UNSUPPORTED", result.gaps)

    def test_oracle_live_column_generation_preserves_names_and_unknown_options(self):
        ddl = ("CREATE TABLE APP.T (ID NUMBER GENERATED BY DEFAULT AS IDENTITY MINVALUE 1 MAXVALUE 100 "
               "INCREMENT BY 1 START WITH 1 CACHE 20 NOORDER NOCYCLE NOKEEP NOSCALE NOT NULL ENABLE, "
               "DERIVED NUMBER GENERATED ALWAYS AS (ID + 1) VIRTUAL)")
        result = analyze_ddl(ddl, structural_metadata=True)
        self.assertEqual([e.name for e in result.entities], ["APP.T", "APP.T.ID", "APP.T.DERIVED"])
        self.assertIn("ORACLE_IDENTITY_OPTIONS_UNRESOLVED", result.gaps)
        unknown = ddl.replace("NOSCALE", "REFUSE_UNKNOWN_OPTION")
        self.assertFalse(analyze_ddl(unknown, structural_metadata=True).entities)

    def test_oracle_live_same_table_auxiliary_ddl_keeps_canonical_columns(self):
        ddl = ("CREATE TABLE APP.T (ID NUMBER NOT NULL ENABLE) SEGMENT CREATION IMMEDIATE "
               "CREATE INDEX APP.I ON APP.T (ID) PCTFREE 10 "
               "ALTER TABLE APP.T ADD CONSTRAINT T_PK PRIMARY KEY (ID) USING INDEX APP.I ENABLE")
        result = analyze_ddl(ddl, structural_metadata=True)
        self.assertEqual([e.name for e in result.entities], ["APP.T", "APP.T.ID"])
        self.assertIn("ORACLE_AUXILIARY_DDL_UNRESOLVED", result.gaps)
        other = ddl.replace("ALTER TABLE APP.T", "ALTER TABLE APP.OTHER_T")
        self.assertNotIn("ORACLE_AUXILIARY_DDL_UNRESOLVED", analyze_ddl(other, structural_metadata=True).gaps)

    def test_oracle_trigger_declare_block_retains_root(self):
        result = analyze_ddl("CREATE OR REPLACE EDITIONABLE TRIGGER APP.TRG AFTER UPDATE ON APP.T FOR EACH ROW "
                             "DECLARE X NUMBER; BEGIN NULL; END;")
        self.assertEqual([e.kind for e in result.entities], ["trigger"])
        self.assertNotIn("ORACLE_ROUTINE_BODY_UNRESOLVED", result.gaps)

    def test_body_is_not_inferred(self):
        output = analyze_ddl("CREATE VIEW STAGING.V_REPORT AS SELECT * FROM HIDDEN.SECRET;")
        self.assertEqual(output.entities[0].name, "STAGING.V_REPORT")
        self.assertIn("ORACLE_BODY_LINEAGE_UNRESOLVED", output.gaps)
        self.assertFalse(output.relations)

    def test_exported_type_dependencies_resolve_to_declared_type(self):
        sources = {
            "item.sql": 'CREATE OR REPLACE EDITIONABLE TYPE "APP"."ITEM" AS OBJECT (ID NUMBER(9));\n/',
            "items.sql": "CREATE TYPE APP.ITEMS AS TABLE OF APP.ITEM;\n/",
            "labels.sql": "CREATE TYPE APP.LABELS AS VARRAY(10) OF VARCHAR2(32);\n/",
            "dependencies.json": json.dumps({"schema": "APP", "object": {"name": "ITEMS", "type": "TYPE"},
                                              "depends_on": [{"owner": "APP", "name": "ITEM", "type": "TYPE"}]}),
        }
        files = tuple(import_file(BytesIO(value.encode()), name, kind="ddl_export")
                      for name, value in sources.items())
        with TemporaryDirectory() as temporary:
            package = Path(temporary) / "package"
            manifest = build_package(package, "gpu", "type-specs", [
                Source("db", "ddl_export", "db", "rev", files, ("catalog:read",)),
            ])
            self.assertEqual(manifest["coverage"]["blocking_issue_count"], 0)
            _, database = open_package(package, "gpu")
            with closing(database):
                self.assertEqual(database.execute(
                    "SELECT qualified_name FROM entity WHERE kind='oracle_type' ORDER BY qualified_name"
                ).fetchall(), [("APP.ITEM",), ("APP.ITEMS",), ("APP.LABELS",)])
                self.assertEqual(database.execute(
                    "SELECT a.qualified_name,b.qualified_name FROM relation r "
                    "JOIN entity a ON a.id=r.from_entity_id JOIN entity b ON b.id=r.to_entity_id "
                    "WHERE r.kind='depends_on' AND r.verification_status='VERIFIED'"
                ).fetchall(), [("APP.ITEMS", "APP.ITEM")])

    def test_type_body_and_malformed_type_are_not_type_specs(self):
        for ddl in ("CREATE TYPE BODY APP.ITEM AS END;",
                    "CREATE TYPE APP.ITEM AS OBJECT (ID NUMBER",
                    "CREATE TYPE APP.ITEM AS VARRAY(10) OF ;",
                    "CREATE TYPE APP.ITEM AS OBJECT (ID NUMBER); DROP TABLE APP.T;"):
            with self.subTest(ddl=ddl):
                result = analyze_ddl(ddl, exported_ddl=True)
                self.assertTrue(result.gaps)
                self.assertFalse(any(e.kind == "oracle_type" for e in result.entities))

    def test_exported_type_accepts_only_its_declared_attribute_amendment(self):
        ddl = ("CREATE TYPE APP.ITEM AS OBJECT (LABEL VARCHAR2(10), ID NUMBER)\n"
               "ALTER TYPE APP.ITEM MODIFY ATTRIBUTE (LABEL VARCHAR2(64)) CASCADE\n/")
        result = analyze_ddl(ddl, exported_ddl=True)
        self.assertFalse(result.gaps)
        self.assertEqual(result.entities[0].properties["attribute_amendment"], "modify_cascade")
        for invalid in (ddl.replace("ALTER TYPE APP.ITEM", "ALTER TYPE APP.OTHER"),
                        ddl.replace("MODIFY ATTRIBUTE (LABEL", "MODIFY ATTRIBUTE (UNKNOWN"),
                        ddl.replace("MODIFY ATTRIBUTE", "DROP ATTRIBUTE")):
            with self.subTest(invalid=invalid):
                self.assertIn("ORACLE_TYPE_DEFINITION_UNRESOLVED", analyze_ddl(invalid, exported_ddl=True).gaps)

    def test_function_index_binds_only_proven_columns(self):
        result = analyze_ddl(
            "CREATE INDEX APP.I ON APP.T (SUBSTR(CODE,1,8), UPPER(\"Title\") DESC, ID);",
            exported_ddl=True,
        )
        self.assertEqual(result.gaps, [])
        self.assertEqual({link.target for link in result.relations if link.kind == "indexes_column"},
                         {("oracle_column", "APP.T.CODE"), ("oracle_column", 'APP.T."Title"'),
                          ("oracle_column", "APP.T.ID")})
        mixed = analyze_ddl(
            "CREATE INDEX APP.I ON APP.T (CUSTOM_SCHEMA.CUSTOM_FN(ID), UPPER(NAME));",
            exported_ddl=True,
        )
        self.assertIn("ORACLE_INDEX_EXPRESSION_UNRESOLVED", mixed.gaps)
        self.assertEqual([e.target for e in mixed.relations if e.kind == "indexes_column"],
                         [("oracle_column", "APP.T.NAME")])

    def test_index_numeric_offsets_and_fallbacks_use_declared_column_inputs(self):
        result = analyze_ddl(
            "CREATE INDEX APP.I ON APP.T (SUBSTR(TRIM(CODE), -2), NVL(TITLE, 'x'), "
            "COALESCE(STATUS, BACKUP_STATUS), 1);", exported_ddl=True,
        )
        self.assertEqual(result.gaps, [])
        links = [link for link in result.relations if link.kind == "indexes_column"]
        self.assertEqual([link.target[1] for link in links],
                         ["APP.T.CODE", "APP.T.TITLE", "APP.T.STATUS", "APP.T.BACKUP_STATUS"])
        self.assertTrue(all("'x'" not in link.proof.excerpt for link in links))
        unclear = analyze_ddl("CREATE INDEX APP.I ON APP.T (NVL(CODE, OTHER.PAYLOAD(ID)), 1);", exported_ddl=True)
        self.assertIn("ORACLE_INDEX_EXPRESSION_UNRESOLVED", unclear.gaps)
        self.assertFalse(any(link.kind == "indexes_column" for link in unclear.relations))

    def test_exported_partitioned_table_retains_same_namespace_index_target_and_position(self):
        table = (
            'CREATE TABLE "APP"."EVENTS" (\n'
            '  "CODE" VARCHAR2(20) NOT NULL ENABLE,\n'
            '  "TS" TIMESTAMP(6)\n'
            ')\n'
            "PARTITION BY RANGE (TS) INTERVAL (NUMTOYMINTERVAL(1, 'MONTH')) "
            "(PARTITION P1 VALUES LESS THAN (TIMESTAMP '2020-01-01 00:00:00') "
            'SEGMENT CREATION DEFERRED TABLESPACE DATA) ENABLE ROW MOVEMENT;'
        )
        index = 'CREATE INDEX "APP"."I" ON "APP"."EVENTS" (SUBSTR("CODE", -8));'
        result = analyze_ddl(table, exported_ddl=True)
        self.assertEqual(result.gaps, ["ORACLE_PHYSICAL_LAYOUT_UNRESOLVED"])
        column = next(entity for entity in result.entities if entity.name == "APP.EVENTS.CODE")
        self.assertEqual(column.proof.locator["line_start"], 2)
        with TemporaryDirectory() as temporary:
            p = Path(temporary) / "package"
            files = tuple(import_file(BytesIO(text.encode()), name, kind="git")
                          for name, text in (("table.sql", table), ("index.sql", index)))
            build_package(p, "gpu", "partition-ddl", (Source("db", "git", "db", "master", files, ("catalog:read",)),))
            _, db = open_package(p, "gpu")
            with closing(db):
                self.assertEqual(db.execute("""SELECT e.qualified_name, r.verification_status FROM relation r
                    JOIN entity e ON e.id=r.to_entity_id WHERE r.kind='indexes_column'""").fetchall(),
                                 [("APP.EVENTS.CODE", "CANDIDATE")])

    def test_exported_table_fallback_rejects_unrecognized_tail(self):
        result = analyze_ddl(
            "CREATE TABLE APP.EVENTS (CODE VARCHAR2(20) NOT NULL ENABLE, TS DATE) "
            "PARTITION BY RANGE (TS) (PARTITION P1 VALUES LESS THAN (MAXVALUE)) "
            "UNKNOWN_CLAUSE CUSTOM_SYNTAX;", exported_ddl=True,
        )
        self.assertTrue(result.gaps)
        self.assertNotIn("ORACLE_PHYSICAL_LAYOUT_UNRESOLVED", result.gaps)
        self.assertFalse(result.entities)

    def test_exported_unnamed_key_state_matches_its_declared_members(self):
        result = analyze_ddl(
            "CREATE TABLE APP.T (ID NUMBER, ALT NUMBER,\n"
            " PRIMARY KEY (ID) USING INDEX ENABLE NOVALIDATE,\n"
            " UNIQUE (ALT) USING INDEX DISABLE);", exported_ddl=True,
        )
        self.assertFalse(result.gaps)
        table = next(entity for entity in result.entities if entity.kind == "table")
        self.assertEqual([p.excerpt for p in table.context_proofs], [
            "CONSTRAINT APP.T PRIMARY KEY (ID) ENABLE NOVALIDATE",
            "CONSTRAINT APP.T UNIQUE (ALT) DISABLE",
        ])
        for ddl in ("CREATE TABLE APP.T (ID NUMBER, PRIMARY KEY (OTHER) USING INDEX ENABLE);",
                    "CREATE TABLE APP.T (ID NUMBER, UNIQUE (ID) USING INDEX ENABLE, UNIQUE (ID) USING INDEX DISABLE);"):
            with self.subTest(ddl=ddl):
                self.assertIn("ORACLE_CONSTRAINT_STATE_UNSUPPORTED", analyze_ddl(ddl, exported_ddl=True).gaps)

    def test_explicit_export_dependency_direction(self):
        payload = {"schema": "APP", "object": "T", "depends_on": [],
                   "used_by": [{"owner": "OTHER", "name": "V", "type": "VIEW"}]}
        output = analyze_dependencies(json.dumps(payload))
        link = output.relations[0]
        self.assertEqual((link.origin, link.target), (("view", "OTHER.V"), ("*", "APP.T")))
        self.assertEqual(link.kind, "depends_on")
        self.assertEqual(link.proof.locator, {"json_pointer": "/used_by/0"})

    def test_plsql_separates_overloads_and_masks_static_lineage_shape(self):
        spec = analyze_ddl('CREATE OR REPLACE PACKAGE APP.P AS '
                           'PROCEDURE LOAD(P_ID NUMBER); PROCEDURE LOAD(P_ID VARCHAR2); END P;')
        self.assertEqual([row.kind for row in spec.entities], ["package", "routine", "routine"])
        self.assertEqual([row.properties["parameters"][0]["type"] for row in spec.entities[1:]], ["NUMBER", "VARCHAR2"])
        self.assertIn("#spec", spec.entities[0].name)
        body = analyze_ddl("CREATE OR REPLACE PACKAGE BODY APP.P AS PROCEDURE LOAD(P_ID NUMBER) IS BEGIN "
                           "INSERT INTO APP.T (ID) SELECT ID FROM APP.S; EXECUTE IMMEDIATE 'DELETE FROM APP.Y'; END; END P;\n/\n"
                           "CREATE TABLE OTHER.Z (ID NUMBER);")
        self.assertEqual(body.entities[1].state, "VERIFIED")
        relations = {(row.kind, row.target[1]): row.proof.excerpt for row in body.relations}
        self.assertIn("ID", relations["writes", "APP.T"])
        self.assertIn(("reads", "APP.S"), relations)
        self.assertNotIn(("writes", "APP.Y"), relations)
        self.assertIn("ORACLE_DYNAMIC_SQL_UNRESOLVED", body.gaps)
        self.assertNotIn("ORACLE_MULTIPLE_UNITS_PARTIAL", body.gaps)
        self.assertEqual(body.entities[-2].name, "OTHER.Z")
        self.assertEqual(body.entities[-2].proof.locator["line_start"], 3)

    def test_dynamic_sql_proof_records_site_without_interpreting_text(self):
        body = analyze_ddl("""CREATE PROCEDURE APP.RUN_TASK IS
BEGIN
    EXECUTE IMMEDIATE 'DELETE FROM PRIVATE_TABLE';
    EXECUTE
         IMMEDIATE runtime_target;
END;
""")
        context = body.entities[0].context_proofs
        self.assertEqual([proof.locator for proof in context], [
            {"line_start": 3, "line_end": 3, "context_kind": "oracle_dynamic_sql"},
            {"line_start": 4, "line_end": 5, "context_kind": "oracle_dynamic_sql"},
        ])
        self.assertTrue(all("PRIVATE_TABLE" not in proof.excerpt for proof in context))
        self.assertFalse(body.relations)
        self.assertEqual(body.gaps.count("ORACLE_DYNAMIC_SQL_UNRESOLVED"), 2)

    def test_plsql_keeps_scope_and_target_columns_across_nested_routine(self):
        text = """CREATE OR REPLACE PACKAGE BODY APP.OPS AS
    PROCEDURE outer_proc IS
        PROCEDURE child_proc IS
        BEGIN
            UPDATE APP.CHILD_TAB c SET c.FLAG=1;
        END child_proc;
    BEGIN
        SELECT s.ID INTO local_id FROM APP.SOURCE_TAB s WHERE s.FLAG=2;
        INSERT INTO APP.OUT_TAB(ID) SELECT s.ID FROM APP.SOURCE_TAB s;
        APP.HELPER.DO_WORK(local_id);
        IF local_id = 0 THEN
            EXECUTE IMMEDIATE q'[DELETE FROM APP.HIDDEN_TAB]';
        END IF;
    END outer_proc;
BEGIN
    UPDATE APP.INIT_TAB SET FLAG=1;
END OPS;
/"""
        output = analyze_ddl(text)
        outer = next(row.key for row in output.entities if row.display == "OUTER_PROC")
        inner = next(row.key for row in output.entities if row.display == "CHILD_PROC")
        root = output.entities[0].key
        links = {(ref.origin, ref.kind, ref.target[1]) for ref in output.relations}
        self.assertIn((outer, "declares", inner[1]), links)
        self.assertIn((inner, "writes_column", "APP.CHILD_TAB.FLAG"), links)
        self.assertIn((outer, "reads_column", "APP.SOURCE_TAB.ID"), links)
        self.assertIn((outer, "filters_column", "APP.SOURCE_TAB.FLAG"), links)
        self.assertIn((outer, "writes_column", "APP.OUT_TAB.ID"), links)
        self.assertIn((outer, "calls", "APP.HELPER.DO_WORK"), links)
        self.assertIn((root, "writes", "APP.INIT_TAB"), links)
        self.assertFalse(any("HIDDEN_TAB" in name for _, _, name in links))
        self.assertNotIn("ORACLE_NAMESPACE_UNRESOLVED", output.gaps)

    def test_package_build_binds_exact_overloads_and_preserves_column_candidates(self):
        def source(key, name, sql, namespace):
            file = import_file(BytesIO(sql.encode()), name, kind="ddl_export")
            return Source(key, "ddl_export", "db", "local", (file,), (f"catalog:{key}",), namespace=namespace)

        spec = "CREATE PACKAGE APP.P AS PROCEDURE LOAD(p NUMBER); PROCEDURE LOAD(p VARCHAR2); END P;"
        body = """CREATE PACKAGE BODY APP.P AS
    PROCEDURE LOAD(p VARCHAR2) IS BEGIN NULL; END LOAD;
    PROCEDURE LOAD(p NUMBER) IS BEGIN INSERT INTO APP.OUT_TAB(ID) SELECT s.ID FROM APP.SRC s; END LOAD;
    PROCEDURE LOAD(p DATE) IS BEGIN NULL; END LOAD;
END P;"""
        ddl = "CREATE TABLE APP.SRC(ID NUMBER); CREATE TABLE APP.OUT_TAB(ID NUMBER);"
        exported = json.dumps({"schema": "APP", "object": {"name": "SRC", "type": "TABLE"},
                               "used_by": [{"owner": "APP", "name": "P", "type": "PACKAGE BODY"}]})
        sources = (source("spec", "spec.sql", spec, "db1"), source("body", "body.sql", body, "db1"),
                   source("tables", "tables.sql", ddl, "db1"), source("other", "other.sql", spec, "db2"),
                   source("exports", "dependencies.json", exported, "db1"))
        with TemporaryDirectory() as directory:
            output = Path(directory) / "candidate"
            build_package(output, "gpu", "oracle-test", sources)
            _, database = open_package(output, "gpu")
            with closing(database):
                relations = database.execute("SELECT r.kind, a.qualified_name, b.qualified_name, r.verification_status "
                                             "FROM relation r JOIN entity a ON a.id=r.from_entity_id "
                                             "JOIN entity b ON b.id=r.to_entity_id "
                                             "WHERE r.kind IN ('implements', 'transforms_to', 'depends_on')").fetchall()
        matches = [(a.split("#")[0], b.split("#")[0], state) for kind, a, b, state in relations if kind == "implements"]
        self.assertCountEqual(matches, [("APP.P", "APP.P", "VERIFIED"),
                                       ("APP.P.LOAD(NUMBER)", "APP.P.LOAD(NUMBER)", "VERIFIED"),
                                       ("APP.P.LOAD(VARCHAR2)", "APP.P.LOAD(VARCHAR2)", "VERIFIED")])
        self.assertIn(("transforms_to", "APP.SRC.ID", "APP.OUT_TAB.ID", "CANDIDATE"), list(map(tuple, relations)))
        self.assertIn(("depends_on", "APP.P#body", "APP.SRC", "VERIFIED"), list(map(tuple, relations)))

    def test_unclosed_and_repeated_packages_do_not_expose_bound_members(self):
        body = "CREATE PACKAGE BODY APP.P AS PROCEDURE RUN IS BEGIN NULL; END RUN;"
        incomplete = analyze_ddl(body)
        self.assertIn("ORACLE_ROUTINE_BOUNDARY_UNRESOLVED", incomplete.gaps)
        self.assertTrue(all(row.state == "CANDIDATE" for row in incomplete.entities))
        self.assertFalse(any(link.kind == "implements" for link in incomplete.relations))
        repeated = analyze_ddl(f"{body} END P;\n/\n{body} END P;")
        self.assertIn("ORACLE_MULTIPLE_DECLARATIONS_UNRESOLVED", repeated.gaps)
        self.assertFalse(repeated.entities)
        self.assertFalse(repeated.relations)

    def test_unsupported_multi_table_insert_reports_gap(self):
        output = analyze_ddl("CREATE PROCEDURE APP.P AS BEGIN INSERT ALL INTO APP.T(ID) VALUES (ID) "
                             "INTO APP.U(ID) VALUES (ID) SELECT ID FROM APP.S; END P;")
        self.assertIn("ORACLE_SQL_LINEAGE_UNRESOLVED", output.gaps)
        self.assertFalse(output.relations)

    def test_merge_keeps_join_and_explicit_write_columns(self):
        result = analyze_ddl("CREATE PROCEDURE APP.P AS BEGIN MERGE INTO APP.DST d USING APP.SRC s ON(d.ID=s.ID) "
                             "WHEN MATCHED THEN UPDATE SET d.FLAG=s.FLAG "
                             "WHEN NOT MATCHED THEN INSERT (ID,FLAG) VALUES (s.ID,s.FLAG); END P;")
        columns = {(edge.kind, edge.target[1]) for edge in result.relations if edge.target[0] == "oracle_column"}
        self.assertIn(("joins_column", "APP.SRC.ID"), columns)
        self.assertIn(("joins_column", "APP.DST.ID"), columns)
        self.assertIn(("writes_column", "APP.DST.ID"), columns)
        self.assertIn(("writes_column", "APP.DST.FLAG"), columns)
        self.assertNotIn(("reads_column", "APP.DST.FLAG"), columns)

    def test_merge_resolves_inline_projection_and_both_explicit_write_branches(self):
        sql = """CREATE PROCEDURE APP.P AS BEGIN
    MERGE INTO DST d
    USING (SELECT a.ID AS MATCH_ID, b.FLAG AS NEW_FLAG FROM SRC a JOIN OTHER.B b ON a.LINK=b.ID) s
    ON (d.ID=s.MATCH_ID)
    WHEN MATCHED THEN UPDATE SET d.FLAG=s.NEW_FLAG
    WHEN NOT MATCHED THEN INSERT (ID,FLAG) VALUES (s.MATCH_ID,NVL(s.NEW_FLAG,'fixture-private'));
END P;"""
        output = analyze_ddl(sql)
        links = {(link.kind, link.origin[1], link.target[1]) for link in output.relations}
        self.assertIn(("joins_column", output.entities[0].name, "APP.SRC.ID"), links)
        self.assertIn(("joins_column", output.entities[0].name, "APP.SRC.LINK"), links)
        self.assertIn(("joins_column", output.entities[0].name, "OTHER.B.ID"), links)
        transformations = {(link.origin[1], link.target[1], link.proof.locator["clause"])
                           for link in output.relations if link.kind == "transforms_to"}
        self.assertEqual(transformations, {("APP.SRC.ID", "APP.DST.ID", "merge_insert"),
                                          ("OTHER.B.FLAG", "APP.DST.FLAG", "merge_update"),
                                          ("OTHER.B.FLAG", "APP.DST.FLAG", "merge_insert")})
        self.assertNotIn("fixture-private", repr(output))

    def test_scoped_cte_and_unqualified_multi_source_fail_closed(self):
        sql = """CREATE PROCEDURE APP.P AS BEGIN
    INSERT INTO DST(ID)
    WITH SRC AS (SELECT s.REAL_ID AS KEY_ID FROM APP.REAL s)
    SELECT src.KEY_ID FROM SRC src;
    INSERT INTO DST(ID)
    SELECT ID FROM APP.REAL a JOIN APP.SECOND b ON a.LINK=b.LINK;
    INSERT INTO DST(ID)
    SELECT x.KEY_ID FROM (SELECT a.ID AS KEY_ID, b.ID AS KEY_ID FROM APP.REAL a JOIN APP.SECOND b ON a.LINK=b.LINK) x;
    INSERT INTO DST(ID)
    SELECT r.ID FROM APP.REAL@extern r;
END P;"""
        output = analyze_ddl(sql)
        transformations = [(link.origin[1], link.target[1]) for link in output.relations if link.kind == "transforms_to"]
        self.assertEqual(transformations, [("APP.REAL.REAL_ID", "APP.DST.ID")])
        self.assertIn("ORACLE_COLUMN_SCOPE_UNRESOLVED", output.gaps)
        self.assertIn("ORACLE_DB_LINK_UNRESOLVED", output.gaps)

    def test_update_scalar_projection_and_old_style_equijoin(self):
        sql = """CREATE PROCEDURE APP.P AS BEGIN
    UPDATE DST d SET FLAG = (SELECT a.FLAG FROM APP.SRC a WHERE a.ID=d.ID);
    SELECT a.ID INTO v_id FROM APP.SRC a, APP.DST d WHERE a.ID=d.ID AND a.ACTIVE=1;
END P;"""
        output = analyze_ddl(sql)
        self.assertTrue(any(link.kind == "transforms_to" and link.origin[1] == "APP.SRC.FLAG"
                            and link.target[1] == "APP.DST.FLAG" for link in output.relations))
        joins = [link.target[1] for link in output.relations
                 if link.kind == "joins_column" and link.proof.locator["clause"] == "where_join"]
        self.assertCountEqual(joins, ["APP.SRC.ID", "APP.DST.ID"])

    def test_unmodeled_dml_sources_do_not_bind_to_the_target_or_physical_cte_name(self):
        output = analyze_ddl("""CREATE PROCEDURE APP.P AS BEGIN
    WITH q AS (SELECT a.ID FROM APP.SRC a) UPDATE APP.DST d SET d.ID=(SELECT q.ID FROM q);
    UPDATE APP.DST d SET FLAG=FLAG FROM APP.SRC s WHERE s.ID=d.ID;
END P;""")
        self.assertIn("ORACLE_COLUMN_SCOPE_UNRESOLVED", output.gaps)
        self.assertFalse(output.relations)
