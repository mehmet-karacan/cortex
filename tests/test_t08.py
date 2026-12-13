import io
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from packages.compiler.build import Source, build_package, validate_content
from packages.compiler.ingest import import_file
from packages.compiler.model import Analysis, Entity, Proof
from packages.knowledge import open_package
from packages.knowledge.catalog import Catalog
from packages.knowledge.vectors import CONTEXT_PREPROCESSING, EmbeddingProfile, hybrid_search


def ddl_source(text, *, key="ddl", scope="catalog:read", path="ddl.sql"):
    data = import_file(io.BytesIO(text.encode()), path)
    return Source(key, "ddl_export", "db", data.sha256, (data,), (scope,))


class BuildTests(unittest.TestCase):
    def test_context_chunks_cover_a_multibyte_proof_and_embed_each_input_once(self):
        body = "Bağlam ölçümü ve kaynak devamı.\n" * 62 + "SON_KANIT"
        calls = []

        def encode(items):
            calls.extend(items)
            self.assertTrue(all(len(item.encode()) <= 1024 for item in items))
            return "fixture-vector", [[1, 0] for _ in items]

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pkg"
            profile = EmbeddingProfile("fixture-vector", 2, CONTEXT_PREPROCESSING, "gateway", 1024)
            analyze = lambda _file, _kind: Analysis("fixture", [Entity("table", "GPU.CONTEXT", "CONTEXT", Proof({}, body))])
            build_package(path, "gpu", "snapshot", (ddl_source("CREATE TABLE GPU.CONTEXT (ID NUMBER);"),),
                          analyze_file=analyze, embedding=(profile, encode))
            _, db = open_package(path, "gpu")
            with closing(db):
                parts = db.execute("SELECT c.body FROM chunk c JOIN chunk_context x ON x.chunk_id=c.id ORDER BY x.position").fetchall()
                self.assertGreater(len(parts), 1)
                self.assertEqual("".join(row[0] for row in parts), body)
                self.assertEqual(db.execute("SELECT count(*) FROM chunk_vector").fetchone()[0], len(parts))
                self.assertEqual(len(calls), len(set(calls)))

    def test_context_graph_keeps_exact_and_respects_target_scope(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pkg"
            profile = EmbeddingProfile("fixture-vector", 2, CONTEXT_PREPROCESSING, "gateway", 1024)
            build_package(path, "gpu", "snapshot", (
                ddl_source("CREATE TABLE GPU.CONTEXT_PARENT (VISIBLE_KEY NUMBER PRIMARY KEY);"),
                ddl_source("CREATE TABLE GPU.HIDDEN_OBJECT (SECRET_KEY NUMBER);", key="private", scope="catalog:restricted"),
            ), embedding=(profile, lambda items: ("fixture-vector", [[1, 0] for _ in items])))
            manifest, db = open_package(path, "gpu")
            with closing(db):
                catalog = Catalog(manifest, db, {"catalog:read"})
                rows, _ = hybrid_search(catalog, profile, lambda _: ("fixture-vector", [1, 0]), "GPU.CONTEXT_PARENT",
                                        None, None, 5)
                self.assertEqual(rows[0]["qualified_name"], "GPU.CONTEXT_PARENT")
                rows, _ = catalog.contextual_search("CONTEXT_PARENT kolon ilişkisi", ["column"], limit=5)
                self.assertEqual(rows[0]["qualified_name"], "GPU.CONTEXT_PARENT.VISIBLE_KEY")
                self.assertEqual(catalog.related_candidates("HIDDEN_OBJECT kolon ilişkisi", ["column"], None), [])
                mismatched = EmbeddingProfile("wrong-profile", 2, CONTEXT_PREPROCESSING, "gateway", 1024)
                self.assertIsNone(hybrid_search(catalog, mismatched, lambda _: self.fail("Model çağrısı olmamalı"),
                                                "CONTEXT_PARENT", None, None, 5))

    def test_evidence_and_scope_gates(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pkg"
            build_package(path, "gpu", "snapshot", (
                ddl_source("CREATE TABLE GPU.T (ID NUMBER);", scope="catalog:restricted"),
                ddl_source("CREATE TABLE GPU.PUBLIC_TABLE (ID NUMBER);", key="public"),
            ))
            manifest, db = open_package(path, "gpu")
            with closing(db):
                self.assertFalse(manifest["compatibility"]["activation_allowed"])
                self.assertEqual(db.execute("SELECT count(*) FROM entity").fetchone(), (4,))
                self.assertEqual(db.execute("SELECT count(*) FROM entity_evidence").fetchone(), (4,))
                self.assertEqual(db.execute("SELECT count(*) FROM chunk_fts WHERE chunk_fts MATCH 'PUBLIC_TABLE'").fetchone(), (2,))
            with closing(sqlite3.connect(path / "knowledge.sqlite")) as db:
                db.execute("DELETE FROM relation_evidence")
                with self.assertRaisesRegex(ValueError, "EVIDENCE_REQUIRED"):
                    validate_content(db)

    def test_missing_expected_source_blocks_and_wrong_project_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pkg"
            manifest = build_package(path, "sky", "snap", (ddl_source("CREATE TABLE A.B (ID NUMBER);"),),
                                     expected_sources={"ddl", "missing"})
            self.assertEqual(manifest["coverage"]["blocking_issue_count"], 1)
            with self.assertRaisesRegex(ValueError, "PACKAGE_PROJECT_MISMATCH"):
                open_package(path, "gpu")

    def test_proof_scope_must_include_source_scope(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pkg"
            build_package(path, "gpu", "snap", (
                ddl_source("CREATE TABLE A.B (ID NUMBER);", key="a", scope="catalog:restricted"),
                ddl_source("CREATE TABLE A.C (ID NUMBER);", key="b"),
            ))
            with closing(sqlite3.connect(path / "knowledge.sqlite")) as db:
                db.execute("UPDATE relation SET visibility_scope=(SELECT id FROM visibility_policy "
                           "WHERE required_scopes_json='[\"catalog:read\"]')")
                with self.assertRaisesRegex(ValueError, "SCOPE_NOT_INHERITED"):
                    validate_content(db)
