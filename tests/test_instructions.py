import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from apps.management.models import LiteLLM
from apps.management.pipeline import worker_build
from apps.management.queue import Queue
from apps.management.registry import transaction
from apps.management.worker import run_once
from packages.contracts import parse_json
from packages.contracts.sqlite_schema import create_database
from tests.test_t13 import ORIGIN, analysis_fixture_reply, fixture, upload_source


class InstructionTests(unittest.TestCase):
    def test_revision_restore_scope_and_frozen_worker_input(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {
            "LOCALAPPDATA": directory, "CORTEX_BUILD_MODEL_REVISION": "instructions-fixture",
        }):
            root = Path(directory)
            db = root / "management.sqlite"
            create_database(db, "management")
            app, gpu, sky = fixture(db, root)
            headers = {"Authorization": "Bearer local-test-both", "Origin": ORIGIN}
            denied = {"Authorization": "Bearer local-test-gpu", "Origin": ORIGIN}
            endpoint = "/api/v1/settings/instructions/project"
            first = "Kesin kanıtı FIRST-FIXTURE kısa adıyla an."
            second = "Kesin kanıtı SECOND-FIXTURE kısa adıyla an."
            messages = []

            def provider(request):
                body = parse_json(request.content)
                if "messages" in body:
                    messages.append(body["messages"][0]["content"])
                return analysis_fixture_reply(request)

            def gateway(_profile):
                return LiteLLM(base="https://fixture.invalid/v1", origin="https://fixture.invalid",
                               key="synthetic-key", transport=httpx.MockTransport(provider))

            with TestClient(app) as client:
                assert client.get(endpoint, headers=denied, params={"project_id": gpu}).status_code == 403
                assert client.get(endpoint, headers=headers, params={"project_id": "missing"}).status_code == 403
                for project, body in ((gpu, first), (sky, "SKY-FIXTURE")):
                    response = client.put(endpoint, headers=headers, params={"project_id": project},
                                          json={"expected_revision": 0, "text": body})
                    assert response.status_code == 200
                source = upload_source(client, gpu)
                job = client.post("/api/v1/jobs", headers=headers, json={
                    "project_id": gpu, "source_ids": [source["id"]], "build_mode": "full",
                }).json()["id"]
                params = {"project_id": gpu}
                newer = client.put(endpoint, headers=headers, params=params, json={"expected_revision": 1, "text": second})
                assert newer.json()["revision"] == 2 and first not in newer.text
                assert client.put(endpoint, headers=headers, params=params,
                                  json={"expected_revision": 1, "text": second}).status_code == 409
                assert client.get(endpoint, headers=headers, params=params | {"revision": 1}).json()["text"] == first
                with patch("apps.management.pipeline.from_environment", gateway):
                    queue = Queue(db)
                    assert run_once(queue, "fixture", lambda lease, stop: worker_build(queue, root, lease, stop))
                assert client.get("/api/v1/jobs/" + job, headers=headers).json()["status"] == "SUCCEEDED"
                assert messages and all("FIRST-FIXTURE" in value and "SECOND-FIXTURE" not in value
                                        and "SKY-FIXTURE" not in value for value in messages)
                with transaction(db) as connection:
                    record = connection.execute(
                        "SELECT checkpoint_json FROM task WHERE job_id=? AND task_key='build-policy'", (job,)
                    ).fetchone()[0]
                    assert first not in record and "project" in parse_json(record)["instruction_versions"]
                restored = client.put(endpoint, headers=headers, params=params, json={"expected_revision": 2, "restore": 1})
                assert restored.json()["revision"] == 3 and restored.json()["text"] == first
                assert client.put(endpoint, headers=headers, params=params, json={
                    "expected_revision": 3, "text": "Kaynağı https://fixture.invalid yolundan al.",
                }).status_code == 422

                def invalid(request):
                    return httpx.Response(200, json={"choices": [{"message": {"content": '{"status":"APPROVED"}'}}],
                                                    "usage": {"prompt_tokens": 100, "completion_tokens": 8}})

                probe_client = LiteLLM(base="https://fixture.invalid/v1", origin="https://fixture.invalid",
                                       key="synthetic-key", transport=httpx.MockTransport(invalid))
                with patch("apps.management.instructions.from_environment", return_value=probe_client) as called:
                    result = client.post(endpoint + "/test", headers=headers, params=params)
                assert result.status_code == 200 and result.json()["status"] == "FAIL"
                assert result.json()["calls"] == 1
                called.assert_called_once_with("management")
