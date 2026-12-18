"""Kurum LiteLLM geçidi ve SQLite deneme kaydı."""
import json
import logging
import math
import os
import re
import ssl
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

import httpx

from apps.management.bitbucket import certificate_error, https_origin
from apps.management.registry import transaction
from apps.management.settings import settings_values
from packages.compiler.ingest import SIGNATURE
from packages.contracts import parse_json
from packages.knowledge.vectors import check_embedding_deployment
from packages.compiler.model import identity


DEEPSEEK = "deepseek-ai/DeepSeek-V4.1-Flash-IT"
QWEN = "Qwen3.8-27B-IT"
EMBEDDING = "Embedding-IT"
PRICE = {DEEPSEEK: (300, 1200, 300), QWEN: (425, 3100, 425), EMBEDDING: (10, 0, 10)}
INPUT_LIMITS = {DEEPSEEK: 1_048_576, QWEN: 262_144, EMBEDDING: 8192}
MAX_ANALYSIS_INPUT = 32_000
MAX_ANALYSIS_OUTPUT = 2048
MAX_CALIBRATED_ANALYSIS_OUTPUT = 8192
MAX_MODEL_WIRE = 64 * 1024
COMPLETION_READ_SECONDS = 180
COMPLETION_REPLY_SECONDS = 210
DEFAULT_BUILD_NANO_USD = 1_000_000_000
DEFAULT_BUILD_REQUESTS = 20_000
MAX_TECHNICAL_NANO_USD = 1_000_000_000_000
MAX_TECHNICAL_REQUESTS = 250_000
BUILD_BUDGET_CEILING_NAMES = frozenset({"CORTEX_BUILD_CEILING_NANO_USD", "CORTEX_BUILD_CEILING_ATTEMPTS"})
CODE = {"management": "LITELLM_API_KEY", "query": "LITELLM_QUERY_API_KEY"}
for logger_name in ("httpx", "httpcore"):
    logging.getLogger(logger_name).setLevel(logging.CRITICAL)


class ModelFault(Exception):
    def __init__(self, code, *, unknown=False, retryable=False, usage=None, response_status=None, retry_after=None):
        super().__init__(code)
        self.unknown = unknown
        self.retryable = retryable
        self.usage = usage
        self.response_status = response_status
        self.retry_after = retry_after


@dataclass(frozen=True)
class Budget:
    input_tokens: int
    output_tokens: int
    nano_usd: int | None
    attempts: int | None

    @property
    def unlimited(self):
        return self.nano_usd is None and self.attempts is None


@dataclass(frozen=True)
class BudgetCeilings:
    maximum_nano_usd: int
    maximum_requests: int


def build_budget_ceilings():
    # Altyapı sınırları yalnız süreçten alınır. Düzenlenebilir iş bütçesi ayrı kalır.
    def ceiling(name, fallback, minimum, maximum):
        value = os.getenv(name)
        if value is None:
            return fallback
        if not re.fullmatch(r"[0-9]{1,13}", value) or not minimum <= int(value) <= maximum:
            raise ModelFault("BUILD_BUDGET_CEILINGS_INVALID")
        return int(value)

    return BudgetCeilings(
        ceiling("CORTEX_BUILD_CEILING_NANO_USD", DEFAULT_BUILD_NANO_USD, 1, MAX_TECHNICAL_NANO_USD),
        ceiling("CORTEX_BUILD_CEILING_ATTEMPTS", DEFAULT_BUILD_REQUESTS, 5, MAX_TECHNICAL_REQUESTS),
    )


@dataclass(frozen=True)
class RequestLimits:
    input_tokens: int
    output_tokens: int

    def reservation(self, alias):
        input_price, output_price, _ = model_price(alias)
        return self.input_tokens * input_price + self.output_tokens * output_price


def request_limits(alias, operation, data, *, max_input=None, max_output=None, profile=None):
    # UTF-8 metin uzunluğu ve çerçeve payı muhafazakâr tahmindir. JSON kaçışları ayrı bir HTTP sınırına tabidir.
    if profile is None:
        model_price(alias)
        capacity = INPUT_LIMITS.get(alias) or model_registry()[alias]["input_limit"]
    else:
        if profile["operation"] != operation:
            raise ModelFault("MODEL_BLOCKED")
        capacity = profile["input_limit"] or INPUT_LIMITS.get(alias) or 8192
        if operation == "completion" and profile["output_limit"] is not None:
            max_output = min(max_output or MAX_ANALYSIS_OUTPUT, profile["output_limit"])
    if operation == "completion":
        output = data["max_tokens"]
        output_cap = MAX_ANALYSIS_OUTPUT if max_output is None else max_output
        if (type(output_cap) is not int or type(output) is not int
            or not 1 <= output <= output_cap <= MAX_CALIBRATED_ANALYSIS_OUTPUT):
            raise ModelFault("ANALYSIS_CONTEXT_LIMIT")
        content_bytes = sum(len(row["content"].encode("utf-8")) for row in data["messages"])
        response_format = data.get("response_format")
        if isinstance(response_format, dict) and response_format.get("type") == "json_schema":
            content_bytes += len(json.dumps(response_format, ensure_ascii=False).encode())
        cap = min(capacity - output, MAX_ANALYSIS_INPUT, max_input if max_input is not None else MAX_ANALYSIS_INPUT)
        estimate = content_bytes + 320  # Chat şablonu ile bir güvenli düzeltme iletisi için pay.
    elif operation == "embedding":
        output, cap = 0, min(capacity, max_input or capacity)
        estimate = sum(len(row.encode("utf-8")) + 4 for row in data["input"]) + 128
    else:
        raise ModelFault("MODEL_BLOCKED")
    if estimate > cap or len(json.dumps(data, ensure_ascii=False).encode()) + 192 > MAX_MODEL_WIRE:
        raise ModelFault("ANALYSIS_CONTEXT_LIMIT")
    return RequestLimits(estimate, output)


@lru_cache(maxsize=4)
def _configured_models(location):
    if location is None:
        return {}
    path = Path(location)
    try:
        if not path.is_absolute() or path.is_symlink() or path.stat().st_size > 32 * 1024:
            raise ValueError
        entries = parse_json(path.read_bytes())
        if not isinstance(entries, dict) or len(entries) > 16:
            raise ValueError
        for alias, record in entries.items():
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,125}", alias) or alias in PRICE:
                raise ValueError
            if set(record) != {"enabled", "input_limit", "input_nano_usd", "output_nano_usd", "cache_nano_usd"}:
                raise ValueError
            values = [record[key] for key in ("input_nano_usd", "output_nano_usd", "cache_nano_usd")]
            if (type(record["enabled"]) is not bool or type(record["input_limit"]) is not int
                or not 8192 <= record["input_limit"] <= 2_000_000
                or any(type(value) is not int or not 0 <= value <= 1_000_000_000 for value in values)
                or values[0] < 1 or values[1] < 1 or values[2] > values[0]):
                raise ValueError
        return entries
    except (ValueError, OSError, TypeError, AttributeError):
        raise ModelFault("MODEL_PROFILE_CONFIG_INVALID") from None


def model_registry():
    return _configured_models(os.getenv("CORTEX_MODEL_PROFILE_PATH"))


def model_price(alias):
    if alias in PRICE:
        return PRICE[alias]
    definition = model_registry().get(alias)
    if not definition or not definition["enabled"]:
        raise ModelFault("MODEL_BLOCKED")
    return tuple(definition[key] for key in ("input_nano_usd", "output_nano_usd", "cache_nano_usd"))


def from_environment(profile, transport=None):
    base, origin, key, ca_file = names = ("LITELLM_BASE_URL", "PI_LITELLM_ALLOWED_ORIGIN", CODE[profile], "PI_CA_BUNDLE")
    values = settings_values(names)
    if not values[origin]:
        raise ValueError("APPROVED_ORIGIN_MISSING")
    return LiteLLM(
        base=values[base], origin=values[origin], key=values[key], ca_file=values[ca_file] or None, transport=transport,
    )


def environment_configured(profile):
    try:
        with from_environment(profile):
            return True
    except (OSError, ValueError):
        return False


class LiteLLM:
    def __init__(self, *, base, origin, key, ca_file=None, transport=None):
        if not base or not key or not key.isascii() or re.search(r"[\x00-\x20\x7f]", key):
            raise ValueError("SECRET_UNAVAILABLE")
        if https_origin(base, allow_context=True) != https_origin(origin):
            raise ValueError("ORIGIN_REJECTED")
        self._base = base.rstrip("/")
        self.gateway_id = identity(self._base)
        self.profiles = None
        self.embedding_deployment_sha256 = None
        self._http = httpx.Client(
            headers={"Authorization": "Bearer " + key, "Accept-Encoding": "identity"},
            transport=transport, follow_redirects=False, trust_env=False, timeout=20,
            verify=ssl.create_default_context(cafile=ca_file),
        )

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._http.close()

    def call(self, alias, operation, payload):
        if self.profiles is None:
            if operation not in {"completion", "embedding"} or (alias == EMBEDDING) != (operation == "embedding"):
                raise ModelFault("MODEL_BLOCKED")
            model_price(alias)
        elif alias not in self.profiles or self.profiles[alias]["operation"] != operation:
            raise ModelFault("MODEL_BLOCKED")
        endpoint = "/embeddings" if operation == "embedding" else "/chat/completions"
        data = payload | {"model": alias}
        if operation == "completion":
            timeout = httpx.Timeout(20, read=COMPLETION_READ_SECONDS)
            return self._read("POST", endpoint, reply_seconds=COMPLETION_REPLY_SECONDS, timeout=timeout, json=data)
        return self._read("POST", endpoint, embedding_deployment_sha256=self.embedding_deployment_sha256, json=data)

    def available_models(self):
        try:
            data = self._read("GET", "/models").get("data")
        except ModelFault as error:
            if error.response_status != 404 or self._base.endswith("/v1"):
                raise
            data = self._read("GET", "/v1/models").get("data")
        if not isinstance(data, list) or any(not isinstance(item, dict) or not isinstance(item.get("id"), str)
                                             for item in data):
            raise ModelFault("MODEL_RESPONSE_INVALID")
        return {item["id"] for item in data}

    def model_information(self):
        for endpoint in ("/model/info", "/v1/model/info"):
            try:
                rows = self._read("GET", endpoint, base=self._base.removesuffix("/v1")).get("data")
            except ModelFault as error:
                if str(error) not in {"MODEL_ACCESS_REJECTED", "MODEL_REQUEST_REJECTED"}:
                    return "UNAVAILABLE", []
                continue
            if isinstance(rows, list) and len(rows) <= 1000:
                return ("AVAILABLE" if rows else "EMPTY"), rows
            return "UNAVAILABLE", []
        return "UNAVAILABLE", []

    def _read(self, method, endpoint, *, reply_seconds=30, base=None, embedding_deployment_sha256=None, **options):
        deadline = time.monotonic() + reply_seconds
        try:
            with self._http.stream(method, (base or self._base) + endpoint, **options) as reply:
                if time.monotonic() > deadline:
                    raise ModelFault("MODEL_TRANSPORT_UNKNOWN", unknown=True)
                if reply.status_code in {401, 403}:
                    raise ModelFault("MODEL_ACCESS_REJECTED")
                if reply.status_code == 429:
                    raise ModelFault("MODEL_RATE_LIMITED", retryable=True, response_status=429,
                                     retry_after=_retry_after(reply.headers.get("retry-after")))
                if 500 <= reply.status_code <= 599:
                    raise ModelFault("MODEL_TEMPORARY_FAILURE", unknown=True, retryable=True,
                                     response_status=reply.status_code)
                if reply.status_code != 200:
                    raise ModelFault("MODEL_REQUEST_REJECTED", response_status=reply.status_code)
                if reply.headers.get("content-encoding", "identity") != "identity":
                    raise ModelFault("MODEL_ENCODING_REJECTED", unknown=True)
                if embedding_deployment_sha256 is not None:
                    try:
                        check_embedding_deployment(reply.headers.get("x-litellm-model-id"), embedding_deployment_sha256)
                    except ValueError:
                        raise ModelFault("EMBEDDING_DEPLOYMENT_MISMATCH") from None
                body = bytearray()
                for block in reply.iter_bytes(65536):
                    if time.monotonic() > deadline:
                        raise ModelFault("MODEL_TRANSPORT_UNKNOWN", unknown=True)
                    if len(body) + len(block) > 256 * 1024:
                        raise ModelFault("MODEL_RESPONSE_LIMIT", unknown=True)
                    body.extend(block)
        except httpx.TransportError as error:
            if certificate_error(error):
                raise ModelFault("MODEL_TLS_FAILED") from None
            raise ModelFault("MODEL_TRANSPORT_UNKNOWN", unknown=True, retryable=True) from None
        try:
            data = parse_json(body)
            if not isinstance(data, dict):
                raise ValueError
            return data
        except (ValueError, RecursionError):
            raise ModelFault("MODEL_RESPONSE_INVALID", unknown=True) from None


def usage_metrics(body, alias, *, operation=None, profile=None):
    usage = body.get("usage")
    if not isinstance(usage, dict):
        return None, None, None, None, "MISSING", None, "UNKNOWN"
    cache_details = usage.get("prompt_tokens_details")
    output_details = usage.get("completion_tokens_details")
    served = [
        usage.get("prompt_tokens"), usage.get("completion_tokens", 0 if operation == "embedding" or (operation is None and alias == EMBEDDING) else None),
        cache_details.get("cached_tokens") if isinstance(cache_details, dict) else None,
        output_details.get("reasoning_tokens") if isinstance(output_details, dict) else None,
    ]
    if any(value is not None and (type(value) is not int or not 0 <= value <= 10**9) for value in served):
        return None, None, None, None, "INCONSISTENT", None, "UNKNOWN"
    input_tokens, output, cached, reasoning = served
    if (
        (cached is not None and input_tokens is not None and cached > input_tokens)
        or (reasoning is not None and output is not None and reasoning > output)
    ):
        return None, None, None, None, "INCONSISTENT", None, "UNKNOWN"
    if input_tokens is None or output is None:
        return *served, "PARTIAL", None, "UNKNOWN"
    base_price, output_price, cache_price = profile["prices"] if profile else model_price(alias)
    if base_price is None or output_price is None or (cached and cache_price is None):
        return *served, "MEASURED", None, "UNKNOWN"
    charge = (input_tokens - (cached or 0)) * base_price + (cached or 0) * (cache_price or 0) + output * output_price
    return *served, "MEASURED", charge, "CALCULATED"


def _retry_after(value):
    if not value or len(value) > 128:
        return None
    if re.fullmatch(r"[0-9]+", value):
        return min(86400, int(value))
    try:
        deadline = parsedate_to_datetime(value)
        if deadline.tzinfo is not None:
            return min(86400, max(0, (deadline - datetime.now(UTC)).total_seconds()))
    except (ValueError, TypeError, OverflowError):
        pass
    return None


def budget_usage_details(db, job, budget):
    # Çok büyük sağlayıcı bildirimleri SQLite tamsayı toplamasını taşırmadan işi durdurur.
    per_attempt = MAX_TECHNICAL_NANO_USD + 1
    attempts, measured, pending, unresolved, unresolved_count, inflight_count, capped_count = db.execute(
        "WITH amounts AS (SELECT c.status,"
        "CASE WHEN c.cost_status='CALCULATED' THEN c.cost_nano_usd END AS measured,"
        "max(COALESCE(c.cost_nano_usd,0),COALESCE("
        "p.input_nano_usd_per_token*COALESCE(json_extract(t.checkpoint_json,'$.request_input_limit'),?)"
        "+p.output_nano_usd_per_token*COALESCE(json_extract(t.checkpoint_json,'$.request_output_limit'),?),?)) AS held "
        "FROM model_call c JOIN task t ON t.id=c.task_id LEFT JOIN model_price_snapshot p ON p.id=c.price_snapshot_id "
        "WHERE t.job_id=?) SELECT count(*),"
        "COALESCE(sum(CASE WHEN status!='STARTED' THEN min(?,measured) END),0),"
        "COALESCE(sum(CASE WHEN status='STARTED' THEN min(?,held) END),0),"
        "COALESCE(sum(CASE WHEN status!='STARTED' AND measured IS NULL THEN min(?,held) END),0),"
        "count(CASE WHEN status!='STARTED' AND measured IS NULL THEN 1 END),"
        "count(CASE WHEN status='STARTED' THEN 1 END),count(CASE WHEN measured>? THEN 1 END) FROM amounts",
        (budget.input_tokens, budget.output_tokens, budget.nano_usd + 1, job, per_attempt, per_attempt, per_attempt, per_attempt),
    ).fetchone()
    return {
        "attempts": attempts, "measured_nano_usd": measured, "reserved_nano_usd": pending,
        "unresolved_nano_usd": unresolved, "unresolved_attempts": unresolved_count,
        "inflight_attempts": inflight_count, "measured_is_capped": bool(capped_count),
        "remaining_attempts": max(0, budget.attempts - attempts),
        "remaining_nano_usd": max(0, budget.nano_usd - measured - unresolved - pending),
    }


def budget_usage(db, job, budget):
    totals = budget_usage_details(db, job, budget)
    return (totals["attempts"], totals["measured_nano_usd"] + totals["unresolved_nano_usd"], totals["reserved_nano_usd"])


def _reserve(db, task, lease, queue, alias, operation, fingerprint, budget, wire_bytes, limits, *, wait_for_budget, profile):
    state = queue._owned(db, lease, queue._time())
    if state["status"] != "RUNNING":
        raise ModelFault("MODEL_CANCELLED")
    if not budget.unlimited:
        ceilings = build_budget_ceilings()
        if (type(budget.nano_usd) is not int or type(budget.attempts) is not int
            or not 1 <= budget.attempts <= ceilings.maximum_requests or not 1 <= budget.nano_usd <= ceilings.maximum_nano_usd):
            raise ModelFault("BUILD_BUDGET_CEILING_EXCEEDED")
    record = db.execute("SELECT job_id,checkpoint_json FROM task WHERE id=?", (task,)).fetchone()
    if record is None or record["job_id"] != lease.job:
        raise ModelFault("MODEL_TASK_INVALID")
    recent = db.execute(
        "SELECT id,attempt_no FROM model_call WHERE task_id=? ORDER BY attempt_no DESC LIMIT 1", (task,)
    ).fetchone()
    prior, attempt = (recent["id"], recent["attempt_no"] + 1) if recent else (None, 1)
    input_price, output_price, cache_price = profile["prices"] if profile else model_price(alias)
    if limits:
        details = parse_json(record["checkpoint_json"] or "{}")
        if (details.get("request_input_limit"), details.get("request_output_limit")) != (limits.input_tokens, limits.output_tokens):
            raise ModelFault("MODEL_CHECKPOINT_MISMATCH")
    if wire_bytes > (MAX_MODEL_WIRE if limits else budget.input_tokens) or attempt > 3:
        raise ModelFault("MODEL_REQUEST_LIMIT" if budget.unlimited else "BUDGET_EXCEEDED")
    if not budget.unlimited:
        consumed, cost, pending = budget_usage(db, lease.job, budget)
        reservation = (limits.input_tokens * input_price + limits.output_tokens * output_price if limits else
                       budget.input_tokens * input_price + budget.output_tokens * output_price)
        if cost + reservation > budget.nano_usd or consumed >= budget.attempts:
            raise ModelFault("BUDGET_EXCEEDED")
        if cost + pending + reservation > budget.nano_usd:
            raise ModelFault("BUDGET_RESERVED" if wait_for_budget else "BUDGET_EXCEEDED")
    call, price, stamp = str(uuid4()), None, queue._time()
    if input_price is not None and output_price is not None:
        price = str(uuid4())
        db.execute("INSERT INTO model_price_snapshot VALUES (?,?,'USD',?,?,?,?,?)",
                   (price, alias, input_price, output_price, cache_price,
                    "gateway_model_metadata" if profile else "user_supplied_internal_config", stamp))
    db.execute(
        "INSERT INTO model_call (id,task_id,price_snapshot_id,retry_of,attempt_no,model_alias,deployment_fingerprint,"
        "operation,status,usage_status,usage_adapter_version,cost_status,started_at) "
        "VALUES (?,?,?,?,?,?,?,?,'STARTED','MISSING','litellm-v1','UNKNOWN',?)",
        (call, task, price, prior, attempt, alias, fingerprint, operation, stamp),
    )
    db.execute("UPDATE task SET attempt_count=? WHERE id=?", (attempt, task))
    return call


def measured_call(queue, lease, task, client, alias, operation, data, fingerprint, budget, check=None,
                  *, prepare=None, accept=None, cancelled=None, limits=None, profile=None):
    if profile is None:
        model_price(alias)
    output_limit = limits.output_tokens if limits else budget.output_tokens
    input_limit = limits.input_tokens if limits else budget.input_tokens
    if operation == "completion" and not 1 <= data.get("max_tokens", 0) <= output_limit:
        raise ModelFault("MODEL_REQUEST_LIMIT" if budget.unlimited else "BUDGET_EXCEEDED")
    # UTF-8 yük sınırı muhafazakâr tahmindir. Kullanım alanlarına yalnız sağlayıcı token sayısı yazılır.
    wire_bytes = len(json.dumps(data, ensure_ascii=False).encode()) + 192
    with transaction(queue.path) as db:
        call = _reserve(db, task, lease, queue, alias, operation, fingerprint, budget, wire_bytes, limits,
                        wait_for_budget=accept is not None, profile=profile)
    started = time.monotonic()
    body, failure, value = {}, None, None
    try:
        if cancelled is not None:
            with transaction(queue.path) as db:
                if cancelled.is_set() or queue._owned(db, lease, queue._time())["status"] != "RUNNING":
                    raise ModelFault("MODEL_CANCELLED")
        body = client.call(alias, operation, data)
        if not isinstance(body, dict):
            raise ModelFault("MODEL_RESPONSE_INVALID", unknown=True)
        value = check(body) if check else None
    except ModelFault as error:
        failure = error
    except (KeyError, ValueError, TypeError, IndexError):
        failure = ModelFault("MODEL_RESPONSE_INVALID")
    tokens = usage_metrics(body if isinstance(body, dict) else {}, alias, operation=operation, profile=profile)
    if (tokens[0] is not None and tokens[0] > input_limit
        or tokens[1] is not None and tokens[1] > output_limit):
        failure = ModelFault("MODEL_REPORTED_BUDGET_EXCEEDED")
    reported = queue._time()
    elapsed = int((time.monotonic() - started) * 1000)
    # Çağrı yarıda kesilirse STARTED kalır. Saklanmış sonuç ve SUCCEEDED aynı işlemde kesinleşir.
    prepared = None
    if prepare is not None and failure is None:
        try:
            prepared = prepare(value)
        except ModelFault as error:
            failure = error
    with transaction(queue.path) as db:
        if failure and failure.unknown:
            status = "OUTCOME_UNKNOWN"
        elif failure and str(failure) == "MODEL_CANCELLED":
            status = "CANCELLED"
        else:
            status = "FAILED" if failure else "SUCCEEDED"
        published = db.execute(
            "UPDATE model_call SET status=?, input_tokens=?, output_tokens=?, cached_input_tokens=?, "
            "reasoning_tokens=?,usage_status=?,cost_nano_usd=?,cost_status=?,duration_ms=?,error_code=?,finished_at=? "
            "WHERE id=? AND status='STARTED'",
            (status, *tokens, elapsed, str(failure) if failure else None, reported, call),
        ).rowcount
        if accept is not None and failure is None:
            try:
                if not published:
                    raise RuntimeError("LEASE_LOST")
                accept(db, prepared)
            except (ModelFault, RuntimeError) as error:
                failure = error
    if failure:
        raise failure
    return prepared if accept is not None else value


def completion_content(body, *, maximum=4000):
    try:
        content = body["choices"][0]["message"]["content"]
        if not isinstance(content, str) or len(content) > maximum:
            raise ValueError
        return content
    except (KeyError, ValueError, TypeError, IndexError):
        raise ModelFault("COMPLETION_SHAPE_INVALID") from None


def candidate_explanation(body, evidence, allowed_scopes):
    try:
        output = parse_json(completion_content(body))
        if set(output) != {"summary", "evidence_ids"} or not isinstance(output["summary"], str):
            raise ValueError
        identifiers = output["evidence_ids"]
        summary = output["summary"]
        if not 1 <= len(summary) <= 2000 or SIGNATURE.search(summary):
            raise ValueError
        if not isinstance(identifiers, list) or not 1 <= len(identifiers) <= 6:
            raise ValueError
        if any(not isinstance(key, str) or key not in evidence or not set(evidence[key]).issubset(allowed_scopes)
               for key in identifiers):
            raise ValueError
        return dict(status="CANDIDATE", summary=summary, evidence_ids=list(dict.fromkeys(identifiers)))
    except (TypeError, KeyError, ValueError, RecursionError):
        raise ModelFault("ENRICHMENT_PROOF_REJECTED") from None


def embedding_dimensions(body):
    try:
        vector = body["data"][0]["embedding"]
        if not isinstance(vector, list) or not 1 <= len(vector) <= 8192:
            raise ValueError
        if any(type(value) not in {float, int} or not math.isfinite(value) for value in vector):
            raise ValueError
        if math.hypot(*vector) == 0:
            raise ValueError
        return len(vector)
    except (TypeError, IndexError, KeyError, ValueError, OverflowError):
        raise ModelFault("EMBEDDING_SHAPE_INVALID") from None
