import json
import unittest

from packages.compiler.model import identity
from packages.compiler.oracle import analyze_ddl, analyze_dependencies


class OracleTests(unittest.TestCase):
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

    def test_distinct_schema_and_quoted_identifiers(self):
        output = analyze_ddl('CREATE TABLE "MiX".t ("a" NUMBER,a NUMBER); CREATE TABLE B.t (a NUMBER);')
        self.assertFalse(output.gaps)
        self.assertEqual([entity.name for entity in output.entities],
                         ['"MiX".T', '"MiX".T."a"', '"MiX".T.A', 'B.T', 'B.T.A'])
        self.assertEqual(len(output.relations), 3)
        self.assertNotEqual(identity("gpu", *output.entities[0].key), identity("sky", *output.entities[0].key))

    def test_body_is_not_inferred(self):
        output = analyze_ddl("CREATE VIEW STAGING.V_REPORT AS SELECT * FROM HIDDEN.SECRET;")
        self.assertEqual(output.entities[0].name, "STAGING.V_REPORT")
        self.assertIn("ORACLE_BODY_LINEAGE_UNRESOLVED", output.gaps)
        self.assertFalse(output.relations)

    def test_explicit_export_dependency_direction(self):
        payload = {"schema": "APP", "object": "T", "depends_on": [],
                   "used_by": [{"owner": "OTHER", "name": "V", "type": "VIEW"}]}
        output = analyze_dependencies(json.dumps(payload))
        link = output.relations[0]
        self.assertEqual((link.origin, link.target), (("view", "OTHER.V"), ("*", "APP.T")))
        self.assertEqual(link.kind, "depends_on")
        self.assertEqual(link.proof.locator, {"json_pointer": "/used_by/0"})
