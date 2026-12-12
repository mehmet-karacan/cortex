import json
import unittest

from packages.compiler.model import identity
from packages.compiler.oracle import analyze_ddl, analyze_dependencies


class OracleTests(unittest.TestCase):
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
