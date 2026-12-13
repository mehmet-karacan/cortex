import json
import os
import ssl
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from apps.management.api import create_app
from apps.management.bitbucket import Bitbucket
from apps.management.build_models import BuildPolicy
from apps.management.models import BUILD_BUDGET_CEILING_NAMES, DEEPSEEK, EMBEDDING, QWEN, LiteLLM, from_environment
from apps.management.pipeline import worker_build
from apps.management.queue import Queue
from apps.management.registry import transaction
from apps.management.settings import MANAGED_NAMES, SECRET_NAMES, resolve, update_local_settings
from apps.management.worker import run_once
from packages.contracts.sqlite_schema import create_database
from tests.test_t13 import ORIGIN, analysis_fixture_reply, fixture, upload_source


class ConnectionSettingsTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        environment = patch.dict(os.environ)
        environment.start()
        self.addCleanup(environment.stop)
        for name in SECRET_NAMES | MANAGED_NAMES | BUILD_BUDGET_CEILING_NAMES | {"CORTEX_MODEL_PROFILE_PATH"}:
            os.environ.pop(name, None)
        os.environ["LOCALAPPDATA"] = str(self.root)
        self.config = self.root / "cortex" / ".env"
        self.db = self.root / "management.sqlite"
        create_database(self.db, "management")
        self.app, self.gpu, _ = fixture(self.db, self.root)
        self.client = TestClient(self.app, base_url=ORIGIN, client=("127.0.0.1", 60000))
        self.headers = {"origin": ORIGIN, "authorization": "Bearer local-test-both"}
        update_local_settings({"BITBUCKET_USERNAME": "sentetik-kullanici"})
        with self.config.open("a", encoding="utf-8") as config:
            config.write('# korunacak alanlar\nLITELLM_QUERY_API_KEY="synthetic-query-untouched"\n'
                         'PI_LITELLM_ALLOWED_ORIGIN="https://models.example.test"\n'
                         'PI_GIT_ALLOWED_ORIGIN="https://git.example.test"\nCUSTOM_FIELD="değer"\n')

    def read(self):
        response = self.client.get("/api/v1/settings/connections", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        return response.json()

    def save(self, kind, payload):
        response = self.client.put(f"/api/v1/settings/{kind}", headers=self.headers, json=payload)
        self.assertEqual(response.status_code, 200)
        return response.json()["status"]

    def test_writes_require_server_scope_peer_host_and_origin(self):
        body = {"base_url": "https://models.example.test", "secret": "synthetic-must-not-write"}
        for client, headers in (
            (self.client, self.headers | {"authorization": "Bearer local-test-gpu"}),
            (self.client, self.headers | {"origin": "http://127.0.0.1:80"}),
            (self.client, self.headers | {"host": "invalid.example.test"}),
            (TestClient(self.app, base_url=ORIGIN, client=("192.0.2.5", 60000)), self.headers | {"X-Forwarded-For": "127.0.0.1"}),
        ):
            response = client.put("/api/v1/settings/litellm", json=body, headers=headers)
            self.assertEqual(response.status_code, 403)
            self.assertNotIn(body["secret"], response.text)
        self.assertFalse(self.read()["litellm"]["credential_configured"])
        self.assertEqual(self.save("litellm", body | {"base_url": "https://other.example.test"}), "ORIGIN_REJECTED")
        self.assertEqual(self.save("litellm", body | {"base_url": ["invalid"]}), "ORIGIN_REJECTED")
        self.assertEqual(self.save("litellm", body | {"secret": "invalid\nPI_CA_BUNDLE=poison"}), "INPUT_INVALID")
        self.assertNotIn(body["secret"], self.config.read_text(encoding="utf-8"))

    def test_role_input_and_partial_policy_cannot_leave_an_invalid_saved_configuration(self):
        self.assertEqual(self.save("litellm", {"policy": {"synthesis": QWEN}}), "POLICY_REQUIRED")
        self.assertEqual(self.save("litellm", {"policy": {"synthesis": None}}), "ROLE_INVALID")
        self.assertEqual(self.save("litellm", {"policy": {"discovery": ""}}), "ROLE_INVALID")
        self.assertIsNone(BuildPolicy.environment())
        values = {"maximum_nano_usd": 50_000_000, "maximum_requests": 9, "revision": "ui-role-r1"}
        self.assertEqual(self.save("litellm", {"policy": values}), "SAVED")
        self.assertEqual(self.save("litellm", {"policy": {"synthesis": QWEN}}), "ROLE_INVALID")
        self.assertEqual(self.save("litellm", {"policy": {"synthesis": "unapproved-secret-looking-alias"}}), "ROLE_INVALID")
        self.assertEqual(BuildPolicy.environment().synthesis, DEEPSEEK)
        self.assertNotIn("unapproved-secret-looking-alias", self.config.read_text(encoding="utf-8"))

    def test_operator_budget_remains_separate_from_process_ceilings(self):
        defaults = self.read()["litellm"]
        self.assertEqual(defaults["budget_ceilings"], {"maximum_nano_usd": 1_000_000_000, "maximum_requests": 20_000})
        self.assertIsNone(defaults["policy"]["maximum_nano_usd"])
        requested = {"maximum_nano_usd": 48_000_000_000, "maximum_requests": 38_000, "revision": "ui-limit-r1"}
        self.assertEqual(self.save("litellm", {"policy": requested}), "BUDGET_CEILING_EXCEEDED")
        with patch.dict(os.environ, {"CORTEX_BUILD_CEILING_NANO_USD": "50000000000",
                                     "CORTEX_BUILD_CEILING_ATTEMPTS": "40000"}):
            self.assertIsNone(self.read()["litellm"]["policy"]["maximum_nano_usd"])
            self.assertEqual(self.save("litellm", {"policy": requested}), "SAVED")
            self.assertEqual(self.save("litellm", {"policy": {"maximum_requests": 40_001}}), "BUDGET_CEILING_EXCEEDED")
            self.assertEqual(self.save("litellm", {"budget_ceilings": {"maximum_requests": 41_000}}), "INPUT_INVALID")
            self.assertEqual(BuildPolicy.environment().budget.attempts, 38_000)
            self.assertEqual(self.read()["litellm"]["budget_ceilings"],
                             {"maximum_nano_usd": 50_000_000_000, "maximum_requests": 40_000})
        with patch.dict(os.environ, {"CORTEX_BUILD_CEILING_ATTEMPTS": "unbounded"}):
            current = self.read()["litellm"]
            self.assertIsNone(current["budget_ceilings"])
            self.assertEqual(current["policy_status"], "BUDGET_CEILINGS_INVALID")
        self.assertNotIn("CORTEX_BUILD_CEILING", self.config.read_text(encoding="utf-8"))

    def test_store_preserves_existing_data_and_process_overrides(self):
        secret = 'synthetic-management-"quoted"-\\-literal-${NOT_EXPANDED}'
        self.assertEqual(self.save("litellm", {"base_url": "https://models.example.test/v1", "secret": secret}), "SAVED")
        bitbucket_password = 'sentetik parola değer-"aktarım"'
        self.assertEqual(self.save("bitbucket", {"base_url": "https://git.example.test/bitbucket",
                                                 "authentication": "user_password", "secret": bitbucket_password}), "SAVED")
        self.assertEqual(resolve("env:LITELLM_API_KEY"), secret)
        self.assertEqual(resolve("env:BITBUCKET_PASSWORD"), bitbucket_password)
        self.assertEqual(resolve("env:LITELLM_QUERY_API_KEY"), "synthetic-query-untouched")
        settings = self.read()
        self.assertTrue(settings["local_write_available"])
        self.assertEqual(settings["litellm"]["policy_status"], "POLICY_REQUIRED")
        self.assertEqual(settings["bitbucket"]["username"], "sentetik-kullanici")
        self.assertNotIn("synthetic-management", json.dumps(settings))
        self.assertNotIn("synthetic-query", json.dumps(settings))
        self.assertNotIn("sentetik parola", json.dumps(settings))
        self.assertIn('CUSTOM_FIELD="değer"', self.config.read_text(encoding="utf-8"))
        with patch.dict(os.environ, {"LITELLM_API_KEY": "synthetic-override", "LITELLM_BASE_URL": "https://models.example.test"}):
            self.assertTrue(self.read()["litellm"]["credential_override"])
            self.assertIn("base_url", self.read()["litellm"]["override_fields"])
            self.assertEqual(self.save("litellm", {"secret": "synthetic-rejected"}), "PROCESS_OVERRIDE")
            self.assertEqual(resolve("env:LITELLM_API_KEY"), "synthetic-override")
        self.assertEqual(resolve("env:LITELLM_API_KEY"), secret)

    def test_connection_checks_use_saved_credentials_existing_allowlist_and_bounded_models(self):
        body = {"base_url": "https://models.example.test/v1", "secret": "synthetic-model-token",
                "policy": {"maximum_nano_usd": 10_000_000, "maximum_requests": 7, "revision": "ui-test-r1"}}
        self.assertEqual(self.save("litellm", body), "SAVED")
        self.assertEqual(self.save("bitbucket", {"base_url": "https://git.example.test", "secret": "synthetic-git-token"}), "SAVED")
        calls = []

        def respond_models(request):
            self.assertEqual(request.headers["authorization"], "Bearer synthetic-model-token")
            calls.append(request.url.path)
            if request.url.path == "/v1/models":
                return httpx.Response(200, json={"data": [{"id": alias} for alias in (DEEPSEEK, EMBEDDING, "unapproved-model")]})
            payload = json.loads(request.content)
            if request.url.path.endswith("/embeddings"):
                self.assertEqual(payload["model"], EMBEDDING)
                self.assertEqual(len(payload["input"]), 1)
                return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0] + [0.0] * 1023}]})
            self.assertEqual(payload["model"], DEEPSEEK)
            self.assertEqual(payload["max_tokens"], 64)
            return httpx.Response(200, json={"choices": [{"message": {"content": '{"status":"ok"}'}}]})

        def respond_bitbucket(request):
            self.assertEqual(request.headers["authorization"], "Bearer synthetic-git-token")
            self.assertEqual(request.url.path, "/rest/api/latest/projects")
            self.assertEqual(request.url.params["limit"], "1")
            return httpx.Response(200, json={"values": [{"key": "EXAMPLE"}]})

        with patch("apps.management.connection_settings.LiteLLM", side_effect=lambda **kw: LiteLLM(
            **kw, transport=httpx.MockTransport(respond_models))), patch("apps.management.connection_settings.Bitbucket",
                side_effect=lambda **kw: Bitbucket(**(kw | {"transport": httpx.MockTransport(respond_bitbucket)}))):
            lite = self.client.post("/api/v1/settings/litellm/test", headers=self.headers).json()
            bitbucket = self.client.post("/api/v1/settings/bitbucket/test", headers=self.headers).json()
            self.assertEqual(lite["checks"], {"completion": "PASS", "embedding": "PASS"})
            self.assertEqual(bitbucket["status"], "PASS")
            settings = self.read()
            self.assertEqual(settings["litellm"]["status"], "PASS")
            self.assertEqual(settings["bitbucket"]["status"], "PASS")
            listed = {model["alias"]: model["available"] for model in settings["litellm"]["models"]}
            self.assertEqual(listed, {DEEPSEEK: True, QWEN: False, EMBEDDING: True})
            self.assertEqual(self.save("litellm", {"policy": {"maximum_nano_usd": 1}}), "SAVED")
            self.assertEqual(self.read()["litellm"]["status"], "NOT_RUN")
            blocked = self.client.post("/api/v1/settings/litellm/test", headers=self.headers).json()
            self.assertEqual(blocked["status"], "BUDGET_EXCEEDED")
        self.assertEqual(calls, ["/v1/models", "/v1/chat/completions", "/v1/embeddings", "/v1/models"])

        def deny_bitbucket(request):
            return httpx.Response(403, text="underlying message with synthetic-secret-data")

        with patch("apps.management.connection_settings.Bitbucket", side_effect=lambda **kw: Bitbucket(
            **(kw | {"transport": httpx.MockTransport(deny_bitbucket)}))):
            response = self.client.post("/api/v1/settings/bitbucket/test", headers=self.headers)
            self.assertEqual(response.json()["status"], "AUTH_REJECTED")
            self.assertNotIn("synthetic-secret-data", response.text)

        def reject_certificate(request):
            raise httpx.ConnectError("synthetic-transport", request=request) from ssl.SSLCertVerificationError("synthetic-ca-detail")

        with patch("apps.management.connection_settings.Bitbucket", side_effect=lambda **kw: Bitbucket(
            **(kw | {"transport": httpx.MockTransport(reject_certificate)}))):
            response = self.client.post("/api/v1/settings/bitbucket/test", headers=self.headers)
            self.assertEqual(response.json()["status"], "TLS_FAILED")
            self.assertNotIn("synthetic-ca-detail", response.text)

    def test_worker_uses_saved_model_assignment_and_retains_nonsecret_snapshot(self):
        self.assertEqual(self.save("litellm", {"base_url": "https://models.example.test/v1", "secret": "synthetic-build-token",
            "policy": {"maximum_nano_usd": 50_000_000, "maximum_requests": 9, "revision": "ui-worker-r1",
                       "discovery": QWEN, "specialist": DEEPSEEK, "synthesis": QWEN, "verification": DEEPSEEK}}), "SAVED")
        policy = BuildPolicy.environment()
        self.assertEqual(policy.budget.attempts, 9)
        self.assertEqual(policy.revision, "ui-worker-r1")
        source = upload_source(self.client, self.gpu)
        job = self.client.post("/api/v1/jobs", headers=self.headers, json={
            "project_id": self.gpu, "source_ids": [source["id"]], "build_mode": "full",
        }).json()["id"]
        models = []

        def respond(request):
            self.assertEqual(request.headers["authorization"], "Bearer synthetic-build-token")
            return analysis_fixture_reply(request, lambda role, alias, _inputs: models.append((role, alias)))

        with patch("apps.management.pipeline.from_environment", side_effect=lambda profile: from_environment(
            profile, transport=httpx.MockTransport(respond))):
            queue = Queue(self.db)
            self.assertTrue(run_once(queue, "settings-test-worker", lambda lease, stop: worker_build(queue, self.root, lease, stop)))
        with transaction(self.db) as db:
            self.assertEqual(db.execute("SELECT status FROM job WHERE id=?", (job,)).fetchone()[0], "SUCCEEDED")
            checkpoint = db.execute("SELECT checkpoint_json FROM task WHERE job_id=? AND task_key='build-policy'", (job,)).fetchone()[0]
            saved = json.loads(checkpoint)
            expected = BuildPolicy.new_environment().as_settings()
            self.assertEqual({key: saved[key] for key in expected}, expected)
            self.assertIn("common", saved["instruction_versions"])
        self.assertEqual(models[:2], [("discovery", QWEN), ("analysis", DEEPSEEK)])
        self.assertEqual(set(models), {("discovery", QWEN), ("analysis", DEEPSEEK), ("synthesis", QWEN),
                                       ("verification", DEEPSEEK), ("vectorize", EMBEDDING)})
        self.assertLess(models.index(("synthesis", QWEN)), models.index(("verification", DEEPSEEK)))
        self.assertEqual(models[-1], ("vectorize", EMBEDDING))
        self.assertNotIn(b"synthetic-build-token", self.db.read_bytes())


if __name__ == "__main__":
    unittest.main()
