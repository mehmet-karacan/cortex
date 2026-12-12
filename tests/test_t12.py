import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from packages.compiler.build import build_package
from packages.knowledge import open_package
from packages.knowledge.catalog import Catalog
from packages.knowledge.vectors import EmbeddingProfile, hybrid_search, pack_vector, unpack_vector
from tests.test_t08 import ddl_source


class VectorTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "pkg"
        self.profile = EmbeddingProfile("synthetic-deployment-v1", 2, "p1", "synthetic", 1024)

    def test_dense_validates_profile_and_keeps_exact_before_cosine(self):
        def encode(texts):
            return self.profile.fingerprint, [[0.0, 1.0] if "PUBLIC" in text else [1.0, 0.0] for text in texts]

        build_package(self.path, "gpu", "snap", (
            ddl_source("CREATE TABLE APP.PUBLIC (ID NUMBER);"),
            ddl_source("CREATE TABLE APP.RESTRICTED (ID NUMBER);", key="other", scope="catalog:restricted"),
        ), embedding=(self.profile, encode))
        manifest, db = open_package(self.path, "gpu")
        with closing(db):
            access = Catalog(manifest, db, {"catalog:read"})
            lexical, _ = access.search("ödemeler", kinds=["table"])
            self.assertFalse(lexical)
            ranked = hybrid_search(access, self.profile, lambda query: (self.profile.fingerprint, [0, 1]),
                                   "ödemeler", ["table"], None, 10)
            self.assertEqual([row["qualified_name"] for row in ranked[0]], ["APP.PUBLIC"])
            exact = hybrid_search(Catalog(manifest, db, {"catalog:read", "catalog:restricted"}), self.profile,
                                  lambda query: (self.profile.fingerprint, [1, 0]), "APP.PUBLIC", ["table"], None, 10)
            self.assertEqual(exact[0][0]["qualified_name"], "APP.PUBLIC")
            self.assertIsNone(hybrid_search(access, self.profile, lambda query: ("changed", [0, 1]),
                                            "ödemeler", None, None, 10))

    def test_rejects_bad_vector_and_nonmatching_deployment(self):
        for data in ([float("inf"), 0], [0, 0], [1]):
            with self.assertRaises(ValueError):
                pack_vector(data, 2)
        self.assertEqual(unpack_vector(pack_vector([5, 0], 2), 2), (1, 0))
        with self.assertRaisesRegex(ValueError, "EMBEDDING_IDENTITY_MISMATCH"):
            build_package(self.path, "gpu", "snap", (ddl_source("CREATE TABLE APP.T(ID NUMBER);"),),
                          embedding=(self.profile, lambda inputs: ("wrong", [])))
        self.assertFalse(self.path.exists())
