import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Barrier, Event, Lock
from unittest.mock import patch

import httpx

from apps.management.analysis_claims import REASONING_EXHAUSTED, _compact_output
from apps.management.build_models import PROMPT, BuildModels, BuildPolicy, ModelTask
from apps.management.models import BUILD_BUDGET_CEILING_NAMES, QWEN, Budget, LiteLLM, ModelFault, budget_usage_details, request_limits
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

    def test_prefetched_specialists_keep_working_behind_a_slow_result(self):
        third_started, first_started = Event(), Event()
        mutex = Lock()
        active = peak = 0

        def provider(request):
            nonlocal active, peak
            index = int(json.loads(request.content)["messages"][0]["content"])
            with mutex:
                active += 1
                peak = max(peak, active)
            try:
                if index == 0:
                    first_started.set()
                    self.assertTrue(third_started.wait(4))
                elif index == 2:
                    self.assertTrue(first_started.wait(4))
                    third_started.set()
                return response(index)
            finally:
                with mutex:
                    active -= 1

        models = self.build(provider)
        self.assertEqual(list(models.run_specialists((self.spec(n) for n in range(6)), models.execute_task,
                                                     prefetch=True)), list(range(6)))
        self.assertEqual(peak, 2)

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

    def test_transport_outage_stops_new_calls_and_resume_preserves_uncertain_attempts(self):
        def disconnected(_request):
            raise httpx.ReadError("fixture")

        models = self.build(disconnected)
        first, second, pending = (self.spec(name) for name in ("first", "second", "pending"))
        with patch("apps.management.build_models.TRANSPORT_COOLDOWN", 0):
            with self.assertRaisesRegex(ModelFault, "MODEL_TRANSPORT_UNKNOWN"):
                models.execute_task(first)
            with self.assertRaisesRegex(ModelFault, "MODEL_GATEWAY_UNAVAILABLE"):
                models.execute_task(second)
            with self.assertRaisesRegex(ModelFault, "MODEL_GATEWAY_UNAVAILABLE") as stopped:
                models.execute_task(pending)
        self.assertFalse(stopped.exception.unknown)
        self.assertEqual(self.rows("SELECT status FROM model_call ORDER BY rowid"),
                         [("OUTCOME_UNKNOWN",), ("OUTCOME_UNKNOWN",)])

        resumed = self.build(lambda _: response("recovered"), lease=self.resume())
        for spec in (first, second):
            with self.assertRaisesRegex(ModelFault, "MODEL_CHECKPOINT_OUTCOME_UNKNOWN"):
                resumed.execute_task(spec)
        self.assertEqual(resumed.execute_task(pending), "recovered")
        self.assertEqual(self.rows("SELECT status FROM model_call ORDER BY rowid"),
                         [("OUTCOME_UNKNOWN",), ("OUTCOME_UNKNOWN",), ("SUCCEEDED",)])

    def test_confirmed_response_resets_the_transport_failure_count(self):
        replies = iter((None, "first", None, "second"))

        def provider(_request):
            value = next(replies)
            if value is None:
                raise httpx.ReadError("fixture")
            return response(value)

        models = self.build(provider)
        with patch("apps.management.build_models.TRANSPORT_COOLDOWN", 0):
            for value in ("first", "second"):
                with self.assertRaisesRegex(ModelFault, "MODEL_TRANSPORT_UNKNOWN"):
                    models.execute_task(self.spec(value + "-uncertain"))
                self.assertEqual(models.execute_task(self.spec(value)), value)

    def test_overlapping_timeouts_do_not_stop_a_gateway_that_confirmed_other_calls(self):
        started, release = Barrier(3, timeout=4), Event()

        def provider(request):
            name = json.loads(request.content)["messages"][0]["content"]
            if name.startswith("slow"):
                started.wait()
                self.assertTrue(release.wait(4))
                raise httpx.ReadTimeout("fixture")
            return response(name)

        models = self.build(provider, policy=replace(self.policy, analysis_workers=3))
        with patch("apps.management.build_models.TRANSPORT_COOLDOWN", 0), ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(models.execute_task, self.spec(name)) for name in ("slow-a", "slow-b")]
            try:
                started.wait()
                self.assertEqual(models.execute_task(self.spec("responsive")), "responsive")
            finally:
                release.set()
            for future in futures:
                with self.assertRaisesRegex(ModelFault, "^MODEL_TRANSPORT_UNKNOWN$"):
                    future.result(4)
        self.assertEqual(models.execute_task(self.spec("next")), "next")
        self.assertEqual(self.rows("SELECT status,count(*) FROM model_call GROUP BY status ORDER BY status"),
                         [("OUTCOME_UNKNOWN", 2), ("SUCCEEDED", 2)])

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
        with transaction(self.queue.path) as db:
            totals = budget_usage_details(db, self.job, policy.budget)
        self.assertEqual(totals["measured_nano_usd"], 0)
        self.assertEqual(totals["reserved_nano_usd"], 0)
        self.assertEqual(totals["unresolved_nano_usd"], price)
        self.assertEqual(totals["unresolved_attempts"], 1)
        with self.assertRaisesRegex(ModelFault, "BUDGET_EXCEEDED"):
            models.execute_task(replace(spec, key="other-adaptive"))
        self.assertEqual(len(calls), 1)

    def test_budget_ceiling_opt_in_is_enforced_again_at_reservation(self):
        settings = self.policy.as_settings() | {"maximum_nano_usd": 50_000_000_000, "maximum_requests": 32_000}
        with patch.dict(os.environ):
            for name in BUILD_BUDGET_CEILING_NAMES:
                os.environ.pop(name, None)
            with self.assertRaisesRegex(ModelFault, "BUILD_BUDGET_CEILING_EXCEEDED"):
                BuildPolicy.from_settings(settings)
            os.environ.update(CORTEX_BUILD_CEILING_NANO_USD="60000000000", CORTEX_BUILD_CEILING_ATTEMPTS="40000")
            policy = BuildPolicy.from_settings(settings)
            models = self.build(lambda _: response("approved fixture"), policy=policy)
            self.assertEqual(models.execute_task(self.spec("wider-budget")), "approved fixture")
            self.assertEqual(models.budget_remaining()[0], 31_999)
            os.environ["CORTEX_BUILD_CEILING_NANO_USD"] = "20000000000"
            with self.assertRaisesRegex(ModelFault, "BUILD_BUDGET_CEILING_EXCEEDED"):
                models.execute_task(self.spec("worker-ceiling-reduced"))
        self.assertEqual(self.rows("SELECT count(*) FROM model_call"), [(1,)])

    def test_reasoning_exhaustion_is_not_replayed_at_same_output_limit(self):
        calls = []

        def provider(request):
            calls.append(request.url.path)
            return httpx.Response(200, json={"choices": [{"finish_reason": "length", "message": {"content": ""}}],
                "usage": {"prompt_tokens": 7, "completion_tokens": 2600,
                          "completion_tokens_details": {"reasoning_tokens": 2600}}})

        models = self.build(provider)
        base = self.spec("exhausted")
        data = base.data | {"max_tokens": 2600}
        with self.assertRaisesRegex(ModelFault, "ANALYSIS_CONTEXT_LIMIT"):
            request_limits(QWEN, "completion", data)
        limits = request_limits(QWEN, "completion", data, max_output=3000)
        spec = replace(base, data=data, limits=limits, check=lambda body: _compact_output(body, "fixture", {"items"}))
        for _ in range(2):
            with self.assertRaisesRegex(ModelFault, REASONING_EXHAUSTED):
                models.execute_task(spec)
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.rows("SELECT output_tokens,reasoning_tokens,cost_nano_usd FROM model_call"),
                         [(2600, 2600, 7 * 425 + 2600 * 3100)])

    def test_reordered_vector_batches_reuse_same_job_and_legacy_checkpoints(self):
        calls = []

        def provider(request):
            values = json.loads(request.content)["input"]
            calls.append(values)
            vector = [1.0] + [0.0] * 1023
            return httpx.Response(200, json={"usage": {"prompt_tokens": 1},
                "data": [{"index": i, "embedding": vector} for i in range(len(values))]})

        models = self.build(provider)
        old = (["fixture legacy A"], ["fixture legacy B"])
        for index, values in enumerate(old, 1):
            task, cache_key = models._vector_task(values, legacy_key=f"embed-{index}")
            models.execute_task(task, cache_key=cache_key)
        next_models = self.build(provider, lease=self.resume())
        next_models.reuse_cache = False
        self.assertTrue(next_models.has_legacy_vectors())
        self.assertEqual(len(next_models.encode(old[1])[1]), 1)
        self.assertEqual(calls, list(old))
        next_models.register_legacy_vectors(old)
        new = ["fixture new content"]
        for values in (new, old[1], old[0], new):
            _, vectors = next_models.encode(values)
            self.assertEqual(len(vectors), 1)
            self.assertAlmostEqual(vectors[0][0], 1.0)
        self.assertEqual(calls, [*old, new])

    def test_unmatched_legacy_vector_attempt_is_fenced(self):
        def provider(request):
            raise httpx.ReadTimeout("fixture")

        models = self.build(provider)
        old = ["fixture uncertain legacy"]
        task, cache_key = models._vector_task(old, legacy_key="embed-1")
        with self.assertRaisesRegex(ModelFault, "MODEL_TRANSPORT_UNKNOWN"):
            models.execute_task(task, cache_key=cache_key)

        next_models = self.build(lambda _: self.fail("paid replay"), lease=self.resume())
        with self.assertRaisesRegex(ModelFault, "MODEL_VECTOR_HISTORY_UNRESOLVED"):
            next_models.encode(["fixture different order"])
        next_models.register_legacy_vectors([old])
        with self.assertRaisesRegex(ModelFault, "MODEL_CHECKPOINT_OUTCOME_UNKNOWN"):
            next_models.encode(old)
        self.assertEqual(self.rows("SELECT count(*) FROM model_call"), [(1,)])

    def test_legacy_skipped_task_reopens_only_with_no_gateway_attempt(self):
        models = self.build(lambda _request: response("available"))
        spec = self.spec("legacy-discovery")
        models.skip_task(spec, "MODEL_DISCOVERY_DEFERRED")
        self.assertEqual(self.rows("SELECT count(*) FROM model_call"), [(0,)])
        models.reopen_unstarted(spec, "MODEL_DISCOVERY_DEFERRED")
        self.assertEqual(models.execute_task(spec), "available")
        with self.assertRaisesRegex(ModelFault, "MODEL_CHECKPOINT_MISMATCH"):
            models.reopen_unstarted(spec, "MODEL_DISCOVERY_DEFERRED")
        self.assertEqual(self.rows("SELECT count(*) FROM model_call"), [(1,)])

    def test_explicit_schema_rejection_falls_back_inside_the_same_metered_task(self):
        formats = []

        def provider(request):
            formats.append(json.loads(request.content)["response_format"]["type"])
            if len(formats) == 1:
                return httpx.Response(422, json={"fixture": "unsupported format"})
            return response("valid")

        models = self.build(provider)
        spec = self.spec("schema-fallback")
        data = spec.data | {"response_format": {"type": "json_schema", "json_schema": {"schema": {"type": "object"}}}}
        spec = replace(spec, data=data, limits=request_limits(QWEN, "completion", data))
        self.assertEqual(models.execute_task(spec), "valid")
        self.assertEqual(formats, ["json_schema", "json_object"])
        self.assertEqual(self.rows("SELECT status,retry_of IS NOT NULL FROM model_call ORDER BY attempt_no"),
                         [("FAILED", 0), ("SUCCEEDED", 1)])

    def test_configurable_worker_limit_is_validated(self):
        settings = self.policy.as_settings()
        self.assertEqual(BuildPolicy.from_settings(settings | {"analysis_workers": 1}).analysis_workers, 1)
        self.assertEqual(BuildPolicy.from_settings(settings | {"analysis_workers": "8"}).analysis_workers, 8)
        for invalid in (0, 9, True, "x"):
            with self.assertRaisesRegex(ModelFault, "BUILD_MODEL_POLICY_INVALID"):
                BuildPolicy.from_settings(settings | {"analysis_workers": invalid})
