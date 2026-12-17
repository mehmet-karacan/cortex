import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

from packages.compiler.build import build_package
from packages.compiler.model import Analysis, Entity, Proof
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

    def test_scan_allows_io_wait_with_separate_cpu_and_wall_bounds(self):
        build_package(self.path, "gpu", "snap", (ddl_source("CREATE TABLE APP.T (ID NUMBER);"),),
                      embedding=(self.profile, lambda texts: (self.profile.fingerprint, [[1, 0] for _ in texts])))
        manifest, db = open_package(self.path, "gpu")
        with closing(db):
            catalog = Catalog(manifest, db, {"catalog:read"})
            for wall, cpu, passed in ((6, 3, True), (6, 5.1, False), (7.1, 3, False)):
                with (
                    self.subTest(wall=wall, cpu=cpu),
                    patch("packages.knowledge.vectors.time.monotonic", side_effect=[0, wall]),
                    patch("packages.knowledge.vectors.time.thread_time", side_effect=[0, cpu]),
                ):
                    failures = []
                    result = hybrid_search(catalog, self.profile, lambda _: (self.profile.fingerprint, [1, 0]),
                                           "APP.T", ["table"], None, 5, on_fallback=failures.append)
                    if passed:
                        self.assertEqual(result[0][0]["qualified_name"], "APP.T")
                        self.assertEqual(failures, [])
                    else:
                        self.assertIsNone(result)
                        self.assertEqual(failures, ["HYBRID_SCAN_LIMIT"])

    def test_hybrid_scans_past_v14_component_limit(self):
        profile = replace(self.profile, dimensions=1024)
        sample_count = 64479
        dominant = [1.0] + [0.0] * 1023
        background = [0.0, 1.0] + [0.0] * 1022
        catalog = Mock()
        catalog.manifest = {"provenance": {"model_profile": {"embedding": {
            "enabled": True, "model_id": profile.alias, "model_revision": profile.fingerprint,
            "preprocessing_version": profile.preprocessing, "dimensions": profile.dimensions,
        }}}}
        catalog.parameters = {}
        catalog.search_candidates.return_value = []
        catalog.entity.side_effect = lambda key: key

        class VectorRows:
            def __init__(self, cap):
                self.cap = cap

            def __iter__(self):
                for i in range(min(self.cap, sample_count)):
                    yield {"id": f"{i:05}", "vector": dominant if i == sample_count - 1 else background}

            def close(self):
                pass

        catalog.database.execute.side_effect = lambda _sql, args: VectorRows(args["cap"])
        with patch("packages.knowledge.vectors.unpack_vector", new=lambda vector, _size: vector), (
            patch("packages.knowledge.vectors.time.monotonic", return_value=0)
        ):
            hits, _ = hybrid_search(catalog, profile, lambda _: (profile.fingerprint, dominant),
                                    "ölçek sorgusu", None, None, 5)
        self.assertEqual(hits[0], f"{sample_count - 1:05}")

    def test_hybrid_paginates_beyond_legacy_4882_limit(self):
        total = 5200
        profile = replace(self.profile, dimensions=1024)
        relevant = [1.0] + [0.0] * 1023
        other = [0.0, 1.0] + [0.0] * 1022

        def entries(_file, _kind):
            return Analysis("vector-scale-fixture", [Entity("table", f"KAYIT-{index:05}", f"KAYIT-{index:05}",
                                                           Proof({"line_start": index+1}, f"KAYIT-{index:05}"))
                                                     for index in range(total)])

        def encode(inputs):
            return profile.fingerprint, [relevant if f"KAYIT-{total-1:05}" in entry else other for entry in inputs]

        build_package(self.path, "gpu", "scale-snapshot", (ddl_source("CREATE TABLE APP.T(ID NUMBER);"),),
                      analyze_file=entries, embedding=(profile, encode))
        manifest, db = open_package(self.path, "gpu")
        with closing(db):
            catalog = Catalog(manifest, db, {"catalog:read"})
            query = lambda _: (profile.fingerprint, relevant)
            first, more = hybrid_search(catalog, profile, query, "sözcüksel eşleşme yok", ["table"], None, 10)
            second, _ = hybrid_search(catalog, profile, query, "sözcüksel eşleşme yok", ["table"], None, 10, 10)
            repeat, _ = hybrid_search(catalog, profile, query, "sözcüksel eşleşme yok", ["table"], None, 20)
        self.assertTrue(more)
        self.assertEqual(first[0]["display_name"], f"KAYIT-{total-1:05}")
        self.assertEqual([row["id"] for row in first+second], [row["id"] for row in repeat])
