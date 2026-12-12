import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from apps.management.api import Principal, create_app
from apps.management.pipeline import worker_build
from apps.management.queue import Queue
from apps.management.registry import new_project, transaction
from apps.management.worker import run_once
from packages.contracts import read_manifest
from packages.contracts.sqlite_schema import create_database


ORIGIN = "http://127.0.0.1:8765"
SCOPES = frozenset({
    "project:read", "project:manage", "source:read", "source:manage", "job:read", "job:create",
    "job:cancel", "usage:read", "package:read", "catalog:read", "catalog:source.read",
})


def fixture(path, root, *, assets=None):
    with transaction(path) as db:
        gpu = new_project(db, "gpu", "GPU", "sentetik-kullanıcı", {"gpu"})
        sky = new_project(db, "sky", "SKY", "sentetik-kullanıcı", {"sky"})
    def auth(token):
        if token == "local-test-gpu":
            return Principal("sentetik-kullanıcı", SCOPES, frozenset({"gpu"}))
        if token == "local-test-both":
            return Principal("sentetik-kullanıcı", SCOPES, frozenset({"gpu", "sky"}))
        return None
    return create_app(path, root, auth, origin=ORIGIN, assets=assets), gpu, sky


def upload_source(client, gpu):
    headers = {"origin": ORIGIN, "authorization": "Bearer local-test-gpu"}
    imported = client.post("/api/v1/imports", data={"project_id": gpu, "kind": "ddl_export"}, files={
        "file": ("ddl.sql", b"CREATE TABLE GPU.DEMO (ID NUMBER);", "text/plain")
    }, headers=headers)
    assert imported.status_code == 202, imported.text
    created = client.post("/api/v1/sources", json={
        "project_id": gpu, "source_key": "yerel-ddl", "component_id": "db", "kind": "ddl_export",
        "subpath": ".", "auto_build": False, "required_for_publish": True,
        "input_handle": imported.json()["input_handle"],
    }, headers=headers)
    assert created.status_code == 201, created.text
    return created.json()


class ManagementTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.db = self.root / "management.sqlite"
        create_database(self.db, "management")
        self.app, self.gpu, self.sky = fixture(self.db, self.root)
        self.client = TestClient(self.app)
        self.headers = {"origin": ORIGIN, "authorization": "Bearer local-test-gpu"}

    def test_authorized_local_import_to_build_and_sse(self):
        source = upload_source(self.client, self.gpu)
        body = {"project_id": self.gpu, "source_ids": [source["id"]], "build_mode": "full"}
        response = self.client.post("/api/v1/jobs", json=body, headers=self.headers)
        self.assertEqual(response.status_code, 202, response.text)
        self.assertIsNone(response.json()["source_snapshot_id"])
        job = response.json()["id"]
        again = self.client.post("/api/v1/jobs", json=body, headers=self.headers)
        self.assertEqual(job, again.json()["id"])
        queue = Queue(self.db)
        self.assertTrue(run_once(queue, "fixture-worker", lambda lease, stop: worker_build(queue, self.root, lease, stop)))
        value = self.client.get("/api/v1/jobs/" + job, headers=self.headers).json()
        self.assertEqual(value["status"], "SUCCEEDED")
        event = self.client.get("/api/v1/jobs/" + job + "/events", headers=self.headers | {"Last-Event-ID": "1"})
        self.assertEqual(event.status_code, 200)
        self.assertIn("event: completed", event.text)
        self.assertNotIn("event: queued", event.text)
        packages = self.client.get("/api/v1/packages", params={"project_id": self.gpu}, headers=self.headers).json()
        package = packages["items"][0]
        m = read_manifest(self.root / "packages" / package["package_id"] / "manifest.json")
        self.assertFalse(m["compatibility"]["activation_allowed"])

    def test_permission_and_if_match(self):
        self.assertEqual(self.client.get("/api/v1/projects").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/sources", params={"project_id": self.sky}, headers=self.headers).status_code, 403)
        response = self.client.put("/api/v1/projects/" + self.gpu, json={"code": "gpu", "display_name": "Yeni Ad"},
                                   headers=self.headers | {"If-Match": "0"})
        self.assertEqual(response.status_code, 409)
        response = self.client.put("/api/v1/projects/" + self.gpu, json={"code": "gpu", "display_name": "Yeni Ad"},
                                   headers=self.headers | {"If-Match": "1", "Origin": "https://another.test"})
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    import uvicorn
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        db = root / "management.sqlite"
        create_database(db, "management")
        application, gpu, _sky = fixture(db, root, assets=Path("ui/dist"))
        with TestClient(application) as local:
            upload_source(local, gpu)
        uvicorn.run(application, host="127.0.0.1", port=8765, access_log=False, proxy_headers=False)
