import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from apps.management.models import DEEPSEEK, EMBEDDING, QWEN, LiteLLM
from apps.management.pipeline import worker_build
from apps.management.queue import Queue
from apps.management.registry import transaction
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
            source = upload_source(client, gpu)
            jobs = {"project_id": gpu, "source_ids": [source["id"]], "build_mode": "reuse_validated_cache"}
            catalog = client.post(base + "/refresh", headers=headers)
            assert catalog.status_code == 200
            assert len(requests) == 2
            assert "synthetic-filtered-field" not in catalog.text and "litellm_params" not in catalog.text
            assert client.put(edit, headers=headers, json={"alias": blocked}).status_code == 422
            assert client.put(edit, headers=headers, json={"alias": managed, "effort": "high"}).status_code == 422
            assert client.put(edit, headers=headers, json={"alias": managed, "effort": "medium"}).status_code == 200
            build = client.post("/api/v1/jobs", headers=headers, json=jobs)
            assert build.status_code == 202, build.text
            job = build.json()["id"]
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
            calls = client.get("/api/v1/jobs/" + job + "/model-calls", headers=headers).json()["items"]
            assert len(calls) == len(completions)
            assert all(call["usage_status"] == "MEASURED" and call["cost_status"] == "UNKNOWN"
                       and call["cost_nano_usd"] is None for call in calls)


class ModelCatalogTests(unittest.TestCase):
    def test_catalog_assignment_drives_normal_worker_and_preserves_missing_cost(self):
        exercise_catalog_assignment()
