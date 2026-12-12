import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

import httpx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from apps.management.api import Principal, create_app
from apps.management.deployment import Deployment
from apps.management.models import Budget, DEEPSEEK, LiteLLM, ModelFault, measured_call
from apps.management.pipeline import worker_build
from apps.management.queue import Queue
from apps.management.registry import new_project, now, transaction
from apps.management.worker import run_once
from packages.compiler.model import canonical
from packages.contracts import read_contract, read_manifest
from packages.contracts.sqlite_schema import create_database
from packages.knowledge import file_digest
from tests.test_t13 import ORIGIN, SCOPES, upload_source


class AcceptanceTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.database = self.root / "management.sqlite"
        create_database(self.database, "management")
        with transaction(self.database) as db:
            self.project = new_project(db, "gpu", "GPU", "fixture", {"gpu"})

    def test_attempt_ledger_preserves_unknown_usage_and_retry_cost(self):
        queue = Queue(self.database)
        with transaction(queue.path) as db:
            db.execute("INSERT INTO source_snapshot VALUES (?,?,?,?,'unverified',NULL,?,?)",
                       ("fixture", self.project, "0"*64, "1"*64, "pilot", now()))
        job = queue.enqueue(self.project, "fixture", "pilot", {"gpu"})
        lease = queue.claim("model-worker")
        task = str(uuid4())
        with transaction(queue.path) as db:
            db.execute("INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint) "
                       "VALUES (?,?,'model','completion','RUNNING','fixture')", (task, job))
        requests = []
        def provider(request):
            requests.append(request)
            if len(requests) == 1:
                raise httpx.ReadTimeout("raw provider message")
            return httpx.Response(200, json={"usage": {"prompt_tokens": 110, "completion_tokens": 10}})
        args = (queue, lease, task)
        with LiteLLM(base="https://mock.invalid/v1", origin="https://mock.invalid", key="synthetic",
                     transport=httpx.MockTransport(provider)) as client:
            kwargs = (client, DEEPSEEK, "completion", {"max_tokens": 16, "messages": []},
                      "synthetic-deployment", Budget(256, 16, 1_000_000, 2))
            with self.assertRaisesRegex(ModelFault, "MODEL_TRANSPORT_UNKNOWN"):
                measured_call(*args, *kwargs)
            measured_call(*args, *kwargs)
            with self.assertRaisesRegex(ModelFault, "BUDGET_EXCEEDED"):
                measured_call(*args, *kwargs)
        with transaction(queue.path) as db:
            rows = db.execute("SELECT * FROM model_call ORDER BY attempt_no").fetchall()
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["status"], "OUTCOME_UNKNOWN")
            self.assertIsNone(rows[0]["input_tokens"])
            self.assertIsNone(rows[0]["cost_nano_usd"])
            self.assertEqual(rows[1]["retry_of"], rows[0]["id"])
            self.assertEqual(rows[1]["cost_nano_usd"], 45000)
            self.assertEqual(rows[1]["usage_status"], "MEASURED")
        self.assertEqual(len(requests), 2)

    def test_approved_local_deployment_and_isolated_mcp(self):
        key = Ed25519PrivateKey.generate()
        public = key.public_key()
        self.root.joinpath("receipt.pem").write_bytes(public.public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
        profile = Deployment(self.database, self.root, environment="local-test", receipt_key=public,
                             targets={"gpu": (self.root / "runtime", "local-app")})
        principal = Principal("fixture", SCOPES | {"package:approve", "package:publish"}, frozenset({"gpu"}))
        application = create_app(self.database, self.root,
                                 lambda token: principal if token == "local-test-gpu" else None,
                                 origin=ORIGIN, deployment=profile)
        contract = read_contract("yonetim-api.openapi.json")
        for path, operations in contract["paths"].items():
            for method in operations:
                self.assertTrue(any(route.path == path and method.upper() in route.methods
                                    for route in application.routes if hasattr(route, "methods")))
        headers = {"origin": ORIGIN, "authorization": "Bearer local-test-gpu"}
        with TestClient(application) as client:
            source = upload_source(client, self.project)
            queued = client.post("/api/v1/jobs", headers=headers, json={
                "project_id": self.project, "source_ids": [source["id"]], "build_mode": "reuse_validated_cache",
            })
            self.assertEqual(queued.status_code, 202, queued.text)
            queue = Queue(self.database)
            run_once(queue, "pilot-worker", lambda lease, stop: worker_build(queue, self.root, lease, stop))
            candidates = client.get("/api/v1/packages", headers=headers, params={"project_id": self.project}).json()["items"]
            package = candidates[0]["package_id"]
            approval = client.post(f"/api/v1/packages/{package}/approve", headers=headers)
            self.assertEqual(approval.status_code, 200, approval.text)
            self.assertEqual(approval.json()["status"], "APPROVED")
            manifest_path = self.root / "packages" / package / "manifest.json"
            manifest = read_manifest(manifest_path)
            sources = {item["source_key"]: {field: item[field] for field in ("component_id", "revision", "content_sha256")}
                       for item in manifest["source_snapshot"]["items"]}
            payload = dict(project_id="gpu", environment="local-test", application_release_id="local-app",
                           candidate_sha256=file_digest(manifest_path), sources=sources)
            signature = key.sign(canonical(payload).encode()).hex()
            receipts = self.root / "deployment-receipts"
            receipts.mkdir()
            (receipts / "synthetic.json").write_text(canonical(dict(payload=payload, signature=signature)), encoding="utf-8")
            activation = client.post("/api/v1/activations", headers=headers, json={
                "package_id": package, "environment_key": "local-test", "application_release_id": "local-app",
                "deployment_manifest_handle": "synthetic", "expected_active_package_id": None,
            })
            self.assertEqual(activation.status_code, 202, activation.text)
            self.assertEqual(activation.json()["status"], "ACTIVATED")
            schema = contract["components"]["schemas"]["DeploymentRecord"]
            Draft202012Validator(schema).validate(activation.json())
        runtime = os.environ.get("CORTEX_PILOT_RUNTIME_PYTHON")
        if runtime:
            wire = subprocess.run([runtime, "-m", "tests.pilot_wire", str(self.root), package],
                                  capture_output=True, text=True, timeout=30, check=False)
            self.assertEqual(wire.returncode, 0, wire.stderr)
