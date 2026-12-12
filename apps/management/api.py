import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import jwt
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from jsonschema import Draft202012Validator

from apps.management.catalog import PACKAGE_ERRORS, candidate_catalog, package_difference, read_catalog
from apps.management.build_models import BuildPolicy
from apps.management.events import job_events
from apps.management.embedding_preview import enqueue_preview, read_preview
from apps.management.imports import import_source
from apps.management.models import DEEPSEEK, EMBEDDING, PRICE, QWEN, ModelFault, environment_configured, model_price, model_registry
from apps.management.pipeline import load_bitbucket, queue_build, source_revision
from apps.management.publication import approve
from apps.management.queue import Queue
from apps.management.registry import (
    ACTIVE_SOURCE, CREDENTIAL, KEY, PROJECT_CODE, REPO, default_source_component, new_connection, new_git_source,
    new_project, now, transaction,
    verify_project,
)
from packages.compiler.ingest import relative_path
from packages.contracts import read_contract, read_manifest

CONTRACT = read_contract("yonetim-api.openapi.json")
SCHEMAS = CONTRACT["components"]["schemas"]
AUDIT = "created_by,created_at,updated_by,updated_at"
RECORDS = {
    "sources": f"s.id,s.project_id,s.source_key,s.component_id,s.kind,s.connection_profile_id,s.repository_ref,"
               f"s.default_branch,s.subpath,s.input_handle,s.credential_ref,s.auto_build,s.required_for_publish,"
               f"s.resource_version,{','.join('s.' + field for field in AUDIT.split(','))},"
               "COALESCE(s.repository_ref,json_extract(s.config_json,'$.filename'),s.source_key) AS source_name,"
               "(SELECT i.revision FROM source_snapshot_item i JOIN source_snapshot ss ON ss.id=i.source_snapshot_id "
               "WHERE i.source_config_id=s.id ORDER BY ss.created_at DESC LIMIT 1) AS last_observed_revision",
    "jobs": f"s.id,s.project_id,s.source_snapshot_id,s.status,s.stage,s.completed_units,s.total_units,s.error_code,"
            f"{','.join('s.' + field for field in AUDIT.split(','))},"
            "(SELECT max(id) FROM job_event e WHERE e.job_id=s.id) AS last_event_id",
    "connections": "s.id,s.project_id,s.label,s.server_profile,s.authentication,s.last_test_status,s.resource_version,"
                   f"{','.join('s.' + field for field in AUDIT.split(','))},1 AS configured",
    "packages": "s.id,s.package_id,s.project_id,s.source_snapshot_id,s.manifest_sha256,s.status,s.created_at",
    "activations": "s.id,s.build_artifact_id,s.project_id,s.environment_key,s.application_release_id,s.status,"
                   f"{','.join('s.' + field for field in AUDIT.split(','))},s.runtime_receipt_sha256,"
                   "(SELECT a.package_id FROM build_artifact a WHERE a.id=s.build_artifact_id) AS package_id",
}
TABLES = dict(sources="source_config", jobs="job", connections="connection_profile",
              packages="build_artifact", activations="deployment_record")


@dataclass(frozen=True)
class Principal:
    subject: str
    scopes: frozenset
    projects: frozenset


def session_identity(issuer, audience, public_key, algorithm="RS256"):
    if algorithm not in {"RS256", "EdDSA"}:
        raise ValueError("IDENTITY_CONFIG_INVALID")

    def accept(token):
        try:
            if not token or len(token) > 16384:
                return None
            data = jwt.decode(token, public_key, algorithms=[algorithm], audience=audience, issuer=issuer,
                              options={"require": ["sub", "iss", "aud", "exp"], "strict_aud": True})
            scope = frozenset(data["scope"].split())
            if not 1 <= len(data["sub"]) <= 128:
                return None
            projects = frozenset(value[8:] for value in scope if value.startswith("project:") and PROJECT_CODE.fullmatch(value[8:]))
            return Principal(data["sub"], scope, projects)
        except (jwt.PyJWTError, TypeError, ValueError, KeyError, AttributeError):
            return None
    return accept


def as_row(row):
    value = dict(row)
    for field in ("configured", "auto_build", "required_for_publish"):
        if field in value:
            value[field] = bool(value[field])
    return value


def create_app(path, workspace, authenticate, *, origin, assets=None, current_catalog=None, deployment=None):
    queue = Queue(path)
    app = FastAPI(title="Cortex Yönetim", docs_url=None, redoc_url=None, openapi_url=None)

    def authorized(request, scope):
        header = request.headers.get("authorization", "")
        token = header.removeprefix("Bearer ") if header.startswith("Bearer ") else request.cookies.get("cortex_session")
        identity = authenticate(token)
        if identity is None:
            raise HTTPException(401, "AUTH_REQUIRED")
        if scope not in identity.scopes:
            raise HTTPException(403, "SCOPE_REQUIRED")
        if request.method in {"POST", "PUT", "DELETE"} and request.headers.getlist("origin") != [origin]:
            raise HTTPException(403, "ORIGIN_REJECTED")
        return identity

    @app.exception_handler(HTTPException)
    async def forbidden(_request, exception):
        return JSONResponse({"error": {"code": exception.detail, "message": "İşlem tamamlanamadı.",
                                      "request_id": str(uuid4())}}, status_code=exception.status_code)

    @app.exception_handler(PermissionError)
    async def denied(request, _exception):
        return await forbidden(request, HTTPException(403, "PROJECT_SCOPE_MISMATCH"))

    @app.exception_handler(ValueError)
    async def invalid(request, _exception):
        return await forbidden(request, HTTPException(422, "INPUT_OR_DEPENDENCY_REJECTED"))

    @app.exception_handler(sqlite3.IntegrityError)
    async def conflict(request, _exception):
        return await forbidden(request, HTTPException(409, "RECORD_CONFLICT"))

    async def payload(request, name):
        from packages.contracts import parse_json
        body = bytearray()
        async for block in request.stream():
            if len(body) + len(block) > 65536:
                raise HTTPException(413, "INPUT_LIMIT")
            body.extend(block)
        parsed = parse_json(body)
        if not Draft202012Validator(SCHEMAS[name]).is_valid(parsed):
            raise HTTPException(422, "INPUT_INVALID")
        return parsed

    def read_db():
        db = sqlite3.connect(path)
        db.row_factory = sqlite3.Row
        return closing(db)

    def list_item(resource, row):
        value = as_row(row)
        if resource == "activations":
            value.pop("project_id")
            value.pop("build_artifact_id")
        if resource == "packages":
            candidate = workspace / "packages" / value["package_id"] / "manifest.json"
            manifest = read_manifest(candidate)
            value.update(production_status=manifest["source_snapshot"]["production_status"],
                         application_release_id=manifest["compatibility"]["application_release_id"],
                         activation_allowed=manifest["compatibility"]["activation_allowed"],
                         blocking_issues=manifest["coverage"]["known_limitations"])
        return value

    @app.get("/api/v1/projects")
    def projects(request: Request):
        user = authorized(request, "project:read")
        with read_db() as db:
            rows = db.execute("SELECT * FROM project WHERE code IN (SELECT value FROM json_each(?)) ORDER BY code",
                              (json.dumps(sorted(user.projects)),))
            return {"items": [as_row(row) for row in rows], "next_cursor": None}

    @app.post("/api/v1/projects", status_code=201)
    async def add_project(request: Request):
        user, body = authorized(request, "project:manage"), await payload(request, "ProjectInput")
        with transaction(path) as db:
            key = new_project(db, body["code"], body["display_name"], user.subject, user.projects)
            return as_row(verify_project(db, key, user.projects))

    @app.put("/api/v1/projects/{project_id}")
    async def update_project(request: Request, project_id: str):
        user, body = authorized(request, "project:manage"), await payload(request, "ProjectInput")
        with transaction(path) as db:
            existing = verify_project(db, project_id, user.projects)
            if body["code"] != existing["code"] or request.headers.get("if-match", "").strip('"') != str(
                existing["resource_version"]
            ):
                raise HTTPException(409, "VERSION_CONFLICT")
            db.execute("UPDATE project SET display_name=?,resource_version=resource_version+1,updated_by=?,updated_at=? "
                       "WHERE id=?", (body["display_name"], user.subject, now(), project_id))
            return as_row(verify_project(db, project_id, user.projects))

    def route_list(resource, permission):
        source_filter = f" AND {ACTIVE_SOURCE}" if resource == "sources" else ""
        def get_rows(request: Request, project_id: str, cursor: str | None = None, limit: int = 25):
            user = authorized(request, permission)
            if not 1 <= limit <= 100 or (cursor and not re.fullmatch(r"[0-9a-f-]{36}", cursor)):
                raise HTTPException(400, "CURSOR_INVALID")
            with read_db() as db:
                verify_project(db, project_id, user.projects)
                rows = db.execute(
                    f"SELECT {RECORDS[resource]} FROM {TABLES[resource]} s "
                    f"WHERE s.project_id=? AND (s.id>? OR ? IS NULL){source_filter} ORDER BY s.id LIMIT ?",
                    (project_id, cursor, cursor, limit+1),
                ).fetchall()
                return {"items": [list_item(resource, row) for row in rows[:limit]],
                        "next_cursor": rows[limit-1]["id"] if len(rows) > limit else None}
        app.add_api_route("/api/v1/" + resource, get_rows, methods=["GET"], name=f"{resource}_list")

    for resource, permission in (
        ("sources", "source:read"), ("connections", "source:manage"), ("jobs", "job:read"),
        ("packages", "package:read"), ("activations", "package:read"),
    ):
        route_list(resource, permission)

    @app.post("/api/v1/connections", status_code=201)
    async def add_connection(request: Request):
        user, body = authorized(request, "source:manage"), await payload(request, "ConnectionInput")
        if body.get("secret_value") is not None or body["server_profile"] != "kurum-bitbucket":
            raise HTTPException(422, "CONNECTION_PROFILE_INVALID")
        with transaction(path) as db:
            key = new_connection(db, body["project_id"], user.subject, user.projects, label=body["label"],
                                 server_profile=body["server_profile"], auth=body["authentication"],
                                 reference=body.get("secret_ref") or f"env:{CREDENTIAL[body['authentication']]}")
            return as_row(db.execute(f"SELECT {RECORDS['connections']} FROM connection_profile s WHERE s.id=?",
                                     (key,)).fetchone())

    @app.post("/api/v1/sources", status_code=201)
    async def add_source(request: Request):
        user, body = authorized(request, "source:manage"), await payload(request, "SourceInput")
        project, kind, timestamp = body["project_id"], body["kind"], now()
        subpath = body["subpath"] if body["subpath"] == "." else relative_path(body["subpath"])
        inferred = default_source_component(kind, body.get("repository_ref"), subpath)
        component = body.get("component_id") or inferred
        source_key = body.get("source_key") or f"kaynak-{uuid4().hex}"
        if body.get("credential_ref") or body.get("input_handle") and kind == "git":
            raise ValueError("SOURCE_INPUT_INVALID")
        with transaction(path) as db:
            verified = verify_project(db, project, user.projects)
            if verified["code"] != "gpu" and (component.casefold().startswith("partner") or inferred.startswith("partner")):
                raise PermissionError("COMPONENT_PROJECT_MISMATCH")
            if kind == "git":
                key = new_git_source(db, project, user.subject, user.projects, profile=body.get("connection_profile_id"),
                                     key=source_key, component=component, repository=body.get("repository_ref") or "")
                db.execute("UPDATE source_config SET default_branch=?,subpath=?,auto_build=?,required_for_publish=?,config_json=? "
                           "WHERE id=?", (body.get("default_branch"), subpath, body["auto_build"],
                                          body["required_for_publish"], json.dumps({"binding_namespace": body.get("binding_namespace")}), key))
            else:
                if subpath != "." or body.get("connection_profile_id") or body.get("repository_ref"):
                    raise ValueError("SOURCE_INPUT_INVALID")
                imported = db.execute(
                    "SELECT * FROM import_receipt WHERE id=? AND project_id=? AND kind=? AND status='VALIDATED'",
                    (body.get("input_handle"), project, kind),
                ).fetchone()
                if imported is None:
                    raise PermissionError("IMPORT_PROJECT_MISMATCH")
                if not KEY.fullmatch(source_key) or not KEY.fullmatch(component):
                    raise ValueError("SOURCE_CONFIG_INVALID")
                key = str(uuid4())
                db.execute(
                    "INSERT INTO source_config (id,project_id,source_key,kind,component_id,input_handle,config_json,"
                    "auto_build,required_for_publish,created_by,created_at,updated_by,updated_at) VALUES "
                    "(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (key, project, source_key, kind, component, imported["id"],
                     json.dumps({"filename": imported["relative_path"], "binding_namespace": body.get("binding_namespace")}),
                     body["auto_build"], body["required_for_publish"],
                     user.subject, timestamp, user.subject, timestamp),
                )
            return as_row(db.execute(f"SELECT {RECORDS['sources']} FROM source_config s WHERE s.id=?", (key,)).fetchone())

    @app.post("/api/v1/imports", status_code=202)
    async def upload(request: Request):
        from starlette.concurrency import run_in_threadpool
        from starlette.datastructures import UploadFile
        user = authorized(request, "source:manage")
        length = request.headers.getlist("content-length")
        if len(length) != 1 or not length[0].isascii() or not length[0].isdecimal() or len(length[0]) > 10:
            raise HTTPException(411, "CONTENT_LENGTH_REQUIRED")
        if int(length[0]) > 129 * 1024 * 1024:
            raise HTTPException(413, "IMPORT_RESOURCE_LIMIT")
        async with request.form(max_files=1, max_fields=2) as form:
            file, project_id, kind = form.get("file"), form.get("project_id"), form.get("kind")
            if not isinstance(file, UploadFile) or not isinstance(project_id, str) or not isinstance(kind, str):
                raise HTTPException(422, "IMPORT_INPUT_INVALID")
            receipt, _ = await run_in_threadpool(
                import_source, path, workspace / "quarantine", project_id, user.subject, user.projects,
                kind, file.filename or "", file.file,
            )
        with read_db() as db:
            row = db.execute("SELECT content_sha256,bytes FROM import_receipt WHERE id=?", (receipt,)).fetchone()
            return dict(input_handle=receipt, sha256=row[0], bytes=row[1], status="QUARANTINED")

    @app.put("/api/v1/sources/{source_id}")
    async def update_source(request: Request, source_id: str):
        user, body = authorized(request, "source:manage"), await payload(request, "SourceInput")
        project = body["project_id"]
        with transaction(path) as db:
            verified = verify_project(db, project, user.projects)
            existing = db.execute(f"SELECT * FROM source_config s WHERE id=? AND project_id=? AND {ACTIVE_SOURCE}",
                                  (source_id, project)).fetchone()
            if existing is None:
                raise PermissionError("SOURCE_PROJECT_MISMATCH")
            if request.headers.get("if-match", "").strip('"') != str(existing["resource_version"]):
                raise HTTPException(409, "VERSION_CONFLICT")
            component = body.get("component_id", existing["component_id"])
            if (body["kind"] != existing["kind"] or body.get("source_key", existing["source_key"]) != existing["source_key"]
                or body.get("credential_ref")):
                raise ValueError("SOURCE_INPUT_INVALID")
            if not KEY.fullmatch(component) or component.casefold().startswith("partner") and verified["code"] != "gpu":
                raise ValueError("COMPONENT_PROJECT_MISMATCH")
            subpath = body["subpath"] if body["subpath"] == "." else relative_path(body["subpath"])
            namespace = body.get("binding_namespace", json.loads(existing["config_json"]).get("binding_namespace"))
            if body["kind"] == "git":
                profile = body.get("connection_profile_id")
                repository = body.get("repository_ref") or ""
                if not REPO.fullmatch(repository) or repository.split("/")[1] in {".", ".."}:
                    raise ValueError("SOURCE_CONFIG_INVALID")
                connection = db.execute("SELECT 1 FROM connection_profile WHERE id=? AND project_id=?",
                                        (profile, project)).fetchone()
                if not connection or body.get("input_handle"):
                    raise PermissionError("CONNECTION_PROJECT_MISMATCH")
                if default_source_component("git", repository, subpath).startswith("partner") and verified["code"] != "gpu":
                    raise PermissionError("COMPONENT_PROJECT_MISMATCH")
                handle, config = None, {"binding_namespace": namespace}
            else:
                profile, repository = None, None
                handle = body.get("input_handle")
                receipt = db.execute(
                    "SELECT relative_path FROM import_receipt WHERE id=? AND project_id=? AND kind=? AND status='VALIDATED'",
                    (handle, project, existing["kind"]),
                ).fetchone()
                if not receipt or subpath != ".":
                    raise PermissionError("IMPORT_PROJECT_MISMATCH")
                config = {"filename": receipt["relative_path"], "binding_namespace": namespace}
            db.execute(
                "UPDATE source_config SET component_id=?,connection_profile_id=?,input_handle=?,repository_ref=?,"
                "default_branch=?,subpath=?,config_json=?,auto_build=?,required_for_publish=?,updated_by=?,updated_at=?,"
                "resource_version=resource_version+1 WHERE id=?",
                (component, profile, handle, repository, body.get("default_branch"), subpath, json.dumps(config),
                 body["auto_build"], body["required_for_publish"], user.subject, now(), source_id),
            )
            return as_row(db.execute(f"SELECT {RECORDS['sources']} FROM source_config s WHERE s.id=?", (source_id,)).fetchone())

    @app.delete("/api/v1/sources/{source_id}")
    def remove_source(request: Request, source_id: str, project_id: str):
        user = authorized(request, "source:manage")
        with transaction(path) as db:
            verify_project(db, project_id, user.projects)
            row = db.execute(f"SELECT resource_version FROM source_config s WHERE id=? AND project_id=? AND {ACTIVE_SOURCE}",
                             (source_id, project_id)).fetchone()
            if row is None:
                raise PermissionError("SOURCE_PROJECT_MISMATCH")
            if request.headers.get("if-match", "").strip('"') != str(row[0]):
                raise HTTPException(409, "VERSION_CONFLICT")
            db.execute("UPDATE source_config SET config_json=json_set(config_json,'$.removed',1),auto_build=0,"
                       "required_for_publish=0,resource_version=resource_version+1,updated_by=?,updated_at=? "
                       "WHERE id=? AND project_id=?", (user.subject, now(), source_id, project_id))
        return {"removed": True}

    @app.get("/api/v1/sources/{source_id}/check")
    def check_source(request: Request, source_id: str, project_id: str):
        user = authorized(request, "source:manage")
        with read_db() as db:
            verify_project(db, project_id, user.projects)
            row = db.execute("SELECT s.*,r.content_sha256 AS upload_checksum FROM source_config s "
                             "LEFT JOIN import_receipt r ON s.input_handle=r.id AND r.project_id=s.project_id AND r.status='VALIDATED' "
                             f"WHERE s.id=? AND s.project_id=? AND {ACTIVE_SOURCE}", (source_id, project_id)).fetchone()
            if row is None:
                raise PermissionError("SOURCE_PROJECT_MISMATCH")
            previous = db.execute("SELECT i.revision FROM source_snapshot_item i JOIN source_snapshot s ON s.id=i.source_snapshot_id "
                                  "WHERE i.source_config_id=? AND s.project_id=? ORDER BY s.created_at DESC LIMIT 1",
                                  (source_id, project_id)).fetchone()
            profile = db.execute("SELECT * FROM connection_profile WHERE id=? AND project_id=?",
                                 (row["connection_profile_id"], project_id)).fetchone() if row["kind"] == "git" else None
        try:
            revision = source_revision(row, profile)
        except (ValueError, OSError):
            return {"status": "UNAVAILABLE"}
        return {"status": "NOT_BUILT" if previous is None else "UNCHANGED" if previous[0] == revision else "CHANGED"}

    @app.post("/api/v1/connections/{connection_id}/test")
    def test_connection(request: Request, connection_id: str):
        user = authorized(request, "source:manage")
        with read_db() as db:
            profile = db.execute("SELECT * FROM connection_profile WHERE id=?", (connection_id,)).fetchone()
            if not profile:
                raise PermissionError("CONNECTION_PROJECT_MISMATCH")
            verify_project(db, profile["project_id"], user.projects)
            source = db.execute(f"SELECT repository_ref FROM source_config s WHERE connection_profile_id=? "
                                f"AND project_id=? AND {ACTIVE_SOURCE} ORDER BY id LIMIT 1",
                                (connection_id, profile["project_id"])).fetchone()
        status = "NOT_RUN"
        if source:
            try:
                connection = load_bitbucket(profile)
            except (ValueError, OSError):
                connection = None
            if connection:
                try:
                    with connection:
                        connection.pin(source[0])
                    status = "PASS"
                except (ValueError, OSError):
                    status = "FAIL"
        with transaction(path) as db:
            db.execute("UPDATE connection_profile SET last_test_status=?,updated_by=?,updated_at=? WHERE id=?",
                       (status, user.subject, now(), connection_id))
        if status == "NOT_RUN":
            raise HTTPException(503, "CONNECTION_UNAVAILABLE")
        return {"status": status, "code": f"CONNECTION_{status}", "checked_at": now(),
                "message": "Bağlantı kuruldu." if status == "PASS" else "Bağlantı kurulamadı."}

    @app.get("/api/v1/sources/{source_id}/branches")
    def source_branches(request: Request, source_id: str, cursor: int = 0):
        user = authorized(request, "source:read")
        with read_db() as db:
            source = db.execute(f"SELECT * FROM source_config s WHERE id=? AND kind='git' AND {ACTIVE_SOURCE}", (source_id,)).fetchone()
            if not source:
                raise PermissionError("SOURCE_PROJECT_MISMATCH")
            verify_project(db, source["project_id"], user.projects)
            profile = db.execute("SELECT * FROM connection_profile WHERE id=? AND project_id=?",
                                 (source["connection_profile_id"], source["project_id"])).fetchone()
        if not profile:
            raise HTTPException(503, "CONNECTION_UNAVAILABLE")
        try:
            with load_bitbucket(profile) as remote:
                return remote.branches(source["repository_ref"], cursor)
        except (ValueError, OSError):
            raise HTTPException(503, "CONNECTION_UNAVAILABLE") from None

    def job_state(job_id, user):
        with read_db() as db:
            queue._select(db, job_id, user.projects)
            return as_row(db.execute(f"SELECT {RECORDS['jobs']} FROM job s WHERE s.id=?", (job_id,)).fetchone())

    @app.get("/api/v1/jobs/{job_id}")
    def job(request: Request, job_id: str):
        return job_state(job_id, authorized(request, "job:read"))

    @app.post("/api/v1/jobs", status_code=202)
    async def add_job(request: Request):
        user, body = authorized(request, "job:create"), await payload(request, "JobInput")
        if body.get("requested_release_id"):
            raise HTTPException(409, "RELEASE_RECEIPT_REQUIRED")
        request_key = request.headers.get("idempotency-key")
        if request_key and not KEY.fullmatch(request_key):
            raise HTTPException(422, "INPUT_INVALID")
        key = queue_build(queue, body["project_id"], body["source_ids"], body["build_mode"], request_key,
                          actor=user.subject, project_codes=user.projects)
        with read_db() as db:
            return as_row(db.execute(f"SELECT {RECORDS['jobs']} FROM job s WHERE s.id=?", (key,)).fetchone())

    @app.post("/api/v1/jobs/{job_id}/cancel", status_code=202)
    def cancel(request: Request, job_id: str):
        user = authorized(request, "job:cancel")
        queue.transition(job_id, user.subject, user.projects, "cancel")
        return job_state(job_id, user)

    @app.post("/api/v1/projects/{project_id}/embedding-preview", status_code=202)
    def start_embedding_preview(request: Request, project_id: str):
        user = authorized(request, "job:create")
        authorized(request, "usage:read")
        request_key = request.headers.get("idempotency-key")
        if request_key and not KEY.fullmatch(request_key):
            raise HTTPException(422, "INPUT_INVALID")
        job_id = enqueue_preview(queue, user, project_id, request_key)
        return job_state(job_id, user)

    @app.get("/api/v1/jobs/{job_id}/embedding-preview")
    def embedding_preview(request: Request, job_id: str):
        user = authorized(request, "usage:read")
        with read_db() as db:
            preview = read_preview(db, queue, job_id, user.projects)
        if preview is None:
            raise HTTPException(404, "EMBEDDING_PREVIEW_NOT_FOUND")
        return preview

    @app.post("/api/v1/jobs/{job_id}/resume", status_code=202)
    def resume(request: Request, job_id: str):
        user = authorized(request, "job:create")
        queue.transition(job_id, user.subject, user.projects, "resume")
        return job_state(job_id, user)

    @app.get("/api/v1/jobs/{job_id}/events")
    def events(request: Request, job_id: str):
        user = authorized(request, "job:read")
        return job_events(queue, request, job_id, user.projects, reauthorize=lambda: authorized(request, "job:read"))

    @app.get("/api/v1/jobs/{job_id}/model-calls")
    def model_calls(request: Request, job_id: str, limit: int = 25, cursor: int = 0):
        user = authorized(request, "usage:read")
        if not 1 <= limit <= 100 or not 0 <= cursor <= 100000:
            raise HTTPException(400, "CURSOR_INVALID")
        with read_db() as db:
            queue._select(db, job_id, user.projects)
            rows = db.execute(
                "SELECT c.id,c.task_id,c.attempt_no,c.model_alias,c.operation,c.status,c.input_tokens,c.output_tokens,"
                "'Yönetim' AS call_profile,t.kind AS task_role,"
                "c.cached_input_tokens,c.reasoning_tokens,c.usage_status,c.cost_nano_usd,c.cost_status,c.duration_ms,"
                "c.started_at,c.finished_at FROM model_call c JOIN task t ON c.task_id=t.id "
                "WHERE t.job_id=? ORDER BY c.started_at,c.id LIMIT ? OFFSET ?", (job_id, limit+1, cursor),
            ).fetchall()
            return {"items": [as_row(row) for row in rows[:limit]],
                    "next_cursor": str(cursor+limit) if len(rows) > limit else None}

    @app.get("/api/v1/build-metrics")
    def build_metrics(request: Request, project_id: str):
        user = authorized(request, "job:read")
        can_read_cost = "usage:read" in user.scopes
        with read_db() as db:
            verify_project(db, project_id, user.projects)
            rows = db.execute(
                "WITH recent AS (SELECT id,created_at FROM job WHERE project_id=? AND status='SUCCEEDED' "
                "AND source_snapshot_id IS NOT NULL ORDER BY created_at DESC,id DESC LIMIT 8) "
                "SELECT r.id,r.created_at,CAST(round((julianday((SELECT max(emitted_at) FROM job_event "
                "WHERE job_id=r.id AND event_type='completed'))-julianday((SELECT min(emitted_at) FROM job_event "
                "WHERE job_id=r.id AND event_type='started')))*86400000) AS INTEGER) AS duration_ms, "
                "CASE WHEN ? AND count(c.id)>0 AND count(c.cost_nano_usd)=count(c.id) THEN sum(c.cost_nano_usd) END AS cost_nano_usd "
                "FROM recent r LEFT JOIN task t ON t.job_id=r.id LEFT JOIN model_call c ON c.task_id=t.id "
                "GROUP BY r.id,r.created_at ORDER BY r.created_at,r.id", (project_id, can_read_cost),
            ).fetchall()
            return {"items": [as_row(row) for row in rows], "next_cursor": None}

    @app.get("/api/v1/model-profiles")
    def model_profiles(request: Request, project_id: str | None = None):
        user = authorized(request, "usage:read")
        models = {DEEPSEEK: 1048576, QWEN: 262144, EMBEDDING: 8192, "GLM-5.3-Flash-IT": None}
        management = environment_configured("management")
        try:
            policy, custom = BuildPolicy.environment(), model_registry()
        except ModelFault:
            policy, custom = None, {}
        models.update({alias: record["input_limit"] for alias, record in custom.items()})
        assignments = policy.assignments if policy else {}
        usage = {}
        if project_id:
            with read_db() as db:
                verify_project(db, project_id, user.projects)
                usage = {row["model_alias"]: row["status"] for row in db.execute(
                    "SELECT model_alias,status FROM (SELECT c.model_alias,c.status, row_number() OVER ("
                    "PARTITION BY c.model_alias ORDER BY c.started_at DESC,c.id DESC) AS rank FROM model_call c "
                    "JOIN task t ON t.id=c.task_id JOIN job j ON j.id=t.job_id WHERE j.project_id=?) WHERE rank=1", (project_id,)
                )}
        rows = []
        for alias, declared in models.items():
            enabled = alias in PRICE or custom.get(alias, {}).get("enabled", False)
            prices = model_price(alias) if enabled else (None, None, None)
            roles = [role for role, assigned in assignments.items() if assigned == alias]
            rows.append(dict(model_alias=alias, operation="embedding" if alias == EMBEDDING else "completion",
                             enabled=management and bool(roles), roles=roles,
                             blocked=not enabled, declared_input_limit=declared,
                             management_configured=management and enabled,
                             verified_input_limit=None, test_status=usage.get(alias, "NOT_RUN"), input_nano_usd_per_token=prices[0],
                             output_nano_usd_per_token=prices[1], cache_nano_usd_per_token=prices[2],
                             price_source="user_supplied_internal_config" if enabled else None))
        return {"items": rows, "next_cursor": None}

    def catalog_view(project_id, user, *, summary=False, **options):
        with read_db() as db:
            project = verify_project(db, project_id, user.projects)["code"]
            configured_sources = db.execute(f"SELECT 1 FROM source_config s WHERE s.project_id=? AND {ACTIVE_SOURCE} LIMIT 1",
                                            (project_id,)).fetchone()
            candidate = db.execute(
                "SELECT a.package_id,a.manifest_sha256,EXISTS(SELECT 1 FROM source_config s WHERE s.project_id=a.project_id "
                "AND s.updated_at>ss.created_at) AS sources_changed FROM build_artifact a JOIN job j ON j.id=a.job_id "
                "JOIN source_snapshot ss ON ss.id=a.source_snapshot_id AND ss.project_id=a.project_id "
                "WHERE a.project_id=? AND j.project_id=a.project_id AND j.status='SUCCEEDED' "
                "AND a.status IN ('VALIDATED','APPROVED') ORDER BY a.created_at DESC,a.id DESC LIMIT 1",
                (project_id,),
            ).fetchone() if configured_sources else None
        active = None
        if current_catalog is not None:
            try:
                active = current_catalog(project)
            except PACKAGE_ERRORS:
                pass
        active_id = active[0]["package_id"] if active else None
        try:
            if candidate is not None and candidate["package_id"] != active_id:
                if active:
                    active[1].close()
                selected = candidate_catalog(workspace, project, candidate)
                status = "candidate"
            else:
                selected, status = active, "active"
            if selected:
                result = read_catalog(selected, user, status, summary=summary, **options)
                return result | {"active_available": bool(active_id),
                                 "sources_changed": bool(candidate and candidate["sources_changed"])}
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "CATALOG_UNAVAILABLE") from None
        return {"data_status": "empty", "items": [], "next_cursor": None, "available": False,
                "active_available": False}

    @app.get("/api/v1/catalog/overview")
    def catalog_overview(request: Request, project_id: str):
        return catalog_view(project_id, authorized(request, "catalog:read"), summary=True)

    @app.get("/api/v1/catalog")
    def catalog(request: Request, project_id: str, query: str = "", component: str = "", kind: str = ""):
        user = authorized(request, "catalog:read")
        if any(len(value) > 128 for value in (component, kind)):
            raise ValueError("CATALOG_FILTER_INVALID")
        return catalog_view(project_id, user, query=query, component=component, kind=kind)

    @app.get("/api/v1/catalog/relations")
    def catalog_relations(request: Request, project_id: str, entity_id: str, direction: str = "both", depth: int = 1):
        user = authorized(request, "catalog:read")
        if not re.fullmatch(r"[a-f0-9]{64}", entity_id) or direction not in {"outgoing", "incoming", "both"} or not 1 <= depth <= 3:
            raise ValueError("CATALOG_ENTITY_INVALID")
        return catalog_view(project_id, user, entity=entity_id, direction=direction, depth=depth)

    @app.get("/api/v1/catalog/evidence")
    def catalog_evidence(request: Request, project_id: str, ids: str):
        user = authorized(request, "catalog:source.read")
        if "catalog:read" not in user.scopes:
            raise HTTPException(403, "SCOPE_REQUIRED")
        identifiers = ids.split(",")
        if not 1 <= len(identifiers) <= 8 or any(not 1 <= len(key) <= 128 for key in identifiers):
            raise ValueError("EVIDENCE_INPUT_INVALID")
        return catalog_view(project_id, user, identifiers=identifiers)

    @app.get("/api/v1/packages/{package_id}")
    def package(request: Request, package_id: str):
        user = authorized(request, "package:read")
        with read_db() as db:
            row = db.execute(f"SELECT {RECORDS['packages']} FROM build_artifact s WHERE s.package_id=?",
                             (package_id,)).fetchone()
            if row is None:
                raise PermissionError("PACKAGE_SCOPE_MISMATCH")
            verify_project(db, row["project_id"], user.projects)
            return list_item("packages", row)

    @app.get("/api/v1/packages/{package_id}/difference")
    def compare_package(request: Request, package_id: str):
        user = authorized(request, "package:read")
        if "catalog:read" not in user.scopes:
            raise HTTPException(403, "SCOPE_REQUIRED")
        records = "SELECT a.id,a.package_id,a.project_id,a.manifest_sha256,a.created_at FROM build_artifact a " \
                  "JOIN job j ON j.id=a.job_id AND j.project_id=a.project_id WHERE j.status='SUCCEEDED' " \
                  "AND a.status IN ('VALIDATED','APPROVED') "
        with read_db() as db:
            current = db.execute(records + "AND a.package_id=?", (package_id,)).fetchone()
            if current is None:
                raise PermissionError("PACKAGE_SCOPE_MISMATCH")
            project = verify_project(db, current["project_id"], user.projects)["code"]
            baseline = db.execute(records + "AND a.project_id=? AND (a.created_at,a.id)<(?,?) "
                                            "ORDER BY a.created_at DESC,a.id DESC LIMIT 1",
                                  (current["project_id"], current["created_at"], current["id"])).fetchone()
        try:
            return package_difference(workspace, project, current, baseline, user)
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "CATALOG_UNAVAILABLE") from None

    @app.post("/api/v1/packages/{package_id}/approve")
    def approve_package(request: Request, package_id: str):
        user = authorized(request, "package:approve")
        approve(path, workspace / "packages", package_id, user.subject, user.projects, user.scopes)
        with read_db() as db:
            record = db.execute(f"SELECT {RECORDS['packages']} FROM build_artifact s WHERE s.package_id=?",
                                (package_id,)).fetchone()
            return list_item("packages", record)

    @app.post("/api/v1/activations", status_code=202)
    async def publish_package(request: Request):
        from starlette.concurrency import run_in_threadpool
        user, body = authorized(request, "package:publish"), await payload(request, "PublishRequest")
        if deployment is None:
            raise HTTPException(409, "DEPLOYMENT_RECEIPT_REQUIRED")
        return await run_in_threadpool(deployment.publish, user, body)

    if isinstance(assets, Path) and assets.is_dir():
        app.mount("/", StaticFiles(directory=assets, html=True), name="management-ui")
    return app
