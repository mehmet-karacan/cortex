import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from threading import Event
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from apps.management.models import LiteLLM
from apps.management.publication import approve, require_publishable_coverage
from apps.management.pipeline import _acquire, worker_build
from apps.management.queue import Queue
from apps.management.registry import transaction
from apps.management.worker import run_once
from packages.compiler.incremental import resource_changes
from packages.compiler.ingest import SourceFile, digest
from packages.contracts.sqlite_schema import create_database
from packages.knowledge import open_package
from tests.test_t13 import ORIGIN, analysis_fixture_reply, fixture, upload_source


class IncrementalTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.db = self.root / "management.sqlite"
        create_database(self.db, "management")
        app, self.gpu, _ = fixture(self.db, self.root)
        self.client = self.enterContext(TestClient(app))
        self.headers = {"origin": ORIGIN, "authorization": "Bearer local-test-gpu"}
        self.queue = Queue(self.db)

    def run_build(self, mode, *, vectors=False, semantic=False):
        body = {"project_id": self.gpu, "selection": "all", "build_mode": mode}
        if not semantic:
            body["embedding_only" if vectors else "structural_only"] = True
        response = self.client.post("/api/v1/jobs", json=body, headers=self.headers)
        self.assertEqual(response.status_code, 202, response.text)
        job = response.json()["id"]
        self.assertTrue(run_once(self.queue, "incremental-fixture",
                                 lambda lease, stop: worker_build(self.queue, self.root, lease, stop)))
        result = self.client.get(f"/api/v1/jobs/{job}", headers=self.headers).json()
        self.assertEqual(result["status"], "SUCCEEDED")
        return result

    def test_incremental_vector_reuse_matches_clean_model_fixture(self):
        change = upload_source(self.client, self.gpu, b"CREATE TABLE GPU.OLD_DATA (VALUE_ID NUMBER);")
        upload_source(self.client, self.gpu, b"CREATE TABLE GPU.STABLE_DATA (ROW_ID NUMBER);", filename="stable.sql", component="stable")
        calls = []

        def gateway(_):
            transport = httpx.MockTransport(lambda request: analysis_fixture_reply(
                request, on_call=lambda role, _alias, values: calls.append((role, len(values["input"]))),
            ))
            return LiteLLM(base="https://fixture.invalid", origin="https://fixture.invalid", key="synthetic", transport=transport)

        with (
            patch.dict("os.environ", {"CORTEX_BUILD_MODEL_REVISION": "incremental-fixture"}),
            patch("apps.management.pipeline.from_environment", gateway),
        ):
            self.run_build("reuse_validated_cache", vectors=True)
            rec = self.client.post("/api/v1/imports", headers=self.headers, data={"project_id": self.gpu, "kind": "ddl_export"},
                                   files={"file": ("ddl.sql", b"CREATE TABLE GPU.NEW_DATA (VALUE_ID NUMBER);", "text/plain")})
            self.assertEqual(rec.status_code, 202)
            change_response = self.client.put(f"/api/v1/sources/{change['id']}", headers=self.headers | {"If-Match": "1"}, json={
                "project_id": self.gpu, "kind": "ddl_export", "subpath": ".", "auto_build": False,
                "required_for_publish": True, "input_handle": rec.json()["input_handle"],
            })
            self.assertEqual(change_response.status_code, 200, change_response.text)
            calls.clear()
            updated = self.run_build("incremental", vectors=True)
            incremental_calls = list(calls)
            calls.clear()
            reference = self.run_build("full", vectors=True)
            self.assertEqual(incremental_calls, [("vectorize", 2)])
            self.assertEqual(calls, [("vectorize", 4)])
        self.assertEqual(updated["incremental"]["reused_vectors"], 2)

        def vectors(row):
            _, database = open_package(self.root / "packages" / row["package_id"], "gpu")
            with closing(database):
                return database.execute(
                    "SELECT e.qualified_name,v.vector_model_id,v.vector FROM chunk_vector v "
                    "JOIN chunk c ON c.id=v.chunk_id JOIN entity e ON e.id=c.entity_id ORDER BY e.qualified_name"
                ).fetchall()

        self.assertEqual(vectors(updated), vectors(reference))
        self.assertTrue(all("OLD_DATA" not in row[0] for row in vectors(updated)))

    def test_compiler_upgrade_reuses_only_matching_deployed_vectors_from_validated_package(self):
        from hashlib import sha256

        upload_source(self.client, self.gpu, b"CREATE TABLE GPU.DATASET (ID NUMBER);")
        calls = []
        deployment = "embedding-deployment-fixture"

        def gateway(_):
            def send(request):
                response = analysis_fixture_reply(
                    request, on_call=lambda role, _alias, _values: calls.append(role)
                )
                response.headers["x-litellm-model-id"] = deployment
                return response
            return LiteLLM(base="https://fixture.invalid", origin="https://fixture.invalid", key="synthetic",
                           transport=httpx.MockTransport(send))

        settings = {"CORTEX_BUILD_MODEL_REVISION": "compiler-upgrade-fixture",
                    "CORTEX_BUILD_EMBEDDING_DEPLOYMENT_SHA256": sha256(deployment.encode()).hexdigest()}
        with patch.dict("os.environ", settings), patch("apps.management.pipeline.from_environment", gateway):
            with patch("apps.management.pipeline.COMPILER", "cortex-old-fixture"):
                old = self.run_build("reuse_validated_cache", vectors=True)
            self.assertEqual(calls, ["vectorize"])
            calls.clear()
            with patch("apps.management.build_models.BuildModels._vector_cache", return_value=None):
                new = self.run_build("reuse_validated_cache", vectors=True)
            self.assertNotEqual(old["id"], new["id"])
            self.assertNotEqual(old["package_id"], new["package_id"])
            self.assertEqual(calls, [])
            deployment = "another-embedding-deployment-fixture"
            settings["CORTEX_BUILD_EMBEDDING_DEPLOYMENT_SHA256"] = sha256(deployment.encode()).hexdigest()
            with patch.dict("os.environ", settings):
                self.run_build("reuse_validated_cache", vectors=True)
            self.assertEqual(calls, ["vectorize"])

    def test_failed_acquisition_keeps_full_candidate_and_marks_unknown_scope(self):
        first = upload_source(self.client, self.gpu)
        upload_source(self.client, self.gpu, b"CREATE TABLE GPU.STABLE (ID NUMBER);", filename="stable.sql", component="stable")
        full = self.run_build("reuse_validated_cache")

        def acquire(root, row, *args, **kwargs):
            if row["id"] == first["id"]:
                raise ValueError("FIXTURE_SOURCE_UNAVAILABLE")
            return _acquire(root, row, *args, **kwargs)

        with patch("apps.management.pipeline._acquire", acquire):
            partial = self.run_build("incremental")
        self.assertEqual(partial["source_scope"], "partial")
        self.assertEqual(partial["incremental"]["status"], "PARTIAL_INPUT")
        self.assertEqual(partial["incremental"]["unavailable_sources"], 1)
        summary = self.client.get("/api/v1/catalog/overview", headers=self.headers, params={"project_id": self.gpu}).json()
        self.assertEqual(summary["source_scope"], "full")
        self.assertTrue((self.root / "packages" / full["package_id"]).exists())

    def test_semantic_incremental_reuses_reviewed_unchanged_claim(self):
        change = upload_source(self.client, self.gpu, b"CREATE TABLE GPU.REMOVE_ME (VALUE_ID NUMBER);")
        upload_source(self.client, self.gpu, b"CREATE TABLE GPU.KEEP_ME (ROW_ID NUMBER);", filename="stable.sql", component="stable")
        calls = []

        def gateway(_):
            transport = httpx.MockTransport(lambda request: analysis_fixture_reply(
                request, on_call=lambda role, _alias, _values: calls.append(role),
            ))
            return LiteLLM(base="https://fixture.invalid", origin="https://fixture.invalid", key="synthetic", transport=transport)

        with (
            patch.dict("os.environ", {"CORTEX_BUILD_MODEL_REVISION": "incremental-semantic-fixture"}),
            patch("apps.management.pipeline.from_environment", gateway),
        ):
            baseline = self.run_build("reuse_validated_cache", semantic=True)
            calls.clear()
            unchanged = self.run_build("incremental", semantic=True)
            self.assertEqual(unchanged["incremental"]["status"], "NO_CHANGE")
            self.assertEqual(unchanged["incremental"]["previous_job"], baseline["id"])
            self.assertIsNone(unchanged["package_id"])
            self.assertEqual(calls, [])
            handle = self.client.post(
                "/api/v1/imports", headers=self.headers, data={"project_id": self.gpu, "kind": "ddl_export"},
                files={"file": ("ddl.sql", b"CREATE TABLE GPU.CURRENT_DATA (VALUE_ID NUMBER);", "text/plain")},
            ).json()["input_handle"]
            updated = self.client.put(
                f"/api/v1/sources/{change['id']}", headers=self.headers | {"If-Match": "1"},
                json={"project_id": self.gpu, "kind": "ddl_export", "subpath": ".", "auto_build": False,
                      "required_for_publish": True, "input_handle": handle},
            )
            self.assertEqual(updated.status_code, 200, updated.text)
            calls.clear()
            candidate = self.run_build("incremental", semantic=True)
            narrow = calls.count("analysis")
            calls.clear()
            clean = self.run_build("full", semantic=True)
            self.assertLess(narrow, calls.count("analysis"))
        self.assertGreater(candidate["incremental"]["reused_claims"], 0)

        def claims(job):
            manifest, db = open_package(self.root / "packages" / job["package_id"], "gpu")
            with closing(db):
                rows = db.execute(
                    "SELECT p.qualified_name,c.body,e.verification_status FROM entity e JOIN chunk c ON c.entity_id=e.id "
                    "JOIN entity p ON p.id=json_extract(e.properties_json,'$.analysis.anchor_id') "
                    "WHERE json_extract(e.properties_json,'$.analysis.role')='analysis' ORDER BY 1,2"
                ).fetchall()
            return manifest, [tuple(row) for row in rows]

        manifest, revised = claims(candidate)
        self.assertEqual(revised, claims(clean)[1])
        self.assertTrue(revised)
        self.assertNotIn("ANALYSIS_INCOMPLETE", manifest["coverage"]["known_limitations"])
        require_publishable_coverage(manifest)
        approve(self.db, self.root / "packages", candidate["package_id"], "incremental-reviewer", {"gpu"}, {"package:approve"})
        approve(self.db, self.root / "packages", clean["package_id"], "incremental-reviewer", {"gpu"}, {"package:approve"})

    def test_rename_requires_unique_content_and_unknown_source_cannot_delete(self):
        def file(path, text):
            return SourceFile(path, digest(text.encode()), text, "accepted")

        original = [file("before.md", "A"), file("old.md", "B")]
        changed = [file("after.md", "A")]
        full = resource_changes(original, changed, kind="document")
        self.assertEqual((full["renamed"], full["removed"], full["unknown"]), (1, 1, 0))
        partial = resource_changes(original, changed, kind="document", complete=False)
        self.assertEqual((partial["renamed"], partial["removed"], partial["unknown"]), (0, 0, 2))
        first = file("guide.md", "# Önce\nBirinci bölüm\n# Sonra\n" + "x" * 2200)
        second = file("guide.md", first.text[:-1] + "y")
        parts = resource_changes([first], [second], kind="document")["sections"]
        self.assertEqual((parts["updated"], parts["unchanged"]), (1, 1))

    def test_expired_acquisition_resumes_without_fetching_completed_source(self):
        upload_source(self.client, self.gpu)
        upload_source(self.client, self.gpu, b"CREATE TABLE GPU.OTHER (ID NUMBER);", filename="other.sql", component="other")
        payload = {"project_id": self.gpu, "selection": "all", "build_mode": "incremental", "structural_only": True}
        job = self.client.post("/api/v1/jobs", json=payload, headers=self.headers).json()["id"]
        old = self.queue.claim("interrupted-worker")
        stop = Event()
        fetched = []

        def interrupt(root, row, *args, **kwargs):
            fetched.append(row["id"])
            if len(fetched) == 2:
                stop.set()
                raise ValueError("FIXTURE_INTERRUPTED")
            return _acquire(root, row, *args, **kwargs)

        with patch("apps.management.pipeline._acquire", interrupt):
            worker_build(self.queue, self.root, old, stop)
        with transaction(self.db) as db:
            db.execute("UPDATE job SET lease_expires_at='2000-01-01T00:00:00+00:00' WHERE id=?", (job,))
        self.assertIsNone(self.queue.claim("expiry-checker"))
        self.assertEqual(self.client.post(f"/api/v1/jobs/{job}/resume", headers=self.headers).status_code, 202)
        with patch("apps.management.pipeline._acquire", wraps=_acquire) as acquire:
            self.assertTrue(run_once(self.queue, "new-worker", lambda lease, cancelled: worker_build(self.queue, self.root, lease, cancelled)))
        self.assertEqual([call.args[1]["id"] for call in acquire.call_args_list], fetched[1:])
        with transaction(self.db) as db:
            attempts = db.execute("SELECT attempt_count FROM task WHERE job_id=? AND task_key='acquire'", (job,)).fetchone()[0]
        self.assertEqual(attempts, 2)
        ready = self.client.get(f"/api/v1/jobs/{job}", headers=self.headers).json()
        self.assertEqual(ready["status"], "SUCCEEDED")
        self.assertEqual(ready["incremental"]["parsed_files"], 2)
