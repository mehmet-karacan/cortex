import json
from importlib.util import find_spec
import os
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from packages.knowledge.standalone import StandalonePackage, validate_file
from tests.fixture_package import create_fixture


class StandaloneRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = self.root / "knowledge.sqlite"

    def replace(self, name, project="gpu"):
        folder = self.root / name
        manifest = create_fixture(folder)
        manifest.pop("artifacts")
        manifest.update(package_id=name, project_id=project)
        path = folder / "knowledge.sqlite"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("UPDATE package_metadata SET package_id=?,project_id=?", (name, project))
            db.execute("INSERT INTO package_info VALUES (1,?)", (json.dumps(manifest),))
        temporary = self.root / "incoming.tmp"
        shutil.copyfile(path, temporary)
        os.replace(temporary, self.path)

    def test_replacement_preserves_open_queries_and_rejects_other_project(self):
        current = self.enterContext(StandalonePackage(self.path, "gpu"))
        self.replace("first")
        current.refresh()
        manifest, old = current()
        with closing(old):
            self.assertEqual(manifest["package_id"], "first")
            self.replace("other", "sky")
            current.refresh()
            manifest, rejected = current()
            with closing(rejected):
                self.assertEqual(manifest["package_id"], "first")
            self.path.unlink()
            current.refresh()
            manifest, missing = current()
            with closing(missing):
                self.assertEqual(manifest["package_id"], "first")
            self.path.write_bytes(b"not a database")
            current.refresh()
            manifest, corrupt = current()
            with closing(corrupt):
                self.assertEqual(manifest["package_id"], "first")
            self.replace("second")
            current.refresh()
            manifest, new = current()
            with closing(new):
                self.assertEqual(manifest["package_id"], "second")
                self.assertEqual(old.execute("SELECT package_id FROM package_metadata").fetchone(), ("first",))
                with self.assertRaises(sqlite3.OperationalError):
                    new.execute("DELETE FROM package_info")

    def test_unexpected_schema_is_rejected(self):
        self.replace("first")
        with closing(sqlite3.connect(self.path)) as database:
            database.execute("CREATE VIEW unrelated AS SELECT 1")
        with self.assertRaisesRegex(ValueError, "PACKAGE_SCHEMA_MISMATCH"):
            validate_file(self.path, "gpu")

    @unittest.skipUnless(find_spec("fastmcp"), "İzole runtime bağımlılığı gerekli.")
    def test_local_mcp_streamable_http_and_origin(self):
        from starlette.testclient import TestClient
        from apps.runtime.server import local_http_app
        from apps.runtime.tools import Tools

        self.replace("first")
        current = self.enterContext(StandalonePackage(self.path, "gpu"))
        app = local_http_app(Tools(current, b"synthetic-key-for-local-wire-tests"), 8766)
        client = self.enterContext(TestClient(app, base_url="http://127.0.0.1:8766"))
        headers = {"accept": "application/json, text/event-stream", "mcp-protocol-version": "2025-11-25"}
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        self.assertEqual(len(client.post("/mcp", headers=headers, json=body).json()["result"]["tools"]), 5)
        self.assertEqual(client.post("/mcp", headers=headers | {"origin": "https://unrelated.invalid"},
                                     json=body).status_code, 403)
        status = body | {"method": "tools/call", "params": {"name": "get_catalog_status", "arguments": {}}}
        result = client.post("/mcp", headers=headers, json=status).json()["result"]["structuredContent"]
        self.assertEqual((result["package_id"], result["project_id"]), ("first", "gpu"))
