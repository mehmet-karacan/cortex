"""Yönetim Oracle profilleri, şema seçimi ve kaynak kaydı."""
import re
from contextlib import closing
from uuid import uuid4
import sqlite3

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from apps.management import oracle_metadata as oracle
from apps.management.connection_settings import require_secure_settings_channel
from apps.management.registry import ACTIVE_SOURCE, now, transaction, verify_project
from apps.management.settings import resolve, update_local_settings
from packages.compiler.ingest import SIGNATURE
from packages.compiler.model import canonical
from packages.contracts import parse_json

KIND = "oracle_metadata"
ERRORS = {
    "ORACLE_TARGET_REGISTRY_INVALID", "ORACLE_TARGET_REJECTED", "ORACLE_TARGET_UNRESOLVED",
    "ORACLE_METADATA_DENIED", "ORACLE_DDL_UNAVAILABLE", "ORACLE_METADATA_UNAVAILABLE", "ORACLE_CONNECTION_FAILED",
    "ORACLE_AUTH_REJECTED", "ORACLE_NETWORK_ENCRYPTION_REQUIRED", "ORACLE_TIMEOUT", "ORACLE_CANCELLED", "ORACLE_METADATA_LIMIT",
    "ORACLE_PROFILE_INVALID", "ORACLE_PROFILE_CHANGED", "ORACLE_SCOPE_INVALID", "ORACLE_SCOPE_OVERLAP",
    "SECRET_UNAVAILABLE", "LOCAL_SETTINGS_UNAVAILABLE", "PROCESS_OVERRIDE", "ORACLE_DRIVER_MODE_REJECTED",
    "ORACLE_SCHEMA_INACCESSIBLE", "ORACLE_SCOPE_EMPTY_OR_INACCESSIBLE",
    "ORACLE_METADATA_CHANGED", "ORACLE_SNAPSHOT_LIMIT", "ORACLE_SNAPSHOT_INTEGRITY_FAILED",
}


def migrate(path):
    with transaction(path) as db:
        if db.execute("SELECT 1 FROM management_migration WHERE version=6").fetchone():
            return
        db.execute("""CREATE TABLE oracle_profile (
          id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES project(id), target_key TEXT NOT NULL,
          target_fingerprint TEXT NOT NULL, label TEXT NOT NULL, secret_ref TEXT NOT NULL,
          resource_version INTEGER NOT NULL DEFAULT 1 CHECK(resource_version>0),
          created_by TEXT NOT NULL, created_at TEXT NOT NULL, updated_by TEXT NOT NULL, updated_at TEXT NOT NULL,
          UNIQUE(project_id,label)
        ) STRICT""")
        db.execute("INSERT INTO management_migration VALUES (6)")


def _profile(db, project, key):
    row = db.execute("SELECT * FROM oracle_profile WHERE project_id=? AND id=?", (project, key)).fetchone()
    if row is None:
        raise PermissionError("ORACLE_PROFILE_SCOPE_MISMATCH")
    return row


def profile_for_source(db, row):
    config = parse_json(row["config_json"])
    if config.get("acquisition") != KIND:
        return None
    return _profile(db, row["project_id"], config["oracle_profile_id"])


def target_for_profile(profile, project_code):
    target = oracle.get_target(profile["target_key"], project_code)
    if target.fingerprint != profile["target_fingerprint"]:
        raise ValueError("ORACLE_PROFILE_CHANGED")
    return target


def resolve_profile(profile, project_code):
    return target_for_profile(profile, project_code), resolve(profile["secret_ref"])


def _label(value):
    value = value.strip()
    if not oracle.safe_text(value, 128) or SIGNATURE.search(value) or re.search(r"https?://", value, re.I):
        raise ValueError("ORACLE_PROFILE_INVALID")
    return value


def _scope(config):
    return config["schemas"], config["object_types"], config.get("object_name")


def read_revision(row, profile, project_code):
    target, password = resolve_profile(profile, project_code)
    return oracle.observation(target, password, *_scope(parse_json(row["config_json"])))


def acquire(row, profile, project_code, stopped, *, checkpoint=None):
    target, password = resolve_profile(profile, project_code)
    return oracle.acquire(target, password, *_scope(parse_json(row["config_json"])), stopped, checkpoint=checkpoint)


def _save_profile(path, actor, projects, project, body, key=None):
    label = _label(body["label"])
    secret = body.get("password")
    reference_requested = body.get("use_configured_secret", False)
    if secret is not None and (not oracle.safe_text(secret, 4096) or reference_requested):
        raise ValueError("ORACLE_PROFILE_INVALID")
    with transaction(path) as db:
        code = verify_project(db, project, projects)["code"]
        previous = _profile(db, project, key) if key else None
        conflict = db.execute("SELECT 1 FROM oracle_profile WHERE project_id=? AND label=? AND id!=?",
                              (project, label, key or "")).fetchone()
        if conflict:
            raise ValueError("ORACLE_PROFILE_LABEL_CONFLICT")
        target = oracle.get_target(body["target_key"], code)
        if previous and (body.get("expected_version") != previous["resource_version"] or
                         target.key != previous["target_key"]):
            raise ValueError("ORACLE_PROFILE_CHANGED")
        key = key or str(uuid4())
        ref = "env:CORTEX_ORACLE_" + key.replace("-", "").upper() + "_PASSWORD"
        stamp = now()
        if reference_requested:
            if target.secret_ref is None:
                raise ValueError("ORACLE_PROFILE_INVALID")
            ref = target.secret_ref
            resolve(ref)
        elif secret is None:
            if previous is None:
                raise ValueError("ORACLE_PROFILE_INVALID")
            ref = previous["secret_ref"]
        if previous:
            db.execute("UPDATE oracle_profile SET label=?,secret_ref=?,target_fingerprint=?,resource_version=resource_version+1,"
                       "updated_by=?,updated_at=? WHERE id=?", (label, ref, target.fingerprint, actor, stamp, key))
            db.execute("DELETE FROM source_observation WHERE source_id IN (SELECT id FROM source_config "
                       "WHERE project_id=? AND json_extract(config_json,'$.oracle_profile_id')=?)", (project, key))
        else:
            db.execute("INSERT INTO oracle_profile VALUES(?,?,?,?,?,?,1,?,?,?,?)",
                       (key, project, target.key, target.fingerprint, label, ref, actor, stamp, actor, stamp))
        if secret is not None:
            update_local_settings({ref[4:]: secret})
        db.execute("INSERT INTO audit_event VALUES (?,?,'oracle_profile_save','oracle_profile',?,'SUCCEEDED','{}',?)",
                   (str(uuid4()), actor, key, stamp))
        return key


def _public(profile):
    return {field: profile[field] for field in ("id","label","target_key","resource_version","created_by","created_at",
                                                 "updated_by","updated_at")}


def _source_scope(db, project, profile, body, code, exclude):
    target = target_for_profile(profile, code)
    schemas, kinds, name = oracle.scope_values(target, body["schemas"], body.get("object_types", oracle.SELECTABLE), body.get("object_name"))
    for row in db.execute(
        f"SELECT s.id,s.config_json FROM source_config s WHERE s.project_id=? AND {ACTIVE_SOURCE} "
        "AND json_extract(s.config_json,'$.acquisition')=? AND s.id!=?", (project, KIND, exclude or "")):
        other = parse_json(row["config_json"])
        other_profile = _profile(db, project, other["oracle_profile_id"])
        other_name = other.get("object_name")
        if (other_profile["target_key"] == profile["target_key"] and set(schemas).intersection(other["schemas"])
            and set(kinds).intersection(other["object_types"]) and (name is None or other_name is None or name == other_name)):
            raise ValueError("ORACLE_SCOPE_OVERLAP")
    return schemas, kinds, name


def _save_source(path, user, project, body, key=None, expected=None):
    with transaction(path) as db:
        code = verify_project(db, project, user.projects)["code"]
        profile = _profile(db, project, body["oracle_profile_id"])
        schemas, kinds, name = _source_scope(db, project, profile, body, code, key)
        identifier = key or str(uuid4())
        config = {"acquisition": KIND, "display_name": _label(body["display_name"]),
                  "oracle_profile_id": profile["id"], "schemas": schemas, "object_types": kinds,
                  "object_name": name, "check_minutes": body.get("check_minutes"),
                  "binding_namespace": "oracle:" + identifier, "source_category": "database"}
        stamp = now()
        if key:
            changed = db.execute("UPDATE source_config SET config_json=?,resource_version=resource_version+1,updated_by=?,updated_at=? "
                                 "WHERE id=? AND project_id=? AND resource_version=? AND json_extract(config_json,'$.acquisition')=?",
                                 (canonical(config), user.subject, stamp, key, project, expected, KIND)).rowcount
            if changed != 1:
                raise ValueError("VERSION_CONFLICT")
        else:
            source = "oracle-" + identifier
            db.execute("INSERT INTO source_config(id,project_id,source_key,kind,component_id,config_json,auto_build,"
                       "required_for_publish,created_by,created_at,updated_by,updated_at) "
                       "VALUES(?,?,?,'ddl_export',?,?,0,1,?,?,?,?)",
                       (identifier, project, source, source, canonical(config), user.subject, stamp, user.subject, stamp))
        return identifier


def register(app, path, authorized, payload, origin, source_result):
    def read():
        db = sqlite3.connect(path)
        db.row_factory = sqlite3.Row
        return closing(db)

    def fault(exc):
        code = str(exc)
        if code in {"VERSION_CONFLICT", "ORACLE_PROFILE_CHANGED", "ORACLE_SCOPE_OVERLAP", "ORACLE_PROFILE_LABEL_CONFLICT"}:
            return HTTPException(409, code)
        return HTTPException(422, code if code in ERRORS else "ORACLE_METADATA_UNAVAILABLE")

    def private_result(body):
        return JSONResponse(body, headers={"Cache-Control": "no-store"})

    @app.get("/api/v1/oracle/targets")
    def targets(request: Request, project_id: str):
        user = authorized(request, "source:manage")
        with read() as db:
            project = verify_project(db, project_id, user.projects)["code"]
        try:
            return private_result({"items": [target.public() for target in oracle.target_registry().values()
                                              if target.project == project]})
        except (ValueError, OSError) as exc:
            raise fault(exc) from None

    @app.get("/api/v1/oracle/profiles")
    def profiles(request: Request, project_id: str):
        user = authorized(request, "source:manage")
        with read() as db:
            verify_project(db, project_id, user.projects)
            return private_result({"items": [_public(row) for row in db.execute(
                "SELECT * FROM oracle_profile WHERE project_id=? ORDER BY label,id", (project_id,))]})

    @app.post("/api/v1/oracle/profiles", status_code=201)
    @app.put("/api/v1/oracle/profiles/{key}")
    async def save_profile(request: Request, project_id: str, key: str | None = None):
        user, body = authorized(request, "source:manage"), await payload(request, "OracleProfileInput")
        require_secure_settings_channel(request, origin)
        try:
            identifier = await run_in_threadpool(_save_profile, path, user.subject, user.projects, project_id, body, key)
        except (ValueError, OSError) as exc:
            raise fault(exc) from None
        with read() as db:
            return _public(_profile(db, project_id, identifier))

    @app.post("/api/v1/oracle/profiles/{key}/inspect")
    def inspect_profile(request: Request, project_id: str, key: str):
        user = authorized(request, "source:manage")
        with read() as db:
            project = verify_project(db, project_id, user.projects)["code"]
            profile = _profile(db, project_id, key)
        try:
            result = oracle.inspect_target(*resolve_profile(profile, project))
        except (ValueError, OSError) as exc:
            raise fault(exc) from None
        return private_result(result | {"status": "PASS" if result["schemas"] else "ORACLE_SCHEMA_INACCESSIBLE"})

    @app.post("/api/v1/sources/oracle", status_code=201)
    @app.put("/api/v1/sources/oracle/{key}")
    async def save_source(request: Request, project_id: str, key: str | None = None):
        user, body = authorized(request, "source:manage"), await payload(request, "OracleSourceInput")
        expected = request.headers.get("if-match", "").strip('"')
        try:
            identifier = _save_source(path, user, project_id, body, key, int(expected) if expected.isdecimal() else None)
        except (ValueError, OSError) as exc:
            raise fault(exc) from None
        return source_result(identifier)
