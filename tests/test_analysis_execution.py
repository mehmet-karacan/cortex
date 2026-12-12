import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier, Event, Lock

import httpx

from apps.management.build_models import PROMPT, BuildModels, BuildPolicy, ModelTask
from apps.management.models import QWEN, Budget, LiteLLM, ModelFault, request_limits
from apps.management.pipeline import _save_object
from apps.management.queue import Queue
from apps.management.registry import new_project, transaction
from packages.compiler.ingest import digest
from packages.compiler.model import canonical, identity
from packages.contracts.sqlite_schema import create_database


def response(request, **usage):
    return httpx.Response(200, json={"result": request, "usage": {"prompt_tokens": 1, "completion_tokens": 1} | usage})


class AnalysisExecutionTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        path = self.root / "management.sqlite"
        create_database(path, "management")
        self.clock = datetime(2026, 12, 12, tzinfo=UTC)
        self.queue = Queue(path, lambda: self.clock)
        with transaction(path) as db:
            self.project = new_project(db, "gpu", "GPU", "fixture", {"gpu"})
            db.execute("INSERT INTO source_snapshot VALUES (?,?,?,?,'unverified',NULL,?,?)",
                       ("fixture", self.project, "0" * 64, "1" * 64, "fixture", self.queue._time()))
        self.job = self.queue.enqueue(self.project, "fixture", "fixture", {"gpu"})
        self.lease = self.queue.claim("fixture-worker")
        self.policy = BuildPolicy.from_settings({"maximum_nano_usd": 100_000_000, "maximum_requests": 15,
                                                 "revision": "fixture"})

    def build(self, provider, *, lease=None, policy=None, stopped=None):
        gateway = LiteLLM(base="https://mock.invalid/v1", origin="https://mock.invalid", key="synthetic",
                          transport=httpx.MockTransport(provider))
        self.addCleanup(gateway.__exit__, None, None, None)
        return BuildModels(self.queue, self.root, lease or self.lease, stopped or Event(), gateway, policy or self.policy,
                           "fixture", self.project, _save_object, reuse_cache=True)

    def spec(self, name):
        return ModelTask(f"spec-{name}", "analysis", QWEN, "completion",
                         {"max_tokens": 12, "messages": [{"role": "user", "content": str(name)}]},
                         lambda body: body["result"], "analysis-fixture-v1", {"id": name})

    def rows(self, query):
        with transaction(self.queue.path) as db:
            return [tuple(row) for row in db.execute(query)]

    def resume(self):
        self.clock += timedelta(seconds=61)
        self.assertIsNone(self.queue.claim("queue-fixture"))
        self.queue.transition(self.job, "fixture", {"gpu"}, "resume")
        return self.queue.claim("resume-fixture")

    def test_parallel_specialists_are_bounded_and_ordered(self):
        started = Barrier(2, timeout=4)
        mutex = Lock()
        active = peak = 0

        def provider(request):
            nonlocal peak, active
            index = int(json.loads(request.content)["messages"][0]["content"])
            with mutex:
                active += 1
                peak = max(peak, active)
            try:
                if index < 2:
                    started.wait()
                    count, = self.rows("SELECT count(*) FROM model_call WHERE status='STARTED'")[0]
                    self.assertGreaterEqual(count, 1)
                return response(index)
            finally:
                with mutex:
                    active -= 1

        models = self.build(provider)
        work = [self.spec(n) for n in range(6)]
        models.plan_tasks(work)
        self.assertEqual(self.rows("SELECT status,count(*) FROM task GROUP BY status"), [("PENDING", 6)])
        self.assertEqual(list(models.run_specialists(work, models.execute_task)), list(range(6)))
        self.assertEqual(peak, 2)
        self.assertEqual(self.rows("SELECT status,count(*) FROM task GROUP BY status"), [("SUCCEEDED", 6)])
        self.assertEqual(self.rows("SELECT status,count(*) FROM model_call GROUP BY status"), [("SUCCEEDED", 6)])
        self.assertEqual(self.rows("SELECT count(*) FROM job_event WHERE message_code='MODEL_TASKS_PLANNED'"), [(1,)])

    def test_budget_reservation_waits_then_reuses_only_released_budget(self):
        started, release = Event(), Event()
        guarded = Lock()
        requests = []

        def provider(request):
            with guarded:
                requests.append(request)
                first = len(requests) == 1
            if first:
                started.set()
                if not release.wait(4):
                    raise RuntimeError("FIXTURE_GATE_TIMEOUT")
            return response("ok")

        policy = replace(self.policy, budget=Budget(2048, 256, 1_670_000, 2))
        models = self.build(provider, policy=policy)
        work = [self.spec("a"), self.spec("b")]
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(lambda: list(models.run_specialists(work, models.execute_task)))
            try:
                self.assertTrue(started.wait(4))
                self.assertEqual(models.budget_remaining(), (1, 6_000))
                self.assertEqual(self.rows("SELECT count(*) FROM model_call WHERE status='STARTED'"), [(1,)])
            finally:
                release.set()
            self.assertEqual(result.result(4), ["ok", "ok"])
        extra = self.spec("c")
        with self.assertRaisesRegex(ModelFault, "BUDGET_EXCEEDED"):
            models.execute_task(extra)
        self.assertEqual(models.task_state(extra)["status"], "SKIPPED")
        self.assertEqual(len(requests), 2)

    def test_safe_429_retry_and_long_retry_after(self):
        requests = []

        def provider(request):
            requests.append(request)
            if len(requests) == 1:
                return httpx.Response(429, headers={"Retry-After": "0"})
            if len(requests) == 3:
                return httpx.Response(429, headers={"Retry-After": "120"})
            return response("retried")

        models = self.build(provider)
        self.assertEqual(models.execute_task(self.spec("retry")), "retried")
        for marker in ("long", "cooldown"):
            with self.assertRaisesRegex(ModelFault, "MODEL_RATE_LIMITED"):
                models.execute_task(self.spec(marker))
        self.assertEqual(len(requests), 3)
        self.assertEqual(self.rows("SELECT attempt_no,status,error_code FROM model_call ORDER BY rowid"),
                         [(1, "FAILED", "MODEL_RATE_LIMITED"), (2, "SUCCEEDED", None),
                          (1, "FAILED", "MODEL_RATE_LIMITED")])

    def test_resume_reuses_success_and_does_not_replay_an_interrupted_call(self):
        requests = []

        class ProcessInterrupted(BaseException):
            pass

        def provider(request):
            requests.append(request)
            if len(requests) == 2:
                raise ProcessInterrupted
            return response("ok")

        models = self.build(provider)
        one, two = self.spec("done"), self.spec("interrupted")
        self.assertEqual(models.execute_task(one), "ok")
        with self.assertRaises(ProcessInterrupted):
            models.execute_task(two)
        self.assertEqual(self.rows("SELECT status FROM model_call ORDER BY rowid"), [("SUCCEEDED",), ("STARTED",)])
        models = self.build(provider, lease=self.resume())
        self.assertEqual(models.execute_task(one), "ok")
        self.assertEqual(models.task_state(two)["status"], "FAILED")
        with self.assertRaisesRegex(ModelFault, "MODEL_CHECKPOINT_OUTCOME_UNKNOWN"):
            models.execute_task(two)
        self.assertEqual(len(requests), 2)
        self.assertEqual(models.task_state(two)["reason"], "MODEL_CHECKPOINT_OUTCOME_UNKNOWN")
        self.assertEqual(self.rows("SELECT status FROM model_call ORDER BY rowid"),
                         [("SUCCEEDED",), ("OUTCOME_UNKNOWN",)])

    def test_cancelled_worker_keeps_usage_but_cannot_publish(self):
        def provider(_request):
            self.queue.transition(self.job, "fixture", {"gpu"}, "cancel")
            return response("cancelled")

        models = self.build(provider)
        with self.assertRaisesRegex(ModelFault, "MODEL_CANCELLED"):
            models.execute_task(self.spec("cancelled"))
        self.queue.finish(self.lease, False)
        self.assertEqual(self.rows("SELECT status,output_ref FROM task"), [("CANCELLED", None)])
        self.assertEqual(self.rows("SELECT status,input_tokens FROM model_call"), [("SUCCEEDED", 1)])

    def test_worker_losing_lease_cannot_publish_after_resume(self):
        new_leases = []

        def provider(_request):
            new_leases.append(self.resume())
            return response("late")

        spec = self.spec("fenced")
        with self.assertRaisesRegex(RuntimeError, "LEASE_LOST"):
            self.build(provider).execute_task(spec)
        self.assertEqual(self.rows("SELECT output_ref FROM task"), [(None,)])
        with self.assertRaisesRegex(ModelFault, "MODEL_CHECKPOINT_OUTCOME_UNKNOWN"):
            self.build(lambda _: self.fail("paid replay"), lease=new_leases[0]).execute_task(spec)

    def test_known_invalid_reply_is_terminal_and_checkpoint_inputs_are_verified(self):
        models = self.build(lambda _: httpx.Response(200, json={"usage": {"prompt_tokens": 7, "completion_tokens": 1}}))
        spec = self.spec("invalid")
        for _ in range(2):
            with self.assertRaisesRegex(ModelFault, "MODEL_RESPONSE_INVALID"):
                models.execute_task(spec)
        self.assertEqual(self.rows("SELECT status,input_tokens FROM model_call"), [("FAILED", 7)])
        for changed in (replace(spec, input_identity="other"), replace(spec, prompt_version="v2")):
            with self.assertRaisesRegex(ModelFault, "MODEL_CHECKPOINT_MISMATCH"):
                models.execute_task(changed)

    def test_legacy_successful_checkpoint_remains_readable(self):
        models = self.build(lambda _: self.fail("paid replay"))
        spec = replace(self.spec("legacy"), prompt_version=PROMPT, input_identity=None)
        blob = canonical("legacy").encode()
        checksum = digest(blob)
        _save_object(models.directory, checksum, blob)
        fingerprint = identity("fixture", PROMPT, spec.key, models.fingerprint(spec.alias), spec.data,
                               vars(models.policy.budget))
        with transaction(self.queue.path) as db:
            db.execute("INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint,output_ref) "
                       "VALUES ('legacy',?,?,?,'SUCCEEDED',?,?)", (self.job, spec.key, spec.role, fingerprint, checksum))
        self.assertEqual(models.execute_task(spec), "legacy")

    def test_duplicate_live_task_cannot_reserve_another_call(self):
        started, release = Event(), Event()

        def provider(_request):
            started.set()
            if not release.wait(4):
                raise RuntimeError("FIXTURE_GATE_TIMEOUT")
            return response("ok")

        models = self.build(provider)
        spec = self.spec("one-owner")
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(models.execute_task, spec)
            try:
                self.assertTrue(started.wait(4))
                with self.assertRaisesRegex(ModelFault, "MODEL_TASK_ALREADY_RUNNING"):
                    models.execute_task(spec)
            finally:
                release.set()
            self.assertEqual(result.result(4), "ok")
        self.assertEqual(self.rows("SELECT count(*) FROM model_call"), [(1,)])

    def test_adaptive_reservation_remains_charged_when_response_is_unknown(self):
        base = self.spec("adaptive")
        data = base.data | {"messages": [{"role": "user", "content": '"' * 5000}]}
        limits = request_limits(QWEN, "completion", data)
        spec = replace(base, data=data, limits=limits)
        price = limits.reservation(QWEN)
        self.assertGreater(len(json.dumps(data).encode()), 8192)
        self.assertLess(limits.input_tokens, 8192)
        policy = replace(self.policy, budget=replace(self.policy.budget, nano_usd=price * 2 - 1))
        calls = []

        def provider(request):
            calls.append(request.url.path)
            raise httpx.ReadTimeout("fixture")

        models = self.build(provider, policy=policy)
        with self.assertRaisesRegex(ModelFault, "MODEL_TRANSPORT_UNKNOWN"):
            models.execute_task(spec)
        self.assertEqual(models.budget_remaining()[1], price - 1)
        with self.assertRaisesRegex(ModelFault, "BUDGET_EXCEEDED"):
            models.execute_task(replace(spec, key="other-adaptive"))
        self.assertEqual(len(calls), 1)

    def test_configurable_worker_limit_is_validated(self):
        settings = self.policy.as_settings()
        self.assertEqual(BuildPolicy.from_settings(settings | {"analysis_workers": 1}).analysis_workers, 1)
        self.assertEqual(BuildPolicy.from_settings(settings | {"analysis_workers": "8"}).analysis_workers, 8)
        for invalid in (0, 9, True, "x"):
            with self.assertRaisesRegex(ModelFault, "BUILD_MODEL_POLICY_INVALID"):
                BuildPolicy.from_settings(settings | {"analysis_workers": invalid})
