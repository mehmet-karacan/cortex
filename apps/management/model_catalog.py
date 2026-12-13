"""Geçit model kataloğu ve doğrulanmış görev ayarları."""

import os
import re
import time
from decimal import Decimal, InvalidOperation

from apps.management import specialist_profiles
from apps.management.models import (
    DEEPSEEK, EMBEDDING, QWEN, ModelFault, completion_content, embedding_dimensions, from_environment, model_registry,
)
from apps.management.registry import now, transaction
from packages.compiler.model import canonical, identity
from packages.contracts import parse_json


ALIAS = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,125}")
ROLES = {"discovery": DEEPSEEK, "specialist": QWEN, "synthesis": DEEPSEEK,
         "verification": QWEN, "embedding": EMBEDDING}
EFFORTS = ("minimal", "low", "medium", "high", "xhigh")


def blocked_alias(alias):
    allowed = os.getenv("CORTEX_MANAGED_MODEL_ALLOWLIST")
    local_profile = model_registry().get(alias)
    return (alias.casefold().split("/")[-1] == "glm-5.3-flash-it"
            or local_profile is not None and not local_profile["enabled"]
            or allowed is not None and alias not in {item.strip() for item in allowed.split(",")})


def migrate_model_catalog(path):
    with transaction(path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS management_migration (version INTEGER PRIMARY KEY) STRICT")
        if db.execute("SELECT 1 FROM management_migration WHERE version=2").fetchone():
            return
        db.execute(
            "CREATE TABLE managed_model_catalog (id INTEGER PRIMARY KEY CHECK(id=1), gateway TEXT NOT NULL,"
            "models TEXT NOT NULL, metadata_status TEXT NOT NULL, checked_at TEXT NOT NULL) STRICT"
        )
        db.execute(
            "CREATE TABLE managed_model_role (role TEXT PRIMARY KEY, alias TEXT NOT NULL, effort TEXT,"
            "updated_at TEXT NOT NULL, updated_by TEXT NOT NULL) STRICT"
        )
        db.execute("INSERT INTO management_migration VALUES (2)")


def _integer(value, maximum):
    return value if type(value) is int and 0 < value <= maximum else None


def _nano(value):
    if type(value) not in (int, float, str) or len(str(value)) > 32:
        return None
    try:
        number = Decimal(str(value)) * 10**9
        return int(number) if number.is_finite() and 0 <= number <= 10**9 and number == number.to_integral_value() else None
    except InvalidOperation:
        return None


def _metadata(info):
    mode = info.get("mode")
    operation = "completion" if mode in ("chat", "completion") else "embedding" if mode == "embedding" else None
    params = info.get("supported_openai_params")
    efforts = info.get("supported_reasoning_efforts")
    supports_effort = operation == "completion" and isinstance(params, list) and "reasoning_effort" in params
    revision = info.get("revision")
    return {
        "operation": operation,
        "input_limit": _integer(info.get("max_input_tokens"), 2_000_000),
        "output_limit": _integer(info.get("max_output_tokens"), 2_000_000),
        "dimensions": _integer(info.get("output_vector_size", info.get("dimensions")), 8192),
        "prices": [_nano(info.get(name)) for name in (
            "input_cost_per_token", "output_cost_per_token", "cache_read_input_token_cost"
        )],
        "efforts": [value for value in EFFORTS if value in efforts] if supports_effort and isinstance(efforts, list) else [],
        "revision": revision if isinstance(revision, str) and re.fullmatch(r"[A-Za-z0-9_.-]{1,60}", revision) else None,
    }


def discover(client):
    names = sorted(client.available_models())
    if len(names) > 1000 or any(not ALIAS.fullmatch(alias) for alias in names):
        raise ModelFault("MODEL_RESPONSE_INVALID")
    records = {alias: [] for alias in names}
    status, metadata = client.model_information()
    for row in metadata:
        if not isinstance(row, dict) or not isinstance(row.get("model_name"), str):
            continue
        alias, info = row["model_name"], row.get("model_info")
        if alias in records and isinstance(info, dict):
            records[alias].append(_metadata(info))
    models = []
    for alias, found in records.items():
        detail = found[0] if found and all(row == found[0] for row in found[1:]) else _metadata({})
        if blocked_alias(alias):
            state = "BLOCKED"
        elif not found:
            state = "LISTED"
        else:
            state = "METADATA" if detail["operation"] else "UNKNOWN"
        models.append({"alias": alias, "status": state, **detail})
    return status, models


def refresh(path, *, factory=None):
    factory = factory or from_environment
    with factory("management") as client:
        gateway = client.gateway_id
        status, catalog = discover(client)
    with transaction(path) as db:
        with factory("management") as current:
            if current.gateway_id != gateway:
                raise ModelFault("MODEL_GATEWAY_CHANGED")
        previous = db.execute("SELECT models FROM managed_model_catalog WHERE id=1 AND gateway=?", (gateway,)).fetchone()
        if previous:
            verified = {item["alias"]: item for item in parse_json(previous["models"]) if item["status"] == "VERIFIED"}
            for row in catalog:
                before = verified.get(row["alias"])
                if before and before["verification_basis"] == identity(row) and row["status"] != "BLOCKED":
                    row.update(before)
        db.execute(
            "INSERT INTO managed_model_catalog VALUES(1,?,?,?,?) ON CONFLICT(id) DO UPDATE "
            "SET gateway=excluded.gateway,models=excluded.models,metadata_status=excluded.metadata_status,"
            "checked_at=excluded.checked_at", (gateway, canonical(catalog), status, now())
        )


def probe(path, alias, operation, *, factory=None):
    if not isinstance(alias, str) or not ALIAS.fullmatch(alias) or blocked_alias(alias):
        raise ModelFault("MODEL_ASSIGNMENT_UNAVAILABLE")
    if operation not in {"completion", "embedding"}:
        raise ModelFault("MODEL_ASSIGNMENT_INVALID")
    with transaction(path) as db:
        selection = db.execute("SELECT gateway,models FROM managed_model_catalog WHERE id=1").fetchone()
        models = parse_json(selection["models"]) if selection else []
        row = next((item for item in models if item["alias"] == alias and item["status"] != "BLOCKED"), None)
        if row is None or row["operation"] not in {None, operation}:
            raise ModelFault("MODEL_ASSIGNMENT_UNAVAILABLE")
        if row["status"] == "VERIFIED":
            return
    factory = factory or from_environment
    basis, started = identity(row), time.monotonic()
    with factory("management") as client:
        if client.gateway_id != selection["gateway"]:
            raise ModelFault("MODEL_GATEWAY_CHANGED")
        client.profiles = {alias: row | {"operation": operation}}
        if operation == "embedding":
            reply = client.call(alias, operation, {"input": ["Cortex sentetik bağlantı kontrolü"]})
            dimensions = embedding_dimensions(reply)
            if not 1 <= dimensions <= 8192 or row["dimensions"] not in {None, dimensions}:
                raise ModelFault("MODEL_DIMENSIONS_MISMATCH")
            details = {"dimensions": dimensions}
        else:
            reply = client.call(alias, operation, {
                "messages": [{"role": "user", "content": "Sentetik bağlantı kontrolü. Yalnızca OK yaz."}],
                "max_tokens": min(row["output_limit"] or 64, 64),
            })
            completion_content(reply, maximum=512)
            details = {}
    elapsed = int((time.monotonic() - started) * 1000)
    row.update(operation=operation, status="VERIFIED", verification_basis=basis, verified_at=now(),
               test_duration_ms=elapsed, **details)
    with transaction(path) as db:
        updated = db.execute("UPDATE managed_model_catalog SET models=? WHERE id=1 AND gateway=? AND models=?",
                             (canonical(models), selection["gateway"], selection["models"])).rowcount
        if not updated:
            raise ModelFault("MODEL_CATALOG_CHANGED")


def invalidate(path):
    with transaction(path) as db:
        db.execute("UPDATE managed_model_catalog SET models='[]',metadata_status='STALE' WHERE id=1")


def configuration(db):
    row = db.execute("SELECT * FROM managed_model_catalog WHERE id=1").fetchone()
    stored = {record["role"]: record for record in db.execute("SELECT role,alias,effort FROM managed_model_role")}
    roles = {role: {"alias": stored[role]["alias"], "effort": stored[role]["effort"]} if role in stored
             else {"alias": alias, "effort": None} for role, alias in ROLES.items()}
    specialists = specialist_profiles.profiles(db)
    for profile in specialists:
        roles["specialist:" + profile["key"]] = ({"alias": profile["alias"], "effort": profile["effort"]}
            if profile["alias"] is not None else roles["specialist"].copy())
    return {"models": parse_json(row["models"]) if row else [], "checked_at": row["checked_at"] if row else None,
            "metadata_status": row["metadata_status"] if row else None, "roles": roles,
            "specialist_profiles": specialists, "specialist_selectors": specialist_profiles.options()}


def _profile(models, role, alias, effort):
    selected = next((row for row in models if row["alias"] == alias), None)
    operation = "embedding" if role == "embedding" else "completion"
    if (not selected or blocked_alias(alias) or selected["status"] not in {"METADATA", "VERIFIED"} or selected["operation"] != operation
        or (operation == "embedding" and not selected["dimensions"])):
        raise ModelFault("MODEL_ASSIGNMENT_UNAVAILABLE")
    if effort is not None and effort not in selected["efforts"]:
        raise ModelFault("MODEL_EFFORT_UNSUPPORTED")
    return selected


def assign(path, role, alias, effort, actor):
    if not isinstance(alias, str) or not ALIAS.fullmatch(alias):
        raise ModelFault("MODEL_ASSIGNMENT_INVALID")
    with transaction(path) as db:
        config = configuration(db)
        _profile(config["models"], role, alias, effort)
        if role.startswith("specialist:"):
            key = role.split(":", 1)[1]
            profile = next((p for p in config["specialist_profiles"] if p["key"] == key), None)
            if profile is None:
                raise ModelFault("MODEL_ASSIGNMENT_INVALID")
            specialist_profiles.save(db, key, profile | {"alias": alias, "effort": effort,
                                     "expected_revision": profile["revision"]}, actor,
                                     lambda value, level: _profile(config["models"], role, value, level))
            return
        if role not in ROLES:
            raise ModelFault("MODEL_ASSIGNMENT_INVALID")
        other = {"synthesis": "verification", "verification": "synthesis"}.get(role)
        if other and config["roles"][other]["alias"] == alias:
            raise ModelFault("BUILD_MODEL_ROLES_INVALID")
        db.execute(
            "INSERT INTO managed_model_role VALUES(?,?,?,?,?) ON CONFLICT(role) DO UPDATE "
            "SET alias=excluded.alias,effort=excluded.effort,updated_at=excluded.updated_at,updated_by=excluded.updated_by",
            (role, alias, effort, now(), actor),
        )


def job_configuration(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='managed_model_catalog' AND type='table'").fetchone():
        return None
    catalog = db.execute("SELECT gateway FROM managed_model_catalog WHERE id=1").fetchone()
    if not catalog:
        return None
    config = configuration(db)
    model_profiles = {}
    active = [p for p in config["specialist_profiles"] if p["enabled"]]
    roles = {role: config["roles"][role] for role in ROLES}
    roles.update({"specialist:" + p["key"]: config["roles"]["specialist:" + p["key"]] for p in active})
    for role, choice in roles.items():
        alias = choice["alias"]
        model_profiles[alias] = {key: value for key, value in _profile(config["models"], role, alias, choice["effort"]).items()
                                 if key in {"alias", "operation", "input_limit", "output_limit", "dimensions",
                                            "prices", "efforts", "revision"}}
    snapshots = [p | roles["specialist:" + p["key"]] for p in active]
    return {"revision": identity(catalog["gateway"], roles, model_profiles, snapshots), "gateway": catalog["gateway"],
            "model_profiles": model_profiles, "efforts": {role: choice["effort"] for role, choice in roles.items()},
            "specialist_profiles": snapshots,
            **{role: roles[role]["alias"] for role in ROLES}}


def save_specialist(path, key, body, actor):
    with transaction(path) as db:
        config = configuration(db)
        return specialist_profiles.save(db, key, body, actor,
            lambda alias, effort: _profile(config["models"], "specialist", alias, effort))
