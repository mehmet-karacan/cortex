import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from jsonschema import Draft202012Validator

from packages.contracts import read_contract, read_manifest
from packages.contracts.sqlite_schema import create_database
from packages.knowledge import file_digest, open_package
from tests.fixture_package import create_fixture


class FoundationTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.directory = Path(scratch.name)

    def test_management_schema(self):
        path = self.directory / "management.sqlite"
        create_database(path, "management")
        with self.assertRaises(FileExistsError):
            create_database(path, "management")
        with closing(sqlite3.connect(path)) as database:
            self.assertEqual(database.execute("SELECT count(*) FROM job").fetchone(), (0,))

    def test_runtime_refuses_missing_and_other_project(self):
        path = self.directory / "package"
        with self.assertRaisesRegex(ValueError, "PACKAGE_MISSING"):
            open_package(path, "gpu")
        create_fixture(path)
        with self.assertRaisesRegex(ValueError, "PACKAGE_PROJECT_MISMATCH"):
            open_package(path, "sky")

    def test_local_package_is_read_only(self):
        path = self.directory / "package"
        create_fixture(path)
        manifest, database = open_package(path, "gpu")
        with closing(database):
            self.assertFalse(manifest["compatibility"]["activation_allowed"])
            self.assertEqual(database.execute("SELECT count(*) FROM chunk_fts").fetchone(), (0,))
            with self.assertRaises(sqlite3.OperationalError):
                database.execute("DELETE FROM package_metadata")
            with self.assertRaises(sqlite3.DatabaseError):
                database.execute("ATTACH ':memory:' AS outside_package")

    def test_strict_manifest(self):
        path = self.directory / "package"
        manifest = create_fixture(path)
        output = path / "manifest.json"
        for bad in [{"extra": "value"}, {"built_at": "invalid"}, {"format_version": "2.0.0"}]:
            with self.subTest(bad=bad):
                output.write_text(json.dumps(manifest | bad), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "MANIFEST_SCHEMA_MISMATCH"):
                    read_manifest(output)
        output.write_text('{"project_id":"gpu","project_id":"sky"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "DUPLICATE_JSON_KEY"):
            read_manifest(output)

    def test_hash_and_version_fail_independently(self):
        path = self.directory / "package"
        manifest = create_fixture(path)
        knowledge = path / "knowledge.sqlite"
        with closing(sqlite3.connect(knowledge)) as database:
            database.execute("PRAGMA user_version=2")
        with self.assertRaisesRegex(ValueError, "ARTIFACT_HASH_MISMATCH"):
            open_package(path, "gpu")
        manifest["artifacts"]["knowledge"]["sha256"] = file_digest(knowledge)
        (path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "PACKAGE_SCHEMA_MISMATCH"):
            open_package(path, "gpu")

    def test_tools_declare_strict_inputs(self):
        registry = read_contract("mcp-araclari.json")
        self.assertEqual(len(registry["tools"]), 5)
        for tool in registry["tools"]:
            Draft202012Validator.check_schema(tool["inputSchema"])
            Draft202012Validator.check_schema(tool["outputSchema"])
            self.assertFalse(tool["inputSchema"]["additionalProperties"])
            self.assertFalse(set(tool["inputSchema"]["properties"]) & set(registry["x-contract"]["forbidden_input_fields"]))

    def test_runtime_import_boundary(self):
        script = """
import importlib.abc
import sys
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, *args):
        if fullname.split('.')[0] in {
            'oracledb', 'psycopg', 'git', 'dulwich', 'sqlglot', 'lxml', 'defusedxml',
            'openai', 'litellm', 'subprocess',
        } or fullname.startswith(('apps.management', 'packages.compiler')):
            raise AssertionError(fullname)
sys.meta_path.insert(0, Block())
import apps.runtime.__main__
"""
        process = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
        self.assertEqual(process.returncode, 0, process.stderr)
