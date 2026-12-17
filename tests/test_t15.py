import sqlite3
import tempfile
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from apps.management.cache import PREVIOUS_PARSER_COMPILER, ParserCache
from apps.management.registry import new_project, transaction
from packages.compiler.build import analyze, build_package
from packages.compiler.ingest import Limits, inspect
from packages.contracts.sqlite_schema import create_database
from packages.knowledge import open_package
from packages.knowledge.vectors import EmbeddingProfile
from tests.test_t08 import ddl_source


class CacheTests(unittest.TestCase):
    def test_web_import_proof_cache_follows_the_exported_prefix(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbpath = root / "management.sqlite"
            create_database(dbpath, "management")
            with transaction(dbpath) as db:
                project = new_project(db, "gpu", "GPU", "fixture", {"gpu"})
            client = inspect("client.js", b'import {BASE} from "./base"; fetch(BASE + "/items");', Limits())
            initial = inspect("base.js", b'export const BASE = "/old";', Limits())
            changed = inspect("base.js", b'export const BASE = "/new";', Limits())
            template = replace(ddl_source("CREATE TABLE APP.A (ID NUMBER);"), kind="document")
            for label, prefix, hits in (("first", initial, 0), ("unchanged", initial, 1), ("changed", changed, 0)):
                cache = ParserCache(dbpath, root / "cache", project, "version1")
                source = replace(template, files=(client, prefix))
                package = root / label
                build_package(package, "gpu", label, (source,), cache=cache)
                _, database = open_package(package, "gpu")
                with closing(database):
                    route, locator = database.execute(
                        "SELECT json_extract(e.properties_json,'$.route'), json_extract(v.locator_json,'$.content_sha256') "
                        "FROM entity e JOIN entity_evidence l ON l.entity_id=e.id "
                        "JOIN evidence v ON v.id=l.evidence_id WHERE l.claim_kind='context'"
                    ).fetchone()
                self.assertEqual((route, locator), ("/new/items" if label == "changed" else "/old/items", prefix.sha256))
                self.assertEqual(cache.hits, hits)

    def test_context_proof_parser_revision_invalidates_only_changed_adapters(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbpath = root / "management.sqlite"
            create_database(dbpath, "management")
            with transaction(dbpath) as db:
                project = new_project(db, "gpu", "GPU", "fixture", {"gpu"})
            source = ddl_source("CREATE PROCEDURE APP.P IS BEGIN EXECUTE IMMEDIATE stmt; END;")
            sql = source.files[0]
            java = inspect("Sample.java", b"import expected.Type; class Sample {}", Limits())
            document = inspect("readme.md", b"# Scope\n\nDescribe the contract.", Limits())

            def previous(file, kind):
                parsed = analyze(file, kind)
                parsed.entities[:] = [replace(entity, context_proofs=()) for entity in parsed.entities]
                return parsed

            with (patch("apps.management.cache.COMPILER", PREVIOUS_PARSER_COMPILER),
                  patch("apps.management.cache.SOURCE_CODE_COMPILER", PREVIOUS_PARSER_COMPILER)):
                stale = ParserCache(dbpath, root / "cache", project, "version1")
                for file in (sql, java, document):
                    stale.analyze(source, file, previous)

            current = ParserCache(dbpath, root / "cache", project, "version1")
            for file in (sql, java):
                parsed = current.analyze(source, file, analyze)
                self.assertTrue(parsed.entities[0].context_proofs)
            self.assertEqual(current.hits, 0)
            current.analyze(source, document, analyze)
            self.assertEqual(current.hits, 1)
            reloaded = current.analyze(source, java, analyze)
            self.assertEqual(current.hits, 2)
            self.assertEqual(reloaded.entities[0].context_proofs[0].locator["context_kind"], "java_explicit_imports")

    def test_current_snapshot_matches_full_build_and_drops_all_deleted_derivatives(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dbpath = root / "management.sqlite"
            create_database(dbpath, "management")
            with transaction(dbpath) as db:
                project = new_project(db, "gpu", "GPU", "fixture", {"gpu"})
            keep = ddl_source("CREATE TABLE APP.KEPT (ID NUMBER);", path="kept.sql")
            gone = ddl_source("CREATE TABLE APP.DELETED_TEST (ID NUMBER);", path="removed.sql")
            full = replace(keep, files=keep.files + gone.files)
            profile = EmbeddingProfile("synthetic-model", 2, "v1", "fixture", 500)
            embedding = (profile, lambda contents: (profile.fingerprint, [[1, 2] for _ in contents]))
            original = ParserCache(dbpath, root / "cache", project, "version1")
            build_package(root / "old", "gpu", "old", (full,), cache=original, embedding=embedding)
            with closing(sqlite3.connect(root / "old" / "knowledge.sqlite")) as db:
                old = db.execute("SELECT id FROM entity WHERE qualified_name='APP.DELETED_TEST'").fetchone()[0]
                removed = db.execute("SELECT evidence_id FROM entity_evidence WHERE entity_id=?", (old,)).fetchone()[0]
            cached = ParserCache(dbpath, root / "cache", project, "version1")
            build_package(root / "new", "gpu", "new", (keep,), cache=cached, embedding=embedding)
            self.assertEqual(cached.hits, 1)
            cached.invalidate_missing()
            build_package(root / "full", "gpu", "new", (keep,), embedding=embedding)
            changed_scope = ParserCache(dbpath, root / "cache", project, "version1")
            changed_scope.analyze(replace(keep, scopes=("private",)), keep.files[0], analyze)
            self.assertEqual(changed_scope.hits, 0)
            manifest, db = open_package(root / "new", "gpu")
            with closing(db), closing(sqlite3.connect(root / "full" / "knowledge.sqlite")) as reference:
                self.assertFalse(db.execute("SELECT 1 FROM entity WHERE id=?", (old,)).fetchone())
                self.assertFalse(db.execute("SELECT 1 FROM evidence WHERE id=?", (removed,)).fetchone())
                self.assertFalse(db.execute("SELECT 1 FROM relation WHERE from_entity_id=? OR to_entity_id=?", (old, old)).fetchone())
                self.assertFalse(db.execute("SELECT 1 FROM chunk_fts WHERE chunk_fts MATCH 'DELETED_TEST'").fetchone())
                for table in ("entity", "evidence", "relation", "chunk", "chunk_vector", "entity_evidence"):
                    self.assertEqual([tuple(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY 1,2")],
                                     reference.execute(f"SELECT * FROM {table} ORDER BY 1,2").fetchall())
            self.assertEqual(len(list((root / "cache").glob("*.json"))), 2)
            self.assertFalse(any("DELETED_TEST" in file.read_text(encoding="utf-8")
                                 for file in (root / "cache").glob("*.json")))
