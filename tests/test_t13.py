import json
import os
import tempfile
import unittest
from threading import Event, Thread
from contextlib import ExitStack, closing
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi import Request
from fastapi.testclient import TestClient

from apps.management.api import Principal, create_app
from apps.management.deployment import Deployment
from apps.management.pipeline import worker_build
from apps.management.source_checks import poll_sources
from apps.management.models import DEEPSEEK, EMBEDDING, QWEN, LiteLLM
from apps.management.queue import Queue
from apps.management.registry import new_project, transaction
from apps.management.worker import run_once
from packages.compiler.embedding import BUILD_BATCH_SIZE
from packages.contracts import parse_json, read_manifest
from packages.contracts.sqlite_schema import create_database
from packages.knowledge import open_package


BROWSER_PORT = int(os.environ.get("CORTEX_UI_TEST_PORT", "8765"))
ORIGIN = f"http://127.0.0.1:{BROWSER_PORT}"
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
            return Principal("sentetik-kullanıcı", SCOPES | {"settings:manage"}, frozenset({"gpu", "sky", "sandbox"}))
        if token == "local-test-aggregate-restricted":
            return Principal("sentetik-kullanıcı", SCOPES - {"catalog:source.read"}, frozenset({"gpu"}))
        if token == "local-test-project-reader":
            return Principal("sentetik-okuyucu", SCOPES - {"project:manage"}, frozenset({"gpu"}))
        if token == "local-test-job-only":
            return Principal("sentetik-kullanıcı", frozenset({"job:read"}), frozenset({"gpu"}))
        return None
    return create_app(path, root, auth, origin=ORIGIN, assets=assets), gpu, sky


def upload_source(client, gpu, ddl=b"CREATE TABLE GPU.DEMO (ID NUMBER);", *, filename="ddl.sql",
                  kind="ddl_export", component="db"):
    headers = {"origin": ORIGIN, "authorization": "Bearer local-test-gpu"}
    imported = client.post("/api/v1/imports", data={"project_id": gpu, "kind": kind}, files={
        "file": (filename, ddl, "text/plain")
    }, headers=headers)
    assert imported.status_code == 202, imported.text
    created = client.post("/api/v1/sources", json={
        "project_id": gpu, "source_key": Path(filename).stem, "component_id": component, "kind": kind,
        "subpath": ".", "auto_build": False, "required_for_publish": True,
        "input_handle": imported.json()["input_handle"],
    }, headers=headers)
    assert created.status_code == 201, created.text
    return created.json()


def closing_context(enabled, gateway):
    stack = ExitStack()
    if enabled:
        for name in ("pipeline", "model_catalog", "instructions"):
            stack.enter_context(patch(f"apps.management.{name}.from_environment", gateway))
    return stack


def analysis_fixture_reply(request, on_call=None, mutate=None):
    payload = parse_json(request.content)
    if request.url.path.endswith("/embeddings"):
        if on_call:
            on_call("vectorize", payload["model"], payload)
        vector = [1.0] + [0.0] * 1023
        return httpx.Response(200, json={
            "data": [{"index": index, "embedding": vector} for index in range(len(payload["input"]))],
            "usage": {"prompt_tokens": 20},
        })
    instruction = payload["messages"][0]["content"]
    inputs = parse_json(payload["messages"][1]["content"])
    compact = '"context_id"' in instruction
    if "observations" in instruction:
        role = "discovery"
        result = {"observations": [{"source": row["key"], "role": "processing"} for row in inputs]}
    elif "reviews" in instruction:
        role = "verification"
        result = {"reviews": [{"claim_id": claim["claim_id"], "decision": "SUPPORTED",
                                "evidence_ids": list(claim["evidence"]) if compact else
                                [proof["id"] for proof in claim["evidence"]]}
                               for claim in inputs["claims"]]}
        if compact:
            result["context_id"] = inputs["context_id"]
    else:
        role = "synthesis" if "findings" in inputs else "analysis"
        batch = inputs["batch"]
        result = {"claims": [], "unresolved": []}
        scope_summary = {"module": "Tanımlar modül içinde birlikte kullanılır.",
                         "component": "Bileşen ilgili tanımları bir araya getirir.",
                         "project": "Proje bilgisi kaynak tanımlarından oluşur.",
                         "selected_scope": "Seçili kaynaklarda ilişkili tanımlar bulunur."}
        summary = scope_summary.get(inputs.get("scope"), "Bu birim kaynakta tanımlanır.")
        if compact:
            result["context_id"] = batch["id"]
        for unit in batch["units"]:
            proof = unit["evidence_ids"][0]
            result["claims"].append({
                "unit_id": unit["id"], "anchor_id": unit["entities"][0], "kind": "summary",
                "summary": summary, "detail": None, "target_id": None, "relation_kind": None,
                "evidence": [proof] if compact else [{"id": proof, "source_hash": batch["evidence"][proof]["source_hash"]}],
            })
    if on_call:
        on_call(role, payload["model"], inputs)
    if mutate:
        mutate(role, inputs, result)
    return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
        "role": "assistant", "content": json.dumps(result, ensure_ascii=False),
    }}], "usage": {"prompt_tokens": 30, "completion_tokens": 15}})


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

    def test_incremental_noop_and_updated_package_match_clean_reference(self):
        one = upload_source(self.client, self.gpu, b"CREATE TABLE GPU.DELTA (OLD_KEY NUMBER);")
        upload_source(self.client, self.gpu, b"CREATE TABLE GPU.STABLE (ID NUMBER);", filename="stable.sql", component="stable")
        queue = Queue(self.db)

        def run(mode):
            request = self.client.post("/api/v1/jobs", headers=self.headers, json={
                "project_id": self.gpu, "selection": "all", "build_mode": mode, "structural_only": True,
            })
            self.assertEqual(request.status_code, 202, request.text)
            job = request.json()["id"]
            self.assertTrue(run_once(queue, "incremental-fixture", lambda lease, stop: worker_build(queue, self.root, lease, stop)))
            row = self.client.get(f"/api/v1/jobs/{job}", headers=self.headers).json()
            self.assertEqual(row["status"], "SUCCEEDED")
            self.assertEqual(self.client.get(f"/api/v1/jobs/{job}/model-calls", headers=self.headers).json()["items"], [])
            return row

        first = run("reuse_validated_cache")
        noop = run("incremental")
        self.assertEqual(noop["incremental"]["status"], "NO_CHANGE")
        self.assertEqual(noop["incremental"]["previous_job"], first["id"])
        self.assertIsNone(noop["package_id"])
        receipt = self.client.post("/api/v1/imports", headers=self.headers,
                                   data={"project_id": self.gpu, "kind": "ddl_export"},
                                   files={"file": ("ddl.sql", b"CREATE TABLE GPU.DELTA (NEW_KEY NUMBER);", "text/plain")})
        self.assertEqual(receipt.status_code, 202)
        edit = self.client.put(f"/api/v1/sources/{one['id']}", headers=self.headers | {"If-Match": "1"}, json={
            "project_id": self.gpu, "kind": "ddl_export", "subpath": ".", "auto_build": False,
            "required_for_publish": True, "input_handle": receipt.json()["input_handle"],
        })
        self.assertEqual(edit.status_code, 200, edit.text)
        update, clean = run("incremental"), run("full")
        compare = update["incremental"]
        self.assertEqual((compare["status"], compare["added"], compare["removed"]), ("CHANGED", 1, 1))
        self.assertEqual((compare["parsed_files"], compare["reused_parses"]), (1, 1))

        def content(row):
            _, db = open_package(self.root / "packages" / row["package_id"], "gpu")
            with closing(db):
                return {table: db.execute(f"SELECT * FROM {table} ORDER BY 1,2").fetchall()
                        for table in ("entity", "relation", "evidence", "visibility_policy", "chunk_context", "chunk_fts")}

        self.assertEqual(content(update), content(clean))
        self.assertNotIn("OLD_KEY", repr(content(update)["entity"]))
        self.assertIn("OLD_KEY", repr(content(first)["entity"]))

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
        rows = queue.replay(job, {"gpu"})
        self.assertEqual([entry["message_code"] for entry in rows if entry["event_type"] == "progress" and entry["message_code"] != "BUILD_PHASE"], [
            "SOURCE_STARTED", "SOURCE_READY", "SNAPSHOT_READY", "PARSE_STARTED", "RESOLUTION_STARTED", "INDEX_STARTED",
            "VALIDATION_STARTED", "PACKAGE_READY",
        ])
        self.assertEqual([(row["phase"], row["phase_status"]) for row in rows if row["message_code"] == "BUILD_PHASE"], [
            ("snapshot", "RUNNING"), ("snapshot", "SUCCEEDED"), ("parse", "RUNNING"), ("parse", "SUCCEEDED"),
            ("discovery", "SKIPPED"), ("analysis", "SKIPPED"), ("synthesis", "SKIPPED"), ("verification", "SKIPPED"),
            ("vectorize", "SKIPPED"), ("package", "RUNNING"), ("package", "SUCCEEDED"),
        ])
        pipeline = self.client.get("/api/v1/jobs/" + job, headers=self.headers).json()["pipeline"]
        self.assertEqual([(row["phase"], row["status"]) for row in pipeline],
                         [(phase, "SUCCEEDED" if phase in {"parse", "snapshot", "package"} else "SKIPPED")
                          for phase in ("snapshot", "parse", "discovery", "analysis", "synthesis", "verification", "vectorize", "package")])
        self.assertEqual(next(row["file_count"] for row in rows if row["message_code"] == "SOURCE_READY"), 1)
        self.assertNotIn("ddl.sql", event.text)
        self.assertEqual(self.client.get(f"/api/v1/jobs/{job}/model-calls", headers=self.headers).json()["items"], [])
        for suffix in ("", "/model-calls"):
            cross_project = self.client.get(f"/api/v1/jobs/{job}{suffix}", params={"project_id": self.sky},
                                            headers={"authorization": "Bearer local-test-both"})
            self.assertEqual(cross_project.status_code, 403)
        packages = self.client.get("/api/v1/packages", params={"project_id": self.gpu}, headers=self.headers).json()
        package = packages["items"][0]
        m = read_manifest(self.root / "packages" / package["package_id"] / "manifest.json")
        self.assertFalse(m["compatibility"]["activation_allowed"])
        self.assertEqual(m["artifacts"]["sbom"]["path"], "sbom.json")
        overview_route = "/api/v1/catalog/overview"
        summary = self.client.get(overview_route, params={"project_id": self.gpu}, headers=self.headers).json()
        self.assertEqual((summary["data_status"], summary["active_available"]), ("candidate", False))
        self.assertEqual(sum(row["count"] for row in summary["kinds"]), 2)
        self.assertEqual([(row["kind"], row["count"]) for row in summary["links"]], [("contains", 1)])
        self.assertEqual((summary["sources"][0]["inspected_count"], summary["sources"][0]["parsed_files"]), (1, 1))
        self.assertGreater(summary["readiness"]["visible_chunks"], 0)
        self.assertIsNone(summary["readiness"]["candidate_summaries"])
        self.assertIsNone(summary["readiness"]["reviewed_claims"])
        self.assertIsNone(summary["readiness"]["vector_chunks"])
        self.assertFalse(summary["readiness"]["embedding_applied"])
        self.assertFalse(summary["readiness"]["model_applied"])
        self.assertEqual(self.client.get(overview_route, params={"project_id": self.sky}, headers=self.headers).status_code, 403)
        restricted_headers = {"authorization": "Bearer local-test-aggregate-restricted"}
        restricted = self.client.get(overview_route, params={"project_id": self.gpu}, headers=restricted_headers).json()
        self.assertEqual((restricted["sources"], restricted["kinds"], restricted["links"]), ([], [], []))
        self.assertEqual(restricted["readiness"],
                         dict(candidate_summaries=None, reviewed_claims=None, vector_chunks=None, visible_chunks=0,
                              embedding_applied=None))
        rows = self.client.get("/api/v1/catalog", params={"project_id": self.gpu, "component": "db", "kind": "table"},
                               headers=self.headers).json()["items"]
        self.assertEqual([row["qualified_name"] for row in rows], ["GPU.DEMO"])
        relation_route = "/api/v1/catalog/relations"
        relation_params = {"project_id": self.gpu, "entity_id": rows[0]["entity_id"]}
        graph = self.client.get(relation_route, params=relation_params, headers=self.headers).json()
        self.assertEqual([(link["origin"], link["target"]) for link in graph["items"]], [("GPU.DEMO", "GPU.DEMO.ID")])
        edge = graph["items"][0]
        self.assertEqual(edge["origin_id"], rows[0]["entity_id"])
        self.assertEqual({node["id"]: node["kind"] for node in graph["nodes"]},
                         {edge["origin_id"]: "table", edge["target_id"]: "column"})
        evidence = self.client.get("/api/v1/catalog/evidence", params={
            "project_id": self.gpu, "ids": ",".join(edge["evidence_ids"]),
        }, headers=self.headers).json()["items"]
        self.assertEqual([(proof["relative_path"], proof["line_start"]) for proof in evidence], [("ddl.sql", 1)])
        hidden_graph = self.client.get(relation_route, params=relation_params, headers=restricted_headers).json()
        self.assertEqual((hidden_graph["items"], hidden_graph["nodes"]), ([], []))

    def test_permission_and_if_match(self):
        self.assertEqual(self.client.get("/api/v1/projects").status_code, 401)
        self.assertEqual(self.client.get("/api/v1/sources", params={"project_id": self.sky}, headers=self.headers).status_code, 403)
        response = self.client.put("/api/v1/projects/" + self.gpu, json={"code": "gpu", "display_name": "Yeni Ad"},
                                   headers=self.headers | {"If-Match": "0"})
        self.assertEqual(response.status_code, 409)
        response = self.client.put("/api/v1/projects/" + self.gpu, json={"code": "gpu", "display_name": "Yeni Ad"},
                                   headers=self.headers | {"If-Match": "1", "Origin": "https://another.test"})
        self.assertEqual(response.status_code, 403)

    def test_publication_rechecks_scope_after_receipt_lookup(self):
        source = upload_source(self.client, self.gpu)
        response = self.client.post("/api/v1/jobs", headers=self.headers, json={
            "project_id": self.gpu, "source_ids": [source["id"]], "build_mode": "full",
        })
        self.assertEqual(response.status_code, 202)
        queue = Queue(self.db)
        run_once(queue, "fixture-worker", lambda lease, stop: worker_build(queue, self.root, lease, stop))
        with transaction(self.db) as db:
            package = db.execute("SELECT package_id FROM build_artifact").fetchone()[0]
            db.execute("UPDATE build_artifact SET status='APPROVED' WHERE package_id=?", (package,))
        target = self.root / "synthetic-deployment"
        deployment = Deployment(self.db, self.root, environment="local-test", receipt_key=None,
                                targets={"gpu": (target, "synthetic-app")})

        def receipt(*_):
            upload_source(self.client, self.gpu, b"CREATE TABLE GPU.NEW_SCOPE (ID NUMBER);", filename="new-scope.sql")
            return b'{"fixture":true}'

        principal = Principal("fixture", frozenset({"package:publish"}), frozenset({"gpu"}))
        body = dict(package_id=package, environment_key="local-test", application_release_id="synthetic-app",
                    deployment_manifest_handle="synthetic-receipt", expected_active_package_id=None)
        with (patch("apps.management.deployment.read_bounded", side_effect=receipt),
              patch("apps.management.deployment.activate") as activate):
            with self.assertRaisesRegex(ValueError, "DEPLOYMENT_FAILED"):
                deployment.publish(principal, body)
            activate.assert_not_called()

    def test_normal_derle_freezes_one_profile_and_ignores_legacy_budgets(self):
        policy = {"CORTEX_BUILD_MODEL_MAX_NANO_USD": "1", "CORTEX_BUILD_MODEL_MAX_ATTEMPTS": "1",
                  "CORTEX_BUILD_MODEL_REVISION": "fixture-v1"}
        columns = ",".join(f"C{index} NUMBER" for index in range(60))
        source = upload_source(self.client, self.gpu, f"CREATE TABLE GPU.DEMO({columns});".encode())
        with patch.dict("os.environ", policy):
            build = self.client.post("/api/v1/jobs", headers=self.headers, json={
                "project_id": self.gpu, "source_ids": [source["id"]], "build_mode": "full",
            })
        self.assertEqual(build.status_code, 202, build.text)
        job = build.json()["id"]
        calls = []

        def respond(request):
            return analysis_fixture_reply(request, lambda role, model, _inputs: calls.append((role, model)))

        profile = LiteLLM(base="https://example.test", origin="https://example.test", key="synthetic",
                          transport=httpx.MockTransport(respond))
        with patch("apps.management.pipeline.from_environment", return_value=profile) as connect:
            self.assertTrue(run_once(Queue(self.db), "fixture-worker", lambda lease, stop: worker_build(Queue(self.db), self.root, lease, stop)))
        connect.assert_called_once_with("management")
        self.assertGreater(len(calls), 12)
        usage = self.client.get(f"/api/v1/jobs/{job}/model-calls", headers=self.headers, params={"limit": 100}).json()["items"]
        self.assertEqual(len(usage), len(calls))
        self.assertEqual({row["task_role"] for row in usage}, {"discovery", "analysis", "synthesis", "verification", "vectorize"})
        self.assertTrue(all(row["usage_status"] == "MEASURED" and row["cost_nano_usd"] > 0 for row in usage))
        rows = self.client.get("/api/v1/packages", headers=self.headers, params={"project_id": self.gpu}).json()["items"]
        manifest, database = open_package(self.root / "packages" / rows[0]["package_id"], "gpu")
        with closing(database):
            counts = {status: count for status, count in database.execute(
                "SELECT verification_status,count(*) FROM chunk GROUP BY verification_status"
            )}
            vectors = database.execute("SELECT count(*) FROM chunk_vector").fetchone()[0]
            self.assertEqual(counts["VERIFIED"], 61)
            self.assertGreaterEqual(counts["CANDIDATE"], 2)
            self.assertEqual(vectors, sum(counts.values()))
        self.assertTrue(manifest["provenance"]["model_profile"]["embedding"]["enabled"])
        overview = self.client.get("/api/v1/catalog/overview", headers=self.headers,
                                   params={"project_id": self.gpu, "job_id": job}).json()
        self.assertEqual(overview["readiness"]["vector_chunks"], vectors)
        self.assertEqual(overview["readiness"]["visible_chunks"], vectors)
        with patch.dict("os.environ", policy):
            cached = self.client.post("/api/v1/jobs", headers=self.headers, json={
                "project_id": self.gpu, "source_ids": [source["id"]], "build_mode": "reuse_validated_cache",
            }).json()["id"]
        profile = LiteLLM(base="https://example.test", origin="https://example.test", key="synthetic",
                          transport=httpx.MockTransport(respond))
        with patch.dict("os.environ", policy), \
                patch("apps.management.pipeline.from_environment", return_value=profile):
            queue = Queue(self.db)
            self.assertTrue(run_once(queue, "fixture-worker", lambda lease, stop: worker_build(queue, self.root, lease, stop)))
        events, cursor = [], 0
        while page := queue.replay(cached, {"gpu"}, cursor=cursor):
            events.extend(page)
            cursor = page[-1]["id"]
        vector_events = [row for row in events if row["message_code"] == "VECTOR_CACHE_REUSED"]
        self.assertGreaterEqual(len(vector_events), 13)
        self.assertEqual(len(vector_events), (vectors + BUILD_BATCH_SIZE - 1) // BUILD_BATCH_SIZE)
        cached_usage = self.client.get(f"/api/v1/jobs/{cached}/model-calls", headers=self.headers,
                                       params={"limit": 100}).json()["items"]
        self.assertEqual(cached_usage, [])
        self.assertTrue(any(row["message_code"] == "MODEL_CACHE_REUSED" for row in events))

    def test_source_changes_poll_once_and_keep_old_package_snapshot(self):
        first = upload_source(self.client, self.gpu)
        initial = {"project_id": self.gpu, "kind": "ddl_export", "subpath": ".", "auto_build": True,
                   "required_for_publish": True, "input_handle": first["input_handle"]}
        route = f"/api/v1/sources/{first['id']}"
        headers = self.headers | {"If-Match": "1"}
        edit = self.client.put(route, headers=headers, json=initial)
        self.assertEqual(edit.status_code, 200, edit.text)
        queue = Queue(self.db)
        jobs = lambda: self.client.get("/api/v1/jobs", headers=self.headers, params={"project_id": self.gpu}).json()["items"]
        for _ in range(2):
            poll_sources(queue, self.root)
        self.assertEqual(jobs(), [])
        build = {"project_id": self.gpu, "build_mode": "reuse_validated_cache", "selection": "all"}
        self.assertEqual(self.client.post("/api/v1/jobs", headers=self.headers, json=build).status_code, 202)
        run_once(queue, "fixture-worker", lambda lease, stop: worker_build(queue, self.root, lease, stop))
        poll_sources(Queue(self.db), self.root)
        self.assertEqual(len(jobs()), 1)
        response = self.client.post("/api/v1/imports", headers=self.headers,
                                    data={"project_id": self.gpu, "kind": "ddl_export"},
                                    files={"file": ("renamed.sql", b"CREATE TABLE GPU.REPLACED(ID NUMBER);", "text/plain")})
        self.assertEqual(response.status_code, 202)
        changed = self.client.put(route, headers=self.headers | {"If-Match": "2"},
                                  json=initial | {"input_handle": response.json()["input_handle"]})
        self.assertEqual(changed.status_code, 200)
        checked = self.client.post(route + "/check", headers=self.headers, params={"project_id": self.gpu})
        self.assertEqual(checked.json()["status"], "CHANGED")
        self.assertTrue(self.client.get("/api/v1/catalog/overview", headers=self.headers,
                                        params={"project_id": self.gpu}).json()["sources_changed"])
        for _ in range(2):
            poll_sources(Queue(self.db), self.root)
        self.assertEqual(len(jobs()), 1)
        self.assertEqual(self.client.post("/api/v1/jobs", headers=self.headers, json=build).status_code, 202)
        run_once(queue, "fixture-worker", lambda lease, stop: worker_build(queue, self.root, lease, stop))
        self.assertEqual(len(jobs()), 2)
        answer = self.client.get("/api/v1/catalog", headers=self.headers, params={"project_id": self.gpu}).json()
        self.assertEqual({row["qualified_name"] for row in answer["items"]}, {"GPU.REPLACED", "GPU.REPLACED.ID"})
        self.assertFalse(answer["sources_changed"])
        packages = self.client.get("/api/v1/packages", headers=self.headers, params={"project_id": self.gpu}).json()["items"]
        latest = max(packages, key=lambda row: row["created_at"])
        diff = self.client.get(f"/api/v1/packages/{latest['package_id']}/difference", headers=self.headers).json()
        self.assertTrue(diff["available"])
        self.assertEqual((diff["added"], diff["updated"], diff["removed"]), (2, 0, 2))
        trend = self.client.get("/api/v1/build-metrics", headers=self.headers, params={"project_id": self.gpu}).json()["items"]
        self.assertEqual(len(trend), 2)
        self.assertTrue(all(row["duration_ms"] >= 0 and row["cost_nano_usd"] is None for row in trend))
        removed = self.client.delete(route, headers=self.headers | {"If-Match": "3"}, params={"project_id": self.gpu})
        self.assertEqual(removed.status_code, 200, removed.text)
        self.assertEqual(self.client.get("/api/v1/sources", headers=self.headers,
                                         params={"project_id": self.gpu}).json()["items"], [])
        with transaction(self.db) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM source_snapshot_item").fetchone()[0], 2)

    def test_source_name_and_internal_identifiers_are_derived(self):
        def receipt(filename):
            response = self.client.post("/api/v1/imports", headers=self.headers,
                data={"project_id": self.gpu, "kind": "ddl_export"},
                files={"file": (filename, b"CREATE TABLE GPU.SIMPLE(ID NUMBER);", "text/plain")})
            self.assertEqual(response.status_code, 202)
            return response.json()["input_handle"]

        body = {"project_id": self.gpu, "kind": "ddl_export", "subpath": ".",
                "auto_build": False, "required_for_publish": True, "input_handle": receipt("Örnek.sql")}
        response = self.client.post("/api/v1/sources", headers=self.headers, json=body)
        self.assertEqual(response.status_code, 201, response.text)
        source = response.json()
        self.assertEqual((source["source_name"], source["component_id"]), ("Örnek.sql", "db"))
        self.assertRegex(source["source_key"], r"^kaynak-[0-9a-f]{32}$")
        response = self.client.put(f"/api/v1/sources/{source['id']}", headers=self.headers | {"If-Match": "1"},
                                   json=body | {"input_handle": receipt("Yeni.sql")})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["source_key"], source["source_key"])
        self.assertEqual(response.json()["source_name"], "Yeni.sql")

        connection = self.client.post("/api/v1/connections", headers=self.headers, json={
            "project_id": self.gpu, "label": "Yerel Bitbucket", "server_profile": "kurum-bitbucket",
            "authentication": "user_token",
        })
        self.assertEqual(connection.status_code, 201, connection.text)
        git = self.client.post("/api/v1/sources", headers=self.headers, json={
            "project_id": self.gpu, "kind": "git", "repository_ref": "GPU/gpu-fusion", "subpath": "partner-ui/src",
            "connection_profile_id": connection.json()["id"], "auto_build": False, "required_for_publish": True,
        })
        self.assertEqual(git.status_code, 201, git.text)
        self.assertEqual((git.json()["source_name"], git.json()["component_id"]), ("GPU/gpu-fusion", "partner-ui"))

    def test_embedding_preview_uses_management_only_and_does_not_publish(self):
        calls = []

        def connect(profile):
            def respond(request):
                from packages.contracts import parse_json
                payload = parse_json(request.content)
                self.assertEqual(payload["model"], "Embedding-IT")
                self.assertEqual(request.url.path, "/embeddings")
                calls.append((profile, len(payload["input"])))
                rows = []
                for index, value in enumerate(payload["input"]):
                    axis = 0 if "Fatura" in value or "Ödenen" in value else 1
                    vector = [0.0] * 1024
                    vector[axis] = 1.0
                    rows.append({"index": index, "embedding": vector})
                return httpx.Response(200, json={"data": rows, "usage": {"prompt_tokens": 20}})

            return LiteLLM(base="https://example.test", origin="https://example.test", key="synthetic",
                           transport=httpx.MockTransport(respond))

        start = f"/api/v1/projects/{self.gpu}/embedding-preview"
        self.assertEqual(self.client.post(f"/api/v1/projects/{self.sky}/embedding-preview", headers=self.headers).status_code, 403)
        headers = self.headers | {"idempotency-key": "synthetic-preview"}
        queued = self.client.post(start, headers=headers)
        self.assertEqual(queued.status_code, 202)
        job = queued.json()["id"]
        self.assertEqual(self.client.post(start, headers=headers).json()["id"], job)
        queue = Queue(self.db)
        with patch("apps.management.embedding_preview.from_environment", side_effect=connect):
            run_once(queue, "fixture-worker", lambda lease, stop: worker_build(queue, self.root, lease, stop))
        self.assertEqual(calls, [("management", 4), ("management", 2)])
        result = self.client.get(f"/api/v1/jobs/{job}/embedding-preview", headers=headers).json()["result"]
        self.assertEqual((result["dimensions"], result["indexed_count"], result["lexical"]), (1024, 3, []))
        self.assertTrue(result["matches"][0]["label"].startswith("Fatura"))
        usage = self.client.get(f"/api/v1/jobs/{job}/model-calls", headers=headers).json()["items"]
        self.assertEqual([(row["call_profile"], row["input_tokens"]) for row in usage], [("Yönetim", 20), ("Yönetim", 20)])
        packages = self.client.get("/api/v1/packages", headers=headers, params={"project_id": self.gpu}).json()
        self.assertEqual(packages["items"], [])


def seed_real_browser(client, projects, project_root, odi_path, queue, workspace):
    from tests.revision_pilot import SOURCES, archive_checkout

    headers = {"Origin": ORIGIN, "Authorization": "Bearer local-test-both"}
    for code, project in projects.items():
        source_ids = []

        def add(kind, component, archive, name):
            imported = client.post("/api/v1/imports", headers=headers, data={"project_id": project, "kind": kind},
                                   files={"file": (name, archive)})
            if imported.status_code != 202:
                raise ValueError("BROWSER_PROJECT_IMPORT_FAILED")
            created = client.post("/api/v1/sources", headers=headers, json={
                "project_id": project, "component_id": component, "kind": kind, "subpath": ".",
                "input_handle": imported.json()["input_handle"], "auto_build": False, "required_for_publish": True,
            })
            if created.status_code != 201:
                raise ValueError("BROWSER_PROJECT_SOURCE_FAILED")
            source_ids.append(created.json()["id"])

        for repo, component, kind, paths, suffixes in SOURCES[code]:
            archive, _ = archive_checkout(project_root / repo, paths, suffixes)
            with archive:
                add(kind, component, archive, component + ".zip")
        if code == "gpu" and odi_path:
            with odi_path.open("rb") as archive:
                add("odi_export", "odi", archive, "odi.xml")
        with patch("apps.management.pipeline.new_policy", return_value=None):
            job = client.post("/api/v1/jobs", headers=headers,
                              json={"project_id": project, "source_ids": source_ids, "build_mode": "full"})
        if job.status_code != 202:
            raise ValueError("BROWSER_PROJECT_JOB_FAILED")
        run_once(queue, "browser-seed", lambda lease, stop: worker_build(queue, workspace, lease, stop))
        ready = client.get(f"/api/v1/jobs/{job.json()['id']}", headers=headers)
        if ready.status_code != 200 or ready.json()["status"] != "SUCCEEDED":
            raise ValueError("BROWSER_PROJECT_PACKAGE_FAILED")


if __name__ == "__main__":
    import uvicorn
    with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as source_root:
        root = Path(directory)
        db = root / "management.sqlite"
        isolated_secrets = root / "profile"
        isolated_secrets.mkdir()
        if not os.getenv("CORTEX_UI_USE_EXISTING_GATEWAY"):
            os.environ["LOCALAPPDATA"] = str(isolated_secrets)
            os.environ["XDG_CONFIG_HOME"] = str(isolated_secrets)
            for variable in tuple(os.environ):
                if variable.startswith(("LITELLM_", "BITBUCKET_", "CORTEX_BUILD_")):
                    os.environ.pop(variable)
            os.environ["PI_LITELLM_ALLOWED_ORIGIN"] = "https://gateway.example.test"
            os.environ["PI_GIT_ALLOWED_ORIGIN"] = "https://bitbucket.example.test"
        local_folder = Path(source_root) / "folder-source"
        local_folder.mkdir()
        (local_folder / "sample.sql").write_text("CREATE TABLE GPU.FOLDER_SOURCE(ID NUMBER);", encoding="utf-8")
        os.environ["CORTEX_LOCAL_SOURCE_ROOTS_GPU"] = source_root
        create_database(db, "management")
        application, gpu, sky = fixture(db, root, assets=Path("ui/dist"))
        queue, stop = Queue(db), Event()
        analysis_fixture = os.getenv("CORTEX_UI_ANALYSIS_FIXTURE") == "1"
        specialist_fixture = os.getenv("CORTEX_UI_SPECIALIST_FIXTURE") == "1"
        with TestClient(application) as local:
            if project_root := os.getenv("CORTEX_UI_REAL_PROJECTS"):
                odi_path = os.getenv("CORTEX_UI_REAL_ODI")
                seed_real_browser(local, {"gpu": gpu, "sky": sky}, Path(project_root), Path(odi_path) if odi_path else None,
                                  queue, root)
                if source := os.getenv("CORTEX_UI_REAL_SMALL_SQL"):
                    import subprocess
                    repo, revision, member = source.split("|", 2)
                    content = subprocess.check_output(["git", "-C", repo, "show", f"{revision}:{member}"])
                    (local_folder / "sample.sql").write_bytes(content)
            else:
                upload_source(local, gpu)
                if analysis_fixture:
                    upload_source(local, gpu, b"CREATE TABLE GPU.OPEN_ITEM (ID NUMBER);", filename="open.sql")
                if specialist_fixture:
                    upload_source(local, gpu, b"CREATE VIEW GPU.DEMO_VIEW AS SELECT 1 AS ID FROM DUAL;", filename="view.sql")

        @application.get("/__browser_test__/folder")
        def browser_test_folder(request: Request):
            if request.headers.get("authorization") != "Bearer local-test-both":
                return {}
            return {"path": str(local_folder)}
        application.router.routes.insert(0, application.router.routes.pop())

        def worker():
            while not stop.wait(0.25):
                run_once(queue, "fixture-worker", lambda lease, cancelled: worker_build(queue, root, lease, cancelled))

        def gateway(*_args):
            def respond(request):
                aliases = (DEEPSEEK, QWEN, EMBEDDING)
                if request.url.path.endswith("/models"):
                    return httpx.Response(200, json={"data": [{"id": alias} for alias in aliases]})
                if request.url.path.endswith("/model/info"):
                    return httpx.Response(200, json={"data": [{"model_name": alias, "model_info": {
                        "mode": "embedding" if alias == EMBEDDING else "chat",
                        "max_input_tokens": 262144, "max_output_tokens": 8192, "output_vector_size": 1024,
                        "supported_openai_params": ["reasoning_effort"], "supported_reasoning_efforts": ["medium"],
                    }} for alias in aliases]})
                body = parse_json(request.content)
                if "Sentetik Cortex kontrolüdür." in body.get("messages", [{}])[0].get("content", ""):
                    data = {"evidence": ["sentetik-kanıt"], "status": "SUPPORTED"}
                    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(data)}}]})
                def mutate(role, inputs, result):
                    if role == "analysis" and any(row["path"].endswith("open.sql")
                                                  for row in inputs["batch"]["evidence"].values()):
                        if "context_id" in result:
                            result["claims"][0]["evidence"] = ["yabanci-kanıt"]
                        else:
                            result["claims"][0]["evidence"][0]["id"] = "yabanci-kanıt"
                return analysis_fixture_reply(request, mutate=mutate)
            return LiteLLM(base="https://gateway.example.test", origin="https://gateway.example.test",
                           key="fixture-only", transport=httpx.MockTransport(respond))

        if analysis_fixture:
            os.environ.update(CORTEX_BUILD_MODEL_MAX_NANO_USD="100000000", CORTEX_BUILD_MODEL_MAX_ATTEMPTS="16",
                              CORTEX_BUILD_MODEL_REVISION="browser-fixture")
        with closing_context(analysis_fixture or specialist_fixture, gateway) as stack:
            if os.getenv("CORTEX_UI_ORACLE_FIXTURE") == "1":
                from tests.test_oracle_metadata import OracleFixture
                stack.enter_context(OracleFixture().patch())
            thread = Thread(target=worker, daemon=True)
            thread.start()
            try:
                uvicorn.run(application, host="127.0.0.1", port=BROWSER_PORT, access_log=False, proxy_headers=False)
            finally:
                stop.set()
                thread.join()
