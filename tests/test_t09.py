import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from packages.compiler.build import build_package
from packages.knowledge import open_package
from packages.knowledge.catalog import Catalog, lexical_query
from tests.test_t08 import ddl_source


class CatalogTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        path = Path(scratch.name) / "pkg"
        build_package(path, "gpu", "snapshot", (
            ddl_source("CREATE TABLE GPU.TEAM (ID NUMBER);"),
            ddl_source("CREATE TABLE SKY.TEAM (ID NUMBER);", key="secret", scope="catalog:restricted"),
        ))
        self.manifest, self.db = open_package(path, "gpu")
        self.addCleanup(self.db.close)

    def test_scope_before_limit_on_fts_and_exact(self):
        reader = Catalog(self.manifest, self.db, {"catalog:read"})
        items, partial = reader.search("TEAM", kinds=["table"], limit=1)
        self.assertEqual([row["qualified_name"] for row in items], ["GPU.TEAM"])
        self.assertFalse(partial)
        self.assertEqual(reader.search("GPU.TEAM", limit=1)[0][0]["qualified_name"], "GPU.TEAM")
        self.assertFalse(reader.search("SKY.TEAM")[0])

    def test_query_terms_are_literal_and_bounded(self):
        self.assertEqual(lexical_query('TEAM" OR NEAR(*)'), '"TEAM" AND "OR" AND "NEAR"')
        with self.assertRaisesRegex(ValueError, "QUERY_TOO_COMPLEX"):
            lexical_query(" ".join(["t"] * 33))
        reader = Catalog(self.manifest, self.db, {"catalog:read"})
        self.assertFalse(reader.search('TEAM" OR NEAR(*)')[0])

    def test_graph_and_evidence_depend_on_scope(self):
        reader = Catalog(self.manifest, self.db, {"catalog:read", "catalog:restricted"})
        sky = reader.search("SKY.TEAM", limit=1)[0][0]
        hidden_evidence = reader.entity_evidence(sky["id"], 1)[0][0]
        reader = Catalog(self.manifest, self.db, {"catalog:read"})
        self.assertFalse(reader.evidence([hidden_evidence]))
        self.assertIsNone(reader.relations(sky["id"], "both", 1, ["VERIFIED"], None, 1))
        gpu = reader.search("GPU.TEAM", limit=1)[0][0]
        nodes, edges, _, _ = reader.relations(gpu["id"], "outgoing", 1, ["VERIFIED"], None, 1)
        self.assertEqual(len(nodes), 2)
        self.assertEqual(edges[0]["kind"], "contains")
