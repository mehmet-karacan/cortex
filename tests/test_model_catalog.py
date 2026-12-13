import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from apps.management.model_catalog import migrate_model_catalog
from apps.management.models import DEEPSEEK, EMBEDDING, QWEN, LiteLLM
from apps.management.pipeline import worker_build
from apps.management.queue import Queue
from apps.management.registry import now, transaction
from apps.management.worker import run_once
from packages.contracts import parse_json
from packages.contracts.sqlite_schema import create_database
from tests.test_t13 import ORIGIN, analysis_fixture_reply, fixture, upload_source


def exercise_catalog_assignment():
    managed = "provider/fixture-chat"
    blocked = "provider/GLM-5.3-Flash-IT"
    aliases = [managed, blocked, DEEPSEEK, QWEN, EMBEDDING]
    requests = []
    info = True

    def transport(request):
        requests.append(request)
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": alias} for alias in aliases]})
        if request.url.path.endswith("/model/info"):
            if not info:
                return httpx.Response(403)
            rows = [{"model_name": alias,
                     "model_info": {"mode": "embedding" if alias == EMBEDDING else "chat",
                                    "max_input_tokens": 262144, "max_output_tokens": 8192,
                                    "output_vector_size": 1024 if alias == EMBEDDING else None,
                                    "supported_openai_params": ["reasoning_effort"] if alias == managed else [],
                                    "supported_reasoning_efforts": ["medium"]},
                     "litellm_params": {"api_key": "synthetic-filtered-field"}}
                    for alias in aliases]
            return httpx.Response(200, json={"data": rows})
        return analysis_fixture_reply(request)

    def gateway(_profile):
        return LiteLLM(base="https://fixture.invalid/v1", origin="https://fixture.invalid", key="synthetic",
                       transport=httpx.MockTransport(transport))

    with TemporaryDirectory() as directory, patch.dict(os.environ, {"LOCALAPPDATA": directory}):
        root = Path(directory)
        path = root / "management.sqlite"
        create_database(path, "management")
        app, gpu, _ = fixture(path, root)
        headers = {"Authorization": "Bearer local-test-both", "Origin": ORIGIN}
        with TestClient(app) as client, patch("apps.management.model_catalog.from_environment", gateway):
            base = "/api/v1/settings/models"
            edit = base + "/roles/specialist:oracle"
            assert client.get(base, headers={"Authorization": "Bearer local-test-gpu"}).status_code == 403
            source = upload_source(client, gpu, b"CREATE TABLE GPU.DEMO (ID NUMBER); "
                                   b"CREATE VIEW GPU.DEMO_VIEW AS SELECT ID FROM GPU.DEMO;")
            jobs = {"project_id": gpu, "source_ids": [source["id"]], "build_mode": "reuse_validated_cache"}
            catalog = client.post(base + "/refresh", headers=headers)
            assert catalog.status_code == 200
            assert len(requests) == 2
            assert "synthetic-filtered-field" not in catalog.text and "litellm_params" not in catalog.text
            assert client.put(edit, headers=headers, json={"alias": blocked}).status_code == 422
            assert client.put(edit, headers=headers, json={"alias": managed, "effort": "high"}).status_code == 422
            assert client.put(edit, headers=headers, json={"alias": managed, "effort": "medium"}).status_code == 200
            custom = base + "/specialists"
            first = {"name": "Tablo İnceleme Uzmanı", "technology": "oracle", "enabled": True,
                     "object_kind": "table", "alias": managed, "effort": "medium", "expected_revision": 0}
            second = {"name": "Görünüm İnceleme Uzmanı", "technology": "oracle", "enabled": True,
                      "object_kind": "view", "alias": DEEPSEEK, "expected_revision": 0}
            assert client.post(custom, headers={"Authorization": "Bearer local-test-gpu", "Origin": ORIGIN},
                               json=first).status_code == 403
            assert client.post(custom, headers=headers, json=first | {"technology": "unknown"}).status_code == 422
            first_result = client.post(custom, headers=headers, json=first)
            assert first_result.status_code == 201, first_result.text
            profile = next(p for p in first_result.json()["specialist_profiles"] if p["name"] == first["name"])
            key = profile["key"]
            assert client.post(custom, headers=headers, json=first | {"name": "Çakışan Uzman"}).status_code == 409
            second_result = client.post(custom, headers=headers, json=second)
            assert second_result.status_code == 201, second_result.text
            view = next(p for p in second_result.json()["specialist_profiles"] if p["name"] == second["name"])
            line = "Tablo anlaşılırlık eki."
            template = "/api/v1/settings/instructions/"
            assert client.put(template + key, headers=headers, json={"expected_revision": 0, "text": line}).status_code == 200
            default = client.get(template + "common", headers=headers).json()["text"]
            build = client.post("/api/v1/jobs", headers=headers, json=jobs)
            assert build.status_code == 202, build.text
            job = build.json()["id"]
            build_before_edit = client.get("/api/v1/jobs/" + job, headers=headers).json()
            assert build_before_edit["status"] == "QUEUED"
            disabled = client.put(custom + "/" + view["key"], headers=headers, json=second | {
                "expected_revision": view["revision"], "enabled": False,
            })
            assert disabled.status_code == 200, disabled.text
            assert client.put(custom + "/" + view["key"], headers=headers, json=second).status_code == 409
            assert client.put(template + key, headers=headers, json={"expected_revision": 1, "text": "Sonraki talimat."}).status_code == 200
            oracle = next(p for p in disabled.json()["specialist_profiles"] if p["key"] == "oracle")
            disabled_oracle = client.put(custom + "/oracle", headers=headers, json={
                "name": oracle["name"], "technology": "oracle", "enabled": False,
                "expected_revision": oracle["revision"],
            })
            assert disabled_oracle.status_code == 200, disabled_oracle.text
            newer = client.post("/api/v1/jobs", headers=headers, json=jobs)
            assert newer.status_code == 202 and newer.json()["id"] != job, newer.text
            later = newer.json()["id"]
            aliases.remove(managed)
            assert client.post(base + "/refresh", headers=headers).status_code == 200
            rejected = client.post("/api/v1/jobs", headers=headers, json=jobs)
            assert rejected.status_code == 422
            assert rejected.json()["error"]["code"] == "MODEL_ASSIGNMENT_UNAVAILABLE"
            info = False
            unavailable = client.post(base + "/refresh", headers=headers).json()
            assert unavailable["metadata_status"] == "UNAVAILABLE"
            assert {row["status"] for row in unavailable["models"]} == {"LISTED", "BLOCKED"}
            with patch("apps.management.pipeline.from_environment", gateway):
                queue = Queue(path)
                assert run_once(queue, "test-worker", lambda lease, stop: worker_build(queue, root, lease, stop))
            result = client.get("/api/v1/jobs/" + job, headers=headers).json()
            assert result["status"] == "SUCCEEDED", result
            with transaction(path) as db:
                saved = parse_json(db.execute(
                    "SELECT checkpoint_json FROM task WHERE job_id=? AND task_key='build-policy'", (job,)
                ).fetchone()[0])
                assert saved["unlimited"] and saved["maximum_requests"] is None
            completions = [parse_json(request.content) for request in requests if request.method == "POST"]
            specialist = [body for body in completions if body["model"] == managed]
            assert specialist and all(body["reasoning_effort"] == "medium" for body in specialist)
            assert any(line in body["messages"][0]["content"] and default in body["messages"][0]["content"]
                       for body in specialist)
            assert all("Sonraki talimat." not in body["messages"][0]["content"] for body in specialist)
            with transaction(path) as db:
                rows = db.execute("SELECT json_extract(checkpoint_json,'$.specialist_key') FROM task "
                                  "WHERE job_id=? AND kind='analysis' AND status='SUCCEEDED'", (job,)).fetchall()
                assert {row[0] for row in rows} == {key, view["key"]}
            snapshot = client.get("/api/v1/jobs/" + job + "/analysis", headers=headers).json()["plan"]["specialist_units"]
            assert snapshot[key]["planned"] > 0 and snapshot[view["key"]]["planned"] > 0
            calls = client.get("/api/v1/jobs/" + job + "/model-calls", headers=headers).json()["items"]
            assert len(calls) == len(completions)
            assert all(call["usage_status"] == "MEASURED" and call["cost_status"] == "UNKNOWN"
                       and call["cost_nano_usd"] is None for call in calls)
            request_count = len(requests)
            with patch("apps.management.pipeline.from_environment", gateway):
                assert run_once(queue, "test-worker", lambda lease, stop: worker_build(queue, root, lease, stop))
            after = client.get("/api/v1/jobs/" + later + "/analysis", headers=headers).json()
            assert after["status"] == "SUCCEEDED"
            assert after["plan"]["specialist_units"]["specialist"]["planned"] > 0
            assert view["key"] not in after["plan"]["specialist_units"]
            new_requests = [parse_json(request.content) for request in requests[request_count:] if request.method == "POST"]
            assert any(body["model"] == managed and "Sonraki talimat." in body["messages"][0]["content"]
                       for body in new_requests)
            with transaction(path) as db:
                fingerprints = db.execute("SELECT input_fingerprint,job_id FROM task WHERE kind='analysis' "
                                          "AND job_id IN (?,?)", (job, later)).fetchall()
                assert {row[0] for row in fingerprints if row[1] == job}.isdisjoint(
                       {row[0] for row in fingerprints if row[1] == later})


class ModelCatalogTests(unittest.TestCase):
    def test_catalog_assignment_drives_normal_worker_and_preserves_missing_cost(self):
        exercise_catalog_assignment()

    def test_migration_preserves_existing_assignment_and_is_idempotent(self):
        from apps.management import instructions, specialist_profiles

        with TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "management.sqlite"
            create_database(path, "management")
            migrate_model_catalog(path)
            with transaction(path) as db:
                db.execute("INSERT INTO managed_model_role VALUES(?,?,?,?,?)",
                           ("specialist:oracle", DEEPSEEK, "medium", now(), "fixture"))
            app, _, _ = fixture(path, root)
            headers = {"Authorization": "Bearer local-test-both", "Origin": ORIGIN}
            with TestClient(app) as client:
                data = client.get("/api/v1/settings/models", headers=headers).json()
                profile = next(item for item in data["specialist_profiles"] if item["key"] == "oracle")
                self.assertEqual((profile["revision"], profile["alias"], profile["effort"]), (1, DEEPSEEK, "medium"))
                self.assertEqual(data["roles"]["specialist:oracle"], {"alias": DEEPSEEK, "effort": "medium"})
            specialist_profiles.migrate(path)
            instructions.migrate_defaults(path)
            with transaction(path) as db:
                self.assertEqual(db.execute("SELECT count(*) FROM specialist_profile_revision").fetchone()[0], 4)
                self.assertEqual(db.execute("SELECT count(*) FROM instruction_revision WHERE revision=0").fetchone()[0],
                                 len(instructions.DEFAULTS) - 1)
