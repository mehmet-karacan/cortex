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

    def test_plsql_separates_overloads_and_masks_static_lineage_shape(self):
        spec = analyze_ddl('CREATE OR REPLACE PACKAGE APP.P AS '
                           'PROCEDURE LOAD(P_ID NUMBER); PROCEDURE LOAD(P_ID VARCHAR2); END P;')
        self.assertEqual([row.kind for row in spec.entities], ["package", "routine", "routine"])
        self.assertEqual([row.properties["parameters"][0]["type"] for row in spec.entities[1:]], ["NUMBER", "VARCHAR2"])
        self.assertIn("#spec", spec.entities[0].name)
        body = analyze_ddl("CREATE OR REPLACE PACKAGE BODY APP.P AS PROCEDURE LOAD(P_ID NUMBER) IS BEGIN "
                           "INSERT INTO APP.T (ID) SELECT ID FROM APP.S; EXECUTE IMMEDIATE 'DELETE FROM APP.Y'; END; END P;\n/\n"
                           "CREATE TABLE OTHER.Z (ID NUMBER);")
        self.assertEqual(body.entities[1].state, "CANDIDATE")
        relations = {(row.kind, row.target[1]): row.proof.excerpt for row in body.relations}
        self.assertIn("ID", relations["writes", "APP.T"])
        self.assertIn(("reads", "APP.S"), relations)
        self.assertNotIn(("writes", "APP.Y"), relations)
        self.assertIn("ORACLE_DYNAMIC_SQL_UNRESOLVED", body.gaps)
        self.assertIn("ORACLE_MULTIPLE_UNITS_PARTIAL", body.gaps)
