import io
import sqlite3
import tempfile
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from py7zr import SevenZipFile

from apps.management.api import create_app
from apps.management.models import LiteLLM
from apps.management.pipeline import worker_build
from apps.management.queue import Queue
from apps.management.worker import run_once
from packages.compiler.build import Source, build_package
from packages.compiler.embedding import PreviousVectors
from packages.compiler.ingest import SourceFile, digest
from packages.compiler.odi_import import import_odi
from packages.contracts.sqlite_schema import create_database
from packages.knowledge.standalone import validate_file
from packages.knowledge.vectors import CONTEXT_PREPROCESSING, EmbeddingProfile
from tests.test_t13 import ORIGIN, analysis_fixture_reply, upload_source


class DailyScanTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.db = self.root / "management.sqlite"
        create_database(self.db, "management")
        self.client = self.enterContext(TestClient(create_app(self.db, self.root, None, origin=ORIGIN),
                                                   base_url=ORIGIN, client=("127.0.0.1", 1234)))
        self.headers = {"Origin": ORIGIN}
        response = self.client.post("/api/v1/projects", headers=self.headers,
                                    json={"code": "deneme", "display_name": "Deneme"})
        self.assertEqual(response.status_code, 201, response.text)
        self.project = response.json()["id"]
        self.calls = []
        self.available = True
        self.enterContext(patch.dict("os.environ", {"CORTEX_BUILD_MODEL_REVISION": "daily-fixture"}))
        self.enterContext(patch("apps.management.pipeline.from_environment", self.gateway))

    def gateway(self, _profile):
        if not self.available:
            raise ValueError("OFFLINE")
        return LiteLLM(base="https://fixture.invalid", origin="https://fixture.invalid", key="synthetic",
                      transport=httpx.MockTransport(lambda request: analysis_fixture_reply(
                          request, on_call=lambda role, alias, _payload: self.calls.append((role, alias)))))

    def scan(self, *sources, recovered=None):
        if recovered:
            response = self.client.post(f"/api/v1/jobs/{recovered}/resume", headers=self.headers)
        else:
            selection = {"source_ids": [row["id"] for row in sources]} if sources else {"selection": "all"}
            response = self.client.post("/api/v1/jobs", headers=self.headers,
                                        json={"project_id": self.project, **selection})
        self.assertEqual(response.status_code, 202, response.text)
        job = response.json()["id"]
        queue = Queue(self.db)
        if not self.available:
            with self.assertRaisesRegex(ValueError, "BUILD_MODEL_STEP_FAILED"):
                run_once(queue, "fixture", lambda lease, stop: worker_build(queue, self.root, lease, stop))
        else:
            self.assertTrue(run_once(queue, "fixture", lambda lease, stop: worker_build(queue, self.root, lease, stop)))
        return self.client.get(f"/api/v1/jobs/{job}").json()

    def download(self, job):
        response = self.client.get(f"/api/v1/jobs/{job['id']}/sqlite")
        self.assertEqual(response.status_code, 200, response.text[:100] if not response.is_success else "")
        path = self.root / "download.sqlite"
        path.write_bytes(response.content)
        with closing(sqlite3.connect(path)) as db:
            return set(row[0] for row in db.execute("SELECT qualified_name FROM entity WHERE kind='table'"))

    def test_selection_preserves_other_source_and_failure_preserves_previous_output(self):
        old = upload_source(self.client, self.project, b"CREATE TABLE OLD_ROWS (ID NUMBER);")
        stable = upload_source(self.client, self.project, b"CREATE TABLE STABLE_ROWS (ID NUMBER);", filename="stable.sql")
        first = self.scan()
        self.assertTrue(first["current_sqlite"])
        self.assertEqual(self.download(first), {"OLD_ROWS", "STABLE_ROWS"})
        self.assertEqual([file.name for file in (self.root / "packages" / first["package_id"]).iterdir()], ["knowledge.sqlite"])
        imported = self.client.post("/api/v1/imports", headers=self.headers,
                                    data={"project_id": self.project, "kind": "ddl_export"},
                                    files={"file": ("new.sql", b"CREATE TABLE NEW_ROWS (ID NUMBER);")})
        updated = self.client.put(f"/api/v1/sources/{old['id']}", headers=self.headers | {"If-Match": "1"},
                                  json={"project_id": self.project, "kind": "ddl_export", "auto_build": False,
                                        "input_handle": imported.json()["input_handle"]}).json()
        self.available = False
        failed = self.scan(updated)
        self.assertEqual(failed["status"], "FAILED")
        self.assertEqual(self.download(first), {"OLD_ROWS", "STABLE_ROWS"})
        self.available = True
        second = self.scan(recovered=failed["id"])
        self.assertTrue(second["current_sqlite"])
        self.assertEqual(self.download(second), {"NEW_ROWS", "STABLE_ROWS"})
        self.calls.clear()
        unchanged = self.scan(stable)
        self.assertEqual(unchanged["incremental"]["status"], "NO_CHANGE")
        self.assertIsNone(unchanged["package_id"])
        self.assertEqual(self.calls, [])
        removed = self.client.delete(f"/api/v1/sources/{stable['id']}", params={"project_id": self.project},
                                     headers=self.headers | {"If-Match": "1"})
        self.assertEqual(removed.status_code, 200, removed.text)
        self.assertEqual(self.download(self.scan(updated)), {"NEW_ROWS"})
        self.assertEqual(self.download(second), {"NEW_ROWS", "STABLE_ROWS"})
        self.assertEqual(self.client.get("/api/v1/projects", headers={"Host": "remote.invalid"}).status_code, 403)
        self.assertEqual(self.client.post("/api/v1/jobs", json={}).status_code, 403)

    def test_first_selected_source_has_valid_sqlite(self):
        item = upload_source(self.client, self.project, b"CREATE TABLE ONLY_SELECTED (ID NUMBER);")
        upload_source(self.client, self.project, b"CREATE TABLE NOT_SELECTED (ID NUMBER);", filename="unselected.sql")
        self.assertEqual(self.download(self.scan(item)), {"ONLY_SELECTED"})

    def test_custom_embedding_alias_is_recorded_and_isolates_vector_reuse(self):
        ddl = "CREATE TABLE SAMPLED (ID NUMBER);"
        item = SourceFile("fixture.sql", digest(ddl.encode()), ddl, "ACCEPTED")
        source = Source("ddl", "ddl_export", "db", "fixture", (item,), ("catalog:read",))
        profile = EmbeddingProfile("fixture", 3, CONTEXT_PREPROCESSING, "gateway", 1024, "team/vector")
        archive = self.root / "custom"
        build_package(archive, "deneme", "fixture", [source], standalone=True, embedding=(
            profile, lambda entries: (profile.fingerprint, [(1, 0, 0)] * len(entries)),
        ))
        path = archive / "knowledge.sqlite"
        manifest = validate_file(path, "deneme")
        self.assertEqual(manifest["provenance"]["model_profile"]["embedding"]["model_id"], profile.alias)
        with closing(sqlite3.connect(path)) as db:
            self.assertIsNotNone(PreviousVectors(db, profile).model)
            other = EmbeddingProfile("fixture", 3, CONTEXT_PREPROCESSING, "gateway", 1024)
            self.assertIsNone(PreviousVectors(db, other).model)


class OdiArchiveTests(unittest.TestCase):
    XML = b'<SunopsisExport><Object class="SnpModel"><Field name="IMod">1</Field><Field name="ModName">Sample</Field></Object></SunopsisExport>'

    def test_plain_zip_and_sevenzip_share_xml_identity(self):
        plain = import_odi(io.BytesIO(self.XML), "export.xml")
        for archive_type, extension in ((zipfile.ZipFile, "zip"), (SevenZipFile, "7z")):
            archive_bytes = io.BytesIO()
            with archive_type(archive_bytes, "w") as archive:
                if extension == "7z":
                    archive.writestr(self.XML, "export.xml")
                else:
                    archive.writestr("export.xml", self.XML)
            archive_bytes.seek(0)
            self.assertEqual(import_odi(archive_bytes, f"export.{extension}"), plain)

    def test_unsafe_member_and_external_xml_are_rejected(self):
        archive_bytes = io.BytesIO()
        with zipfile.ZipFile(archive_bytes, "w") as archive:
            archive.writestr("../export.xml", self.XML)
        archive_bytes.seek(0)
        with self.assertRaises(ValueError):
            import_odi(archive_bytes, "export.zip")
        with self.assertRaises(ValueError):
            import_odi(io.BytesIO(b'<!DOCTYPE SunopsisExport>' + self.XML), "export.xml")
