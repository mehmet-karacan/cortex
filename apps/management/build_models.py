"""Normal derlemenin bütçeli ve kalıcı model işleri."""

import base64
import os
import re
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from collections import Counter
from dataclasses import dataclass, replace
from itertools import islice
from threading import Lock
from typing import Callable
from uuid import uuid4

from apps.management.analysis_claims import CORRECTABLE_OUTPUT_ERRORS, REASONING_EXHAUSTED
from apps.management.embedding_preview import vectors_from_response
from apps.management.models import (
    DEEPSEEK, EMBEDDING, QWEN, Budget, ModelFault, RequestLimits, budget_usage_details, build_budget_ceilings,
    measured_call, model_price, request_limits,
)
from apps.management.queue import _event
from apps.management.registry import transaction
from apps.management.settings import BUILD_FIELDS, settings_values
from packages.compiler.embedding import BUILD_BATCH_SIZE, EmbeddingDeferred
from packages.compiler.ingest import SIGNATURE, digest
from packages.compiler.model import canonical, identity
from packages.contracts import parse_json
from packages.knowledge.vectors import CONTEXT_PREPROCESSING, LEGACY_PREPROCESSING, EmbeddingProfile, decode_embedding, pack_vector


PROMPT = "cortex-evidence-roles-v1"
VECTOR_PROMPT = "cortex-vector-index-v2"
VECTOR_CACHE = "embedding-cache-v1"
DEFAULT_ANALYSIS_WORKERS = 2
MAX_ANALYSIS_WORKERS = 8
MAX_RETRY_DELAY = 30
TRANSPORT_COOLDOWN = 10
TRANSPORT_FAILURE_LIMIT = 2
CHECKPOINT_LIMIT = 256 * 1024
REPAIRABLE_RESPONSES = (CORRECTABLE_OUTPUT_ERRORS - {REASONING_EXHAUSTED}) | {
    "ANALYSIS_DISCOVERY_INVALID", "COMPLETION_SHAPE_INVALID",
}


@dataclass(frozen=True)
class BuildPolicy:
    budget: Budget
    revision: str
    encoding: str
    discovery: str
    specialist: str
    synthesis: str
    verification: str
    analysis_workers: int = DEFAULT_ANALYSIS_WORKERS
    embedding_alias: str = EMBEDDING
    model_profiles: dict | None = None
    efforts: dict | None = None
    gateway: str | None = None
    instruction_versions: dict | None = None
    specialists: dict | None = None
    specialist_profiles: list | None = None
    embedding_deployment_sha256: str | None = None

    @property
    def assignments(self):
        return {"Keşif": self.discovery, "Uzman": self.specialist, "Sentez": self.synthesis,
                "Bağımsız Doğrulama": self.verification, "Embedding": self.embedding_alias}

    @classmethod
    def from_settings(cls, settings):
        total, attempts, revision = (settings.get(key) for key in ("maximum_nano_usd", "maximum_requests", "revision"))
        deployment_sha256 = settings.get("embedding_deployment_sha256")
        if deployment_sha256 is not None and (not isinstance(deployment_sha256, str)
                                               or not re.fullmatch(r"[0-9a-f]{64}", deployment_sha256)):
            raise ModelFault("EMBEDDING_DEPLOYMENT_INVALID")
        unlimited = settings.get("unlimited") is True
        if not any(value is not None for value in (total, attempts, revision)):
            return None
        total, attempts = str(total or ""), str(attempts or "")
        encoding = settings.get("encoding") or "float"
        workers = settings.get("analysis_workers")
        workers = str(DEFAULT_ANALYSIS_WORKERS if workers is None else workers)
        if (not revision or encoding not in {"float", "base64"}
            or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,80}", revision)
            or not re.fullmatch(r"[0-9]{1,2}", workers) or not 1 <= int(workers) <= MAX_ANALYSIS_WORKERS):
            raise ModelFault("BUILD_MODEL_POLICY_INVALID")
        if unlimited:
            budget = Budget(8192, 1536, None, None)
        else:
            if not re.fullmatch(r"[0-9]{1,13}", total) or not re.fullmatch(r"[0-9]{1,6}", attempts):
                raise ModelFault("BUILD_MODEL_POLICY_INVALID")
            ceilings = build_budget_ceilings()
            if not 1 <= int(total) <= ceilings.maximum_nano_usd or not 5 <= int(attempts) <= ceilings.maximum_requests:
                raise ModelFault("BUILD_BUDGET_CEILING_EXCEEDED")
            budget = Budget(8192, 1536, int(total), int(attempts))
        discovery = settings["discovery"] if settings.get("discovery") is not None else DEEPSEEK
        specialist = settings["specialist"] if settings.get("specialist") is not None else QWEN
        synthesis = settings["synthesis"] if settings.get("synthesis") is not None else DEEPSEEK
        verification = settings["verification"] if settings.get("verification") is not None else QWEN
        completion_roles = {discovery, specialist, synthesis, verification}
        embedding = settings.get("embedding") or EMBEDDING
        profiles = settings.get("model_profiles")
        if synthesis == verification or embedding in completion_roles:
            raise ModelFault("BUILD_MODEL_ROLES_INVALID")
        for alias in completion_roles:
            if profiles is None:
                model_price(alias)
            elif alias not in profiles or profiles[alias]["operation"] != "completion":
                raise ModelFault("MODEL_ASSIGNMENT_UNAVAILABLE")
        if profiles is not None and (embedding not in profiles or profiles[embedding]["operation"] != "embedding"):
            raise ModelFault("MODEL_ASSIGNMENT_UNAVAILABLE")
        return cls(budget, revision, encoding, discovery, specialist, synthesis, verification, int(workers),
                   embedding, profiles, settings.get("efforts"), settings.get("gateway"), settings.get("instruction_versions"),
                   settings.get("specialists"), settings.get("specialist_profiles"), deployment_sha256)

    @classmethod
    def environment(cls):
        try:
            values = settings_values(BUILD_FIELDS.values())
        except (ValueError, OSError):
            raise ModelFault("BUILD_MODEL_POLICY_INVALID") from None
        return cls.from_settings({field: values[name] for field, name in BUILD_FIELDS.items()})

    def as_settings(self):
        settings = {"maximum_nano_usd": self.budget.nano_usd, "maximum_requests": self.budget.attempts,
                "revision": self.revision, "encoding": self.encoding, "discovery": self.discovery,
                "specialist": self.specialist, "synthesis": self.synthesis, "verification": self.verification,
                "analysis_workers": self.analysis_workers}
        if self.budget.unlimited:
            settings["unlimited"] = True
        if self.embedding_deployment_sha256 is not None:
            settings["embedding_deployment_sha256"] = self.embedding_deployment_sha256
        if self.model_profiles is not None:
            settings.update(embedding=self.embedding_alias, model_profiles=self.model_profiles,
                            efforts=self.efforts, gateway=self.gateway)
        if self.specialists:
            settings["specialists"] = self.specialists
        if self.specialist_profiles is not None:
            settings["specialist_profiles"] = self.specialist_profiles
        if self.instruction_versions:
            settings["instruction_versions"] = self.instruction_versions
        return settings

    def profile(self, alias):
        return self.model_profiles.get(alias) if self.model_profiles is not None else None

    def model_settings(self):
        return {field: value for field, value in self.as_settings().items()
                if field not in {"maximum_nano_usd", "maximum_requests"}}

    @classmethod
    def new_environment(cls):
        fields = {field: name for field, name in BUILD_FIELDS.items()
                  if field not in {"maximum_nano_usd", "maximum_requests"}}
        try:
            values = settings_values(fields.values())
        except (ValueError, OSError):
            raise ModelFault("BUILD_MODEL_POLICY_INVALID") from None
        if all(value is None for value in values.values()):
            return None
        settings = {field: values[name] for field, name in fields.items()}
        settings["revision"] = settings["revision"] or "legacy-profile"
        return cls.from_settings(settings | {"unlimited": True})


@dataclass(frozen=True)
class ModelTask:
    key: str
    role: str
    alias: str
    operation: str
    data: dict
    check: Callable[[dict], object]
    prompt_version: str
    input_identity: object = None
    limits: RequestLimits | None = None
    specialist_key: str | None = None
    replay_key: str | None = None
    replay_refs: tuple = ()
    rebind: Callable | None = None


class BuildModels:
    def __init__(self, queue, root, lease, stopped, client, policy, snapshot, project, save, *, reuse_cache,
                 instructions=None, preprocessing=LEGACY_PREPROCESSING, single_pass=False):
        self.queue, self.lease, self.stopped, self.client = queue, lease, stopped, client
        self.policy, self.snapshot, self.save = policy, snapshot, save
        self.instructions = instructions or {}
        self.single_pass = single_pass
        self.directory = root / "model-checkpoints"
        embedding = policy.profile(policy.embedding_alias)
        dimensions = embedding["dimensions"] if embedding else 1024
        self.embedding = EmbeddingProfile(self.fingerprint(policy.embedding_alias), dimensions, preprocessing, "gateway",
                                          1024 if preprocessing == CONTEXT_PREPROCESSING else dimensions,
                                          policy.embedding_alias)
        if policy.model_profiles is not None:
            client.profiles = policy.model_profiles
        if policy.embedding_deployment_sha256 is not None:
            client.embedding_deployment_sha256 = policy.embedding_deployment_sha256
        self.batch = 0
        self.batch_total = 0
        self._legacy_vectors = None
        self._legacy_vector_keys = {}
        self._matched_legacy_vectors = set()
        self.project, self.reuse_cache, self.used = project, reuse_cache, set()
        self._rate_lock = Lock()
        self._next_request_at = 0
        self._transport_failures = 0
        self._last_successful_response_at = 0
        self.replay_outputs = {}
        self.reused_completions = Counter()
        self.batch_size = 32 if policy.encoding == "base64" else BUILD_BATCH_SIZE
        self.embed_input_limit = min(policy.budget.input_tokens, embedding["input_limit"] or 8192) if embedding else policy.budget.input_tokens
        self.embedding_options = {"batch_size": self.batch_size, "byte_limit": self.embed_input_limit - 512,
                                  "on_plan": self.plan_vectors}

    def fingerprint(self, alias):
        if alias == self.policy.embedding_alias and self.policy.embedding_deployment_sha256 is not None:
            return self.policy.embedding_deployment_sha256
        return identity("management", self.policy.revision, alias)

    def load_incremental_outputs(self, job):
        with transaction(self.queue.path) as db:
            self._running(db)
            rows = db.execute(
                "SELECT t.checkpoint_json,t.output_ref FROM task t JOIN job j ON j.id=t.job_id "
                "WHERE j.id=? AND j.project_id=? AND j.status='SUCCEEDED' "
                "AND t.status='SUCCEEDED' AND t.output_ref IS NOT NULL "
                "AND t.kind IN ('analysis','discovery','synthesis','verification') "
                "AND json_type(t.checkpoint_json,'$.replay_key')='text' ORDER BY t.task_key",
                (job, self.project),
            ).fetchall()
        for stored, checksum in rows:
            metadata = parse_json(stored)
            self.replay_outputs[metadata["replay_key"]] = (metadata.get("replay_refs", []), checksum)

    def reusable(self, spec):
        return spec.replay_key in self.replay_outputs

    def _incremental_completion(self, spec):
        entry = self.replay_outputs.get(spec.replay_key)
        if entry is None:
            return None
        previous_refs, checksum = entry
        try:
            result = self._load(checksum)
            if spec.rebind:
                if len(previous_refs) != len(spec.replay_refs):
                    return None
                remapped = dict(zip(previous_refs, spec.replay_refs, strict=True))
                result = spec.rebind(result, remapped)
            reused, _ = self._save_output(result)
        except (ModelFault, KeyError, TypeError, ValueError):
            return None
        self.reused_completions[spec.role] += 1
        return reused

    def plan_vectors(self, total):
        self.batch_total = total
        if total and not self.policy.budget.unlimited:
            attempts, remaining = self.budget_remaining()
            input_price, _, _ = model_price(EMBEDDING)
            reservation = self.policy.budget.input_tokens * input_price
            if total > attempts or total * reservation > remaining:
                with transaction(self.queue.path) as db:
                    has_checkpoint = db.execute("SELECT 1 FROM task WHERE job_id=? AND kind='vectorize' AND status='SUCCEEDED' LIMIT 1",
                                                (self.lease.job,)).fetchone()
                    has_cache = self.reuse_cache and db.execute(
                        "SELECT 1 FROM artifact_cache WHERE project_id=? AND policy_version=? AND dependency_fingerprint=? "
                        "AND (expires_at IS NULL OR expires_at>?) LIMIT 1",
                        (self.project, VECTOR_CACHE, self.fingerprint(EMBEDDING), self.queue._time()),
                    ).fetchone()
                if not has_checkpoint and not has_cache:
                    raise EmbeddingDeferred
        if total:
            self.queue.progress(self.lease, "vectorize", "VECTOR_INDEX_PLANNED", details={"batch_completed": 0, "batch_total": total})

    def _progress_details(self, alias, role, completed=False):
        details = {"model_alias": alias, "model_role": role}
        if role == "vectorize":
            details.update(batch_total=self.batch_total, batch_completed=self.batch if completed else self.batch - 1)
        return details

    def _load(self, checksum):
        if not checksum or not re.fullmatch(r"[a-f0-9]{64}", checksum):
            raise ModelFault("MODEL_CHECKPOINT_INVALID")
        output = self.directory / f"{checksum}.json"
        try:
            if output.is_symlink() or output.stat().st_size > CHECKPOINT_LIMIT:
                raise ValueError
            contents = output.read_bytes()
            if digest(contents) != checksum:
                raise ValueError
            return parse_json(contents)
        except (OSError, ValueError, RecursionError):
            raise ModelFault("MODEL_CHECKPOINT_INVALID") from None

    def _running(self, db):
        stamp = self.queue._time()
        if self.stopped.is_set() or self.queue._owned(db, self.lease, stamp)["status"] != "RUNNING":
            raise ModelFault("MODEL_CANCELLED")
        return stamp

    def _stage(self, db, role, stamp):
        db.execute("UPDATE job SET stage=?,updated_by=?,updated_at=? WHERE id=?",
                   (role, self.lease.owner, stamp, self.lease.job))

    def _fingerprint_task(self, spec):
        deployment = self.fingerprint(spec.alias)
        if spec.prompt_version == PROMPT and spec.input_identity is None:
            # Önceki embedding ve örneklem işleri aynı iş içinde güvenle sürdürülebilir.
            return identity(self.snapshot, PROMPT, spec.key, deployment, spec.data, vars(self.policy.budget))
        return identity(self.snapshot, spec.prompt_version, spec.key, spec.role, deployment, spec.operation,
                        spec.input_identity, spec.data, self.policy.model_settings(),
                        self.policy.profile(spec.alias) or model_price(spec.alias),
                        vars(spec.limits) if spec.limits else None)

    def _find_task(self, db, key, fingerprint):
        row = db.execute("SELECT * FROM task WHERE job_id=? AND task_key=?", (self.lease.job, key)).fetchone()
        if row and row["input_fingerprint"] != fingerprint:
            raise ModelFault("MODEL_CHECKPOINT_MISMATCH")
        return row

    @staticmethod
    def _task_details(spec):
        details = dict(model_alias=spec.alias, model_role=spec.role, prompt_version=spec.prompt_version)
        if spec.specialist_key:
            details["specialist_key"] = spec.specialist_key
        if spec.replay_key:
            details.update(replay_key=spec.replay_key, replay_refs=spec.replay_refs)
        if spec.limits:
            details.update(request_input_limit=spec.limits.input_tokens, request_output_limit=spec.limits.output_tokens)
        return details

    def _insert_pending(self, db, key, role, fingerprint, details):
        identifier = str(uuid4())
        db.execute("INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint,checkpoint_json) "
                   "VALUES (?,?,?,?,'PENDING',?,?)",
                   (identifier, self.lease.job, key, role, fingerprint, canonical(details)))
        return identifier

    def plan_tasks(self, tasks):
        plan = [(spec, self._fingerprint_task(spec)) for spec in tasks]
        if not plan:
            return
        with transaction(self.queue.path) as db:
            stamp = self._running(db)
            added = 0
            for spec, fingerprint in plan:
                if self._find_task(db, spec.key, fingerprint) is None:
                    self._insert_pending(db, spec.key, spec.role, fingerprint, self._task_details(spec))
                    added += 1
            if added:
                _event(db, self.lease.job, "progress", stamp, code="MODEL_TASKS_PLANNED",
                       details={"planned_tasks": len(plan), "model_role": plan[0][0].role})

    def budget_remaining(self):
        if self.policy.budget.unlimited:
            return float("inf"), float("inf")
        with transaction(self.queue.path) as db:
            self._running(db)
            usage = budget_usage_details(db, self.lease.job, self.policy.budget)
        return usage["remaining_attempts"], usage["remaining_nano_usd"]

    def existing_tasks(self, role):
        with transaction(self.queue.path) as db:
            self._running(db)
            return {row[0] for row in db.execute("SELECT task_key FROM task WHERE job_id=? AND kind=?",
                                                 (self.lease.job, role))}

    def completed_outputs(self, role, version):
        with transaction(self.queue.path) as db:
            self._running(db)
            refs = [row[0] for row in db.execute(
                "SELECT output_ref FROM task WHERE job_id=? AND kind=? AND status='SUCCEEDED' "
                "AND json_extract(checkpoint_json,'$.prompt_version')=? ORDER BY task_key",
                (self.lease.job, role, version),
            )]
        return (self._load(ref) for ref in refs)

    def task_state(self, spec):
        with transaction(self.queue.path) as db:
            stamp = self._running(db)
            task = self._find_task(db, spec.key, self._fingerprint_task(spec))
            if task:
                metadata = parse_json(task["checkpoint_json"]) if task["checkpoint_json"] else {}
                status, reason = task["status"], metadata.get("reason")
                if status in {"RUNNING", "FAILED"} and reason is None and metadata.get("running_lease") != self.lease.token:
                    if self._has_uncertain_call(db, task["id"]):
                        status, reason = "FAILED", "MODEL_CHECKPOINT_OUTCOME_UNKNOWN"
                        self._end_task(db, stamp, spec, task["id"], status, reason=reason)
                    elif status == "RUNNING":
                        status = "PENDING"
                        db.execute("UPDATE task SET status='PENDING',checkpoint_json=? WHERE id=?",
                                   (canonical(self._task_details(spec)), task["id"]))
                return {"status": status, "reason": reason} | self._task_details(spec)
        return None

    def record_task(self, key, role, input_identity, *, status="SUCCEEDED", reason=None, details=None):
        if status not in {"PENDING", "SUCCEEDED", "FAILED", "SKIPPED"}:
            raise ValueError("MODEL_TASK_STATUS_INVALID")
        fingerprint = identity(self.snapshot, key, role, input_identity)
        metadata = dict(details or {})
        if reason:
            metadata["reason"] = self._reason(reason)
        encoded = canonical(metadata)
        if len(encoded.encode()) > 4096:
            raise ValueError("MODEL_TASK_DETAILS_LIMIT")
        with transaction(self.queue.path) as db:
            stamp = self._running(db)
            task = self._find_task(db, key, fingerprint)
            if task and task["status"] == status and task["checkpoint_json"] == encoded:
                return task["id"]
            identifier = task["id"] if task else self._insert_pending(db, key, role, fingerprint, metadata)
            finished = None if status == "PENDING" else stamp
            db.execute("UPDATE task SET status=?,checkpoint_json=?,finished_at=?,"
                       "started_at=COALESCE(started_at,?) WHERE id=?", (status, encoded, finished, finished, identifier))
            _event(db, self.lease.job, "progress", stamp, identifier, code="MODEL_TASK_RECORDED",
                   details=metadata | {"model_role": role, "task_status": status})
        return identifier

    def run_specialists(self, work, fn, *, prefetch=False):
        # Sınırlı gönderim, kaynak sırası ile tek iş parçacığında birleştirmeye izin verir.
        limit = self.policy.analysis_workers
        if type(limit) is not int or not 1 <= limit <= MAX_ANALYSIS_WORKERS:
            raise ModelFault("BUILD_MODEL_POLICY_INVALID")
        items = iter(work)
        with ThreadPoolExecutor(max_workers=limit, thread_name_prefix="cortex-analysis") as pool:
            pending = deque(pool.submit(fn, item) for item in islice(items, limit * 2 if prefetch else limit))
            try:
                while pending:
                    if self.stopped.is_set():
                        raise ModelFault("MODEL_CANCELLED")
                    output = pending.popleft().result()
                    if self.stopped.is_set():
                        raise ModelFault("MODEL_CANCELLED")
                    pending.extend(pool.submit(fn, item) for item in islice(items, 1))
                    yield output
            finally:
                for future in pending:
                    future.cancel()

    @staticmethod
    def _reason(reason):
        return reason if re.fullmatch(r"[A-Z][A-Z_0-9]{0,95}", reason) else "MODEL_TASK_FAILED"

    def _end_task(self, db, stamp, spec, identifier, status, *, reason=None, checksum=None):
        metadata = self._task_details(spec)
        if reason:
            metadata["reason"] = self._reason(reason)
        db.execute("UPDATE task SET status=?,output_ref=?,checkpoint_json=?,finished_at=? WHERE id=?",
                   (status, checksum, canonical(metadata), stamp, identifier))
        _event(db, self.lease.job, "model_finished", stamp, identifier, code=reason,
               details=self._progress_details(spec.alias, spec.role, completed=status == "SUCCEEDED")
               | {"task_status": status})

    def skip_task(self, spec, reason):
        self.plan_tasks([spec])
        with transaction(self.queue.path) as db:
            stamp = self._running(db)
            task = self._find_task(db, spec.key, self._fingerprint_task(spec))
            if task["status"] == "PENDING":
                self._end_task(db, stamp, spec, task["id"], "SKIPPED", reason=self._reason(reason))

    def reopen_unstarted(self, spec, reason):
        with transaction(self.queue.path) as db:
            self._running(db)
            task = self._find_task(db, spec.key, self._fingerprint_task(spec))
            if (not task or task["status"] != "SKIPPED" or task["attempt_count"] != 0
                or parse_json(task["checkpoint_json"] or "{}").get("reason") != reason):
                raise ModelFault("MODEL_CHECKPOINT_MISMATCH")
            if db.execute("SELECT 1 FROM model_call WHERE task_id=? LIMIT 1", (task["id"],)).fetchone():
                raise ModelFault("MODEL_CHECKPOINT_MISMATCH")
            db.execute("UPDATE task SET status='PENDING',checkpoint_json=?,finished_at=NULL WHERE id=?",
                       (canonical(self._task_details(spec)), task["id"]))

    def _vector_cache(self, db, key, fingerprint, stamp):
        if not key or not self.reuse_cache:
            return None
        row = db.execute("SELECT output_sha256 FROM artifact_cache WHERE cache_key=? AND project_id=? "
                         "AND dependency_fingerprint=? AND policy_version=? "
                         "AND (expires_at IS NULL OR expires_at>?)",
                         (key, self.project, fingerprint, VECTOR_CACHE, stamp)).fetchone()
        if row:
            try:
                self._load(row[0])
                return row[0]
            except ModelFault:
                db.execute("DELETE FROM artifact_cache WHERE cache_key=?", (key,))
        return None

    def _prior_completion(self, db, spec, fingerprint):
        if not self.reuse_cache or not self.policy.budget.unlimited or spec.operation != "completion":
            return None
        rows = db.execute(
            "SELECT t.output_ref FROM task t JOIN job j ON j.id=t.job_id "
            "WHERE j.project_id=? AND j.status='SUCCEEDED' AND t.status='SUCCEEDED' "
            "AND t.task_key=? AND t.input_fingerprint=? AND t.output_ref IS NOT NULL "
            "ORDER BY j.created_at DESC,j.id DESC LIMIT 3", (self.project, spec.key, fingerprint),
        )
        for (checksum,) in rows:
            try:
                self._load(checksum)
                return checksum
            except ModelFault:
                continue
        return None

    @staticmethod
    def _has_uncertain_call(db, task_id):
        return db.execute("SELECT 1 FROM model_call WHERE task_id=? AND status IN "
                          "('SUCCEEDED','OUTCOME_UNKNOWN','STARTED') LIMIT 1", (task_id,)).fetchone() is not None

    def _start_task(self, db, spec, key_fingerprint, deployment, cache_key):
        stamp = self._running(db)
        task = self._find_task(db, spec.key, key_fingerprint)
        if task and task["status"] == "SUCCEEDED":
            if not task["output_ref"]:
                raise ModelFault("MODEL_CHECKPOINT_INVALID")
            return task["id"], task["output_ref"], None
        metadata = self._task_details(spec)
        if task:
            identifier = task["id"]
            saved = parse_json(task["checkpoint_json"]) if task["checkpoint_json"] else {}
            reason = saved.get("reason")
            if task["status"] == "RUNNING" and saved.get("running_lease") == self.lease.token:
                raise ModelFault("MODEL_TASK_ALREADY_RUNNING")
            if reason == "MODEL_CHECKPOINT_OUTCOME_UNKNOWN":
                return identifier, None, reason
            if self._has_uncertain_call(db, identifier):
                reason = "MODEL_CHECKPOINT_OUTCOME_UNKNOWN"
                self._end_task(db, stamp, spec, identifier, "FAILED", reason=reason)
                return identifier, None, reason
            rate_limited_vector = spec.role == "vectorize" and reason == "MODEL_RATE_LIMITED"
            if ((spec.prompt_version != PROMPT or spec.role == "vectorize") and task["status"] in {"FAILED", "SKIPPED"}
                and reason not in {None, "BUDGET_EXCEEDED", "MODEL_GATEWAY_UNAVAILABLE"} and not rate_limited_vector):
                return identifier, None, reason
        else:
            identifier = self._insert_pending(db, spec.key, spec.role, key_fingerprint, metadata)
        self._stage(db, spec.role, stamp)
        cached = self._vector_cache(db, cache_key, deployment, stamp)
        cache_code = "VECTOR_CACHE_REUSED"
        if cached is None:
            cached = self._prior_completion(db, spec, key_fingerprint)
            cache_code = "MODEL_CACHE_REUSED"
        if cached is None:
            cached = self._incremental_completion(spec)
            if cached is not None:
                metadata["incremental_replay"] = True
        if cached:
            db.execute("UPDATE task SET status='SUCCEEDED',output_ref=?,checkpoint_json=?,started_at=?,finished_at=? WHERE id=?",
                       (cached, canonical(metadata), stamp, stamp, identifier))
            _event(db, self.lease.job, "progress", stamp, identifier, code=cache_code,
                   details=self._progress_details(spec.alias, spec.role, completed=True) | {"task_status": "SUCCEEDED"})
            return identifier, cached, None
        metadata["running_lease"] = self.lease.token
        db.execute("UPDATE task SET status='RUNNING',checkpoint_json=?,started_at=?,finished_at=NULL WHERE id=?",
                   (canonical(metadata), stamp, identifier))
        _event(db, self.lease.job, "model_started", stamp, identifier,
               details=self._progress_details(spec.alias, spec.role) | {"task_status": "RUNNING"})
        return identifier, None, None

    def _save_output(self, value):
        blob = canonical(value).encode()
        if len(blob) > CHECKPOINT_LIMIT:
            raise ModelFault("MODEL_CHECKPOINT_INVALID")
        checksum = digest(blob)
        self.save(self.directory, checksum, blob)
        normal = self._load(checksum)
        if os.name == "posix":
            directory = os.open(self.directory, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        return checksum, normal

    def _wait_for_gateway(self):
        while True:
            with self._rate_lock:
                if self._transport_failures >= TRANSPORT_FAILURE_LIMIT:
                    raise ModelFault("MODEL_GATEWAY_UNAVAILABLE")
                wait = self._next_request_at - time.monotonic()
            if wait <= 0:
                return
            if wait > MAX_RETRY_DELAY:
                raise ModelFault("MODEL_RATE_LIMITED")
            if self.stopped.wait(wait):
                raise ModelFault("MODEL_CANCELLED")

    def _call_task(self, spec, identifier, deployment, accept):
        retries, repairs = 0, 0
        data = spec.data
        while True:
            self._wait_for_gateway()
            started = time.monotonic()
            try:
                result = measured_call(self.queue, self.lease, identifier, self.client, spec.alias, spec.operation,
                                       data, deployment, self.policy.budget, spec.check,
                                       prepare=self._save_output, accept=accept, cancelled=self.stopped, limits=spec.limits,
                                       profile=self.policy.profile(spec.alias))
            except ModelFault as error:
                if str(error) == "MODEL_TRANSPORT_UNKNOWN":
                    # Kesinti sürerse belirsiz denemeleri koru ve yeni işleri checkpoint'te bırak.
                    with self._rate_lock:
                        # Bu istek beklerken başka bir istek doğrulanmış yanıt aldıysa
                        # tekil zaman aşımı genel geçit kesintisinin kanıtı değildir.
                        if self._last_successful_response_at <= started:
                            self._transport_failures += 1
                        self._next_request_at = max(self._next_request_at, time.monotonic() + TRANSPORT_COOLDOWN)
                        if self._transport_failures >= TRANSPORT_FAILURE_LIMIT:
                            raise ModelFault("MODEL_GATEWAY_UNAVAILABLE", unknown=True) from None
                    raise
                if str(error) == "BUDGET_RESERVED":
                    if self.stopped.wait(0.2):
                        raise ModelFault("MODEL_CANCELLED") from None
                    continue
                if (spec.limits and spec.operation == "completion" and not self.single_pass
                    and not error.unknown and repairs < 2):
                    if error.response_status in {400, 422} and "response_format" in data:
                        if data["response_format"].get("type") == "json_schema":
                            data = data | {"response_format": {"type": "json_object"}}
                        else:
                            data = {field: value for field, value in data.items() if field != "response_format"}
                        repairs += 1
                        continue
                    if str(error) in REPAIRABLE_RESPONSES:
                        correction = " Yalnız kısa, kapanmış ve sözleşmeyle uyumlu JSON döndür. Verilen referansları aynen kopyala."
                        system, user = spec.data["messages"]
                        data = data | {"messages": [system | {"content": system["content"] + correction}, user]}
                        repairs += 1
                        continue
                if error.response_status != 429:
                    raise
                delay = max(error.retry_after or 0, 0.2 * 2 ** retries)
                with self._rate_lock:
                    self._next_request_at = max(self._next_request_at, time.monotonic() + delay)
                if (error.unknown or retries >= 2 or delay > MAX_RETRY_DELAY
                    or self.single_pass and spec.operation == "completion"):
                    raise
                retries += 1
            else:
                with self._rate_lock:
                    self._last_successful_response_at = time.monotonic()
                    if self._transport_failures < TRANSPORT_FAILURE_LIMIT:
                        self._transport_failures = 0
                return result

    def execute_task(self, spec, *, cache_key=None):
        spec = replace(spec, data=deepcopy(spec.data), input_identity=deepcopy(spec.input_identity))
        deployment = self.fingerprint(spec.alias)
        task_input = self._fingerprint_task(spec)
        with transaction(self.queue.path) as db:
            identifier, checksum, previous_reason = self._start_task(db, spec, task_input, deployment, cache_key)
        if previous_reason:
            raise ModelFault(previous_reason, unknown=previous_reason == "MODEL_CHECKPOINT_OUTCOME_UNKNOWN")
        if checksum is not None:
            return self._load(checksum)

        def accept(db, result):
            output, _ = result
            stamp = self._running(db)
            self._end_task(db, stamp, spec, identifier, "SUCCEEDED", checksum=output)
            if cache_key:
                db.execute("INSERT INTO artifact_cache VALUES (?,?,?,?,?,?,?,NULL) "
                           "ON CONFLICT(cache_key) DO UPDATE SET output_sha256=excluded.output_sha256,"
                           "safe_output_ref=excluded.safe_output_ref,created_at=excluded.created_at",
                           (cache_key, self.project, deployment, VECTOR_CACHE, output + ".json", output, stamp))

        try:
            _, normalized = self._call_task(spec, identifier, deployment, accept)
            return normalized
        except ModelFault as error:
            if str(error) != "MODEL_CANCELLED":
                reason = "MODEL_CHECKPOINT_OUTCOME_UNKNOWN" if error.unknown else self._reason(str(error))
                status = "SKIPPED" if reason == "BUDGET_EXCEEDED" else "FAILED"
                with transaction(self.queue.path) as db:
                    self._end_task(db, self._running(db), spec, identifier, status, reason=reason)
            raise

    def _task(self, key, role, alias, operation, data, check, *, cache_key=None, prompt_version=PROMPT,
              input_identity=None):
        return self.execute_task(ModelTask(key, role, alias, operation, data, check, prompt_version, input_identity),
                                 cache_key=cache_key)

    def drop_old_vector_keys(self, database):
        database.execute("DELETE FROM artifact_cache WHERE project_id=? AND policy_version=? "
                         "AND cache_key NOT IN (SELECT value FROM json_each(?))",
                         (self.project, VECTOR_CACHE, canonical(sorted(self.used))))

    def _vector_task(self, inputs, *, legacy_key=None, version=VECTOR_PROMPT):
        request = {"input": inputs}
        if self.policy.encoding == "base64":
            request["encoding_format"] = "base64"

        def checkpoint(body):
            return [base64.b64encode(pack_vector(vector, self.embedding.dimensions)).decode("ascii")
                    for vector in vectors_from_response(body, len(inputs))]

        alias = self.policy.embedding_alias
        key_fields = [VECTOR_CACHE, self.project, self.embedding.fingerprint, self.embedding.preprocessing, inputs]
        if alias != EMBEDDING:
            key_fields.extend((alias, self.embedding.dimensions))
        cache_key = identity(*key_fields)
        limits = (request_limits(alias, "embedding", request, max_input=self.embed_input_limit, profile=self.policy.profile(alias))
                  if version != PROMPT else None)
        task = ModelTask(legacy_key or f"embed-content-{cache_key}", "vectorize", alias, "embedding", request,
                         checkpoint, version, limits=limits)
        return task, cache_key

    def has_legacy_vectors(self):
        if self._legacy_vectors is None:
            with transaction(self.queue.path) as db:
                self._running(db)
                rows = db.execute(
                    "SELECT t.task_key,t.input_fingerprint,t.status,"
                    "json_extract(checkpoint_json,'$.prompt_version') AS version,"
                    "(t.status!='SUCCEEDED' AND EXISTS(SELECT 1 FROM model_call c WHERE c.task_id=t.id)) AS prior_attempt "
                    "FROM task t WHERE job_id=? AND kind='vectorize' AND task_key GLOB 'embed-[0-9]*'",
                    (self.lease.job,),
                )
                self._legacy_vectors = {row["task_key"]: dict(row) for row in rows
                                        if re.fullmatch(r"embed-[0-9]+", row["task_key"])}
        return bool(self._legacy_vectors)

    def _match_vector(self, inputs, key):
        previous = self._legacy_vectors.get(key)
        if previous and previous["version"] in {None, PROMPT, VECTOR_PROMPT}:
            task, _ = self._vector_task(inputs, legacy_key=key, version=previous["version"] or PROMPT)
            if self._fingerprint_task(task) == previous["input_fingerprint"]:
                self._matched_legacy_vectors.add(key)
                return task
        return None

    def register_legacy_vectors(self, previous_inputs):
        if not self.has_legacy_vectors():
            return
        for index, inputs in enumerate(previous_inputs, 1):
            key = f"embed-{index}"
            if self._match_vector(inputs, key) is None:
                continue
            _, cache_key = self._vector_task(inputs)
            if cache_key not in self._legacy_vector_keys or self._legacy_vectors[key]["status"] == "SUCCEEDED":
                self._legacy_vector_keys[cache_key] = key

    def encode(self, inputs):
        if not inputs or any(SIGNATURE.search(value) for value in inputs):
            raise ModelFault("EMBEDDING_EVIDENCE_REJECTED")
        self.batch += 1
        fingerprint = self.embedding.fingerprint
        task, cache_key = self._vector_task(inputs)
        self.used.add(cache_key)
        try:
            if self.has_legacy_vectors():
                key = self._legacy_vector_keys.get(cache_key, f"embed-{self.batch}")
                previous = self._match_vector(inputs, key)
                if previous is None:
                    unmatched = self._legacy_vectors.keys() - self._matched_legacy_vectors
                    order = sorted(unmatched, key=lambda key: (self._legacy_vectors[key]["status"] != "SUCCEEDED", key))
                    for legacy_key in order:
                        if previous := self._match_vector(inputs, legacy_key):
                            self._legacy_vector_keys[cache_key] = legacy_key
                            break
                if previous is not None:
                    task = previous
                elif any(entry["prior_attempt"] and legacy_key not in self._matched_legacy_vectors
                         for legacy_key, entry in self._legacy_vectors.items()):
                    raise ModelFault("MODEL_VECTOR_HISTORY_UNRESOLVED")
            stored = self.execute_task(task, cache_key=cache_key)
        except ModelFault as error:
            if str(error) != "BUDGET_EXCEEDED":
                raise
            raise EmbeddingDeferred from None
        return fingerprint, [decode_embedding(value, self.embedding.dimensions) for value in stored]
