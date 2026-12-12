import io
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from packages.compiler.build import Source, build_package, validate_content
from packages.compiler.ingest import import_file
from packages.knowledge import open_package


def ddl_source(text, *, key="ddl", scope="catalog:read", path="ddl.sql"):
    data = import_file(io.BytesIO(text.encode()), path)
    return Source(key, "ddl_export", "db", data.sha256, (data,), (scope,))


class BuildTests(unittest.TestCase):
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
