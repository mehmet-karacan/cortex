import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import jwt
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from jsonschema import Draft202012Validator
from starlette.concurrency import run_in_threadpool

from apps.management import build_progress, incremental, oracle_sources
from apps.management.catalog import PACKAGE_ERRORS, candidate_catalog, package_difference, read_catalog
from apps.management.bitbucket import branch_ref
from apps.management.bitbucket_profiles import PRIVATE_PROFILE, create_profile
from apps.management.build_models import BuildPolicy
from apps.management.connection_settings import register_connection_settings, require_secure_settings_channel
from apps.management.events import job_events
from apps.management.embedding_preview import enqueue_preview, read_preview
from apps.management.imports import import_source
from apps.management.local_sources import check_folder
from apps.management import instructions, model_catalog
from apps.management.models import (
    DEEPSEEK, EMBEDDING, MAX_TECHNICAL_NANO_USD, MAX_TECHNICAL_REQUESTS, PRICE, QWEN, Budget, ModelFault,
    budget_usage_details, environment_configured, model_price, model_registry,
)
from apps.management.pipeline import continuation_state, continue_analysis, load_bitbucket, queue_build, revision_status, source_revision
from apps.management.publication import PACKAGE_ENRICHMENT_BLOCKERS, approve
from apps.management.queue import Queue
from apps.management.registry import (
    ACTIVE_SOURCE, CREDENTIAL, KEY, PROJECT_CODE, SOURCE_KIND, SOURCE_NAME, default_source_component, new_connection,
    new_git_source, new_project, now, source_scope, transaction,
    verify_project,
)
from apps.management.source_checks import OBSERVATION, check_source as observe_source, migrate_source_checks
from apps.management.source_forms import branch_name, global_connection, preview, repository_reference
from packages.compiler.ingest import relative_path
from packages.compiler.odi_import import ODI_BYTES
from packages.contracts import read_contract, read_manifest

CONTRACT = read_contract("yonetim-api.openapi.json")
SCHEMAS = CONTRACT["components"]["schemas"]
AUDIT = "created_by,created_at,updated_by,updated_at"
SOURCE_CATEGORY = (
    "CASE WHEN json_type(s.config_json,'$.folder_path')='text' THEN "
    "COALESCE(json_extract(s.config_json,'$.source_category'),"
    "CASE WHEN s.component_id IN ('db','database','oracle') THEN 'database' ELSE 'application' END) ELSE "
    "CASE s.kind WHEN 'ddl_export' THEN 'database' WHEN 'odi_export' THEN 'odi' "
    "WHEN 'git' THEN COALESCE(json_extract(s.config_json,'$.source_category'),"
    "CASE WHEN s.component_id IN ('db','database','oracle') THEN 'database' ELSE 'application' END) "
    "ELSE 'document' END END"
)
RECORDS = {
    "sources": f"s.id,s.project_id,s.source_key,s.component_id,{SOURCE_KIND} AS kind,s.connection_profile_id,s.repository_ref,"
               f"s.default_branch,s.subpath,s.input_handle,s.credential_ref,s.auto_build,s.required_for_publish,"
               f"s.resource_version,{','.join('s.' + field for field in AUDIT.split(','))},"
               f"{SOURCE_NAME} AS source_name,{SOURCE_CATEGORY} AS source_category,{OBSERVATION},"
               "json_extract(s.config_json,'$.display_name') AS display_name,"
               "json_extract(s.config_json,'$.folder_path') AS folder_path,"
               "json_extract(s.config_json,'$.oracle_profile_id') AS oracle_profile_id,"
               "json_extract(s.config_json,'$.schemas') AS schemas,"
               "json_extract(s.config_json,'$.object_types') AS object_types,"
               "json_extract(s.config_json,'$.object_name') AS object_name,"
               "(SELECT json_object('last_scan_status',j.status,'last_scan_at',j.updated_at) "
               "FROM job j LEFT JOIN task t ON t.job_id=j.id AND t.task_key='acquire' "
               "WHERE j.project_id=s.project_id AND (EXISTS(SELECT 1 FROM json_each(t.checkpoint_json,'$.sources') x "
               "WHERE json_extract(x.value,'$.id')=s.id) OR "
               "(t.id IS NULL AND EXISTS(SELECT 1 FROM source_snapshot_item r WHERE r.source_snapshot_id=j.source_snapshot_id "
               "AND r.source_config_id=s.id))) ORDER BY j.created_at DESC,j.id DESC LIMIT 1) AS last_scan,"
               "(SELECT i.revision FROM source_snapshot_item i JOIN source_snapshot ss ON ss.id=i.source_snapshot_id "
               "WHERE i.source_config_id=s.id ORDER BY ss.created_at DESC LIMIT 1) AS last_observed_revision",
    "jobs": f"s.id,s.project_id,s.source_snapshot_id,s.status,s.stage,s.completed_units,s.total_units,s.error_code,"
            f"{','.join('s.' + field for field in AUDIT.split(','))},"
            f"{source_scope('s')} AS source_scope,"
            "COALESCE(NULLIF((SELECT json_group_array(json_extract(x.value,'$.name')) "
            "FROM task t,json_each(t.checkpoint_json,'$.sources') x "
            "WHERE t.job_id=s.id AND t.task_key='acquire' AND json_type(x.value,'$.name')='text'),'[]'),"
            f"(SELECT json_group_array({SOURCE_NAME.replace('s.', 'sc.')}) FROM source_snapshot_item si "
            "JOIN source_config sc ON sc.id=si.source_config_id AND sc.project_id=s.project_id "
            "WHERE si.source_snapshot_id=s.source_snapshot_id)) AS source_names,"
            "(SELECT a.package_id FROM build_artifact a WHERE a.job_id=s.id AND a.project_id=s.project_id "
            "AND s.status='SUCCEEDED' AND a.status IN ('VALIDATED','APPROVED')) AS package_id,"
            "(SELECT a.job_id FROM build_artifact a JOIN job j ON j.id=a.job_id AND j.status='SUCCEEDED' "
            "WHERE a.project_id=s.project_id AND a.status IN ('VALIDATED','APPROVED') "
            "ORDER BY a.created_at DESC,a.id DESC LIMIT 1)=s.id AS current_sqlite,"
            "(SELECT min(emitted_at) FROM job_event e WHERE e.job_id=s.id AND e.event_type='started') AS started_at,"
            "(SELECT max(emitted_at) FROM job_event e WHERE e.job_id=s.id "
            "AND e.event_type IN ('completed','failed','cancelled','interrupted')) AS finished_at,"
            "(SELECT max(id) FROM job_event e WHERE e.job_id=s.id) AS last_event_id",
    "connections": "s.id,s.project_id,s.label,s.server_profile,s.authentication,s.last_test_status,s.resource_version,"
                   f"{','.join('s.' + field for field in AUDIT.split(','))},1 AS configured",
    "packages": "s.id,s.package_id,s.project_id,s.source_snapshot_id,s.manifest_sha256,s.status,s.created_at,"
                f"(SELECT {source_scope('j')} FROM job j WHERE j.id=s.job_id AND j.project_id=s.project_id) AS source_scope",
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
    for field in ("schemas", "object_types"):
        if value.get(field):
            value[field] = json.loads(value[field])
    if "last_scan" in value:
        scan = value.pop("last_scan")
        value.update(json.loads(scan) if scan else {"last_scan_status": "IDLE", "last_scan_at": None})
    if "source_observation" in value:
        observation = value.pop("source_observation")
        value["freshness"] = json.loads(observation) if observation else None
    if "source_names" in value:
        value["source_names"] = json.loads(value["source_names"])
        start, end = value.get("started_at"), value.get("finished_at")
        if start and end and value["status"] in {"SUCCEEDED", "FAILED", "CANCELLED", "INTERRUPTED"}:
            value["duration_ms"] = round((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds() * 1000)
        else:
            value["duration_ms"] = None
    return value


def _saved_budget(settings):
    fields = json.loads(settings) if settings else None
    if not isinstance(fields, dict):
        return None
    cost, attempts = fields.get("maximum_nano_usd"), fields.get("maximum_requests")
    if (type(cost) is int and 1 <= cost <= MAX_TECHNICAL_NANO_USD
        and type(attempts) is int and 1 <= attempts <= MAX_TECHNICAL_REQUESTS):
        return Budget(8192, 1536, cost, attempts)
    return None


def create_app(path, workspace, authenticate, *, origin, assets=None, current_catalog=None, deployment=None):
    migrate_source_checks(path)
    model_catalog.migrate_model_catalog(path)
    instructions.migrate_instructions(path)
    model_catalog.specialist_profiles.migrate(path)
    instructions.migrate_defaults(path)
    oracle_sources.migrate(path)
    queue = Queue(path)
    app = FastAPI(title="Cortex Yönetim", docs_url=None, redoc_url=None, openapi_url=None)
    local = authenticate is None
    local_scopes = frozenset({
        "catalog:read", "catalog:source.read", "job:cancel", "job:create", "job:read",
        "package:read", "project:manage", "project:read", "settings:manage", "source:manage",
        "source:read", "usage:read",
    })

    def authorized(request, scope):
        invalid_origin = request.method in {"POST", "PUT", "DELETE"} and request.headers.getlist("origin") != [origin]
        if local:
            require_secure_settings_channel(request, origin)
            if invalid_origin:
                raise HTTPException(403, "ORIGIN_REJECTED")
            if scope not in local_scopes:
                raise HTTPException(404, "ROUTE_UNAVAILABLE")
            with read_db() as db:
                return Principal("yerel", local_scopes, frozenset(row[0] for row in db.execute("SELECT code FROM project")))
        header = request.headers.get("authorization", "")
        token = header.removeprefix("Bearer ") if header.startswith("Bearer ") else request.cookies.get("cortex_session")
        identity = authenticate(token)
        if identity is None:
            raise HTTPException(401, "AUTH_REQUIRED")
        if scope not in identity.scopes:
            raise HTTPException(403, "SCOPE_REQUIRED")
        if invalid_origin:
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
                         blocking_issue_count=manifest["coverage"]["blocking_issue_count"],
                         blocking_issues=manifest["coverage"]["known_limitations"],
                         enrichment_blocked=bool(PACKAGE_ENRICHMENT_BLOCKERS.intersection(manifest["coverage"]["known_limitations"])))
        if resource == "jobs":
            current = value.pop("current_sqlite", None)
            if local:
                package = value.get("package_id")
                value["sqlite_available"] = bool(package and not (workspace / "packages" / package / "manifest.json").exists())
                value["current_sqlite"] = bool(value["sqlite_available"] and current)
        return value

    @app.get("/api/v1/projects")
    def projects(request: Request):
        user = authorized(request, "project:read")
        with read_db() as db:
            rows = db.execute("SELECT * FROM project WHERE code IN (SELECT value FROM json_each(?)) ORDER BY code",
                              (json.dumps(sorted(user.projects)),))
            return {"items": [as_row(row) for row in rows], "next_cursor": None,
                    "can_manage_projects": "project:manage" in user.scopes}

    @app.post("/api/v1/projects", status_code=201)
    async def add_project(request: Request):
        user, body = authorized(request, "project:manage"), await payload(request, "ProjectInput")
        with transaction(path) as db:
            project_codes = {body["code"]} if local else user.projects
            key = new_project(db, body["code"], body["display_name"], user.subject, project_codes)
            return as_row(verify_project(db, key, project_codes))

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
                filters = "(s.id>? OR ? IS NULL)"
                ordering = "s.id"
                if resource == "jobs":
                    filters = ("((s.created_at,s.id)<(SELECT j.created_at,j.id FROM job j "
                               "WHERE j.project_id=s.project_id AND j.id=?) OR ? IS NULL)")
                    ordering = "s.created_at DESC,s.id DESC"
                rows = db.execute(
                    f"SELECT {RECORDS[resource]} FROM {TABLES[resource]} s "
                    f"WHERE s.project_id=? AND {filters}{source_filter} ORDER BY {ordering} LIMIT ?",
                    (project_id, cursor, cursor, limit+1),
                ).fetchall()
                result = {"items": [list_item(resource, row) for row in rows[:limit]],
                          "next_cursor": rows[limit-1]["id"] if len(rows) > limit else None}
                if resource == "sources":
                    result["source_counts"] = dict(db.execute(
                        f"SELECT {SOURCE_CATEGORY},count(*) FROM source_config s WHERE s.project_id=? "
                        f"AND {ACTIVE_SOURCE} GROUP BY 1", (project_id,)))
                return result
        app.add_api_route("/api/v1/" + resource, get_rows, methods=["GET"], name=f"{resource}_list")

    for resource, permission in (
        ("sources", "source:read"), ("connections", "source:manage"), ("jobs", "job:read"),
        ("packages", "package:read"), ("activations", "package:read"),
    ):
        if not local or resource not in {"packages", "activations"}:
            route_list(resource, permission)

    def project_connection(db, project_id, connection_id):
        profile = db.execute("SELECT * FROM connection_profile WHERE id=? AND project_id=?",
                             (connection_id, project_id)).fetchone()
        if not profile:
            raise PermissionError("CONNECTION_PROJECT_MISMATCH")
        return profile

    def validate_remote(profile, repository, branch, subpath):
        with load_bitbucket(profile) as remote:
            selected = branch or branch_name(remote.default_branch(repository))
            revision = remote.pin(repository, branch_ref(selected))
            if subpath != ".":
                remote.check_directory(repository, revision, subpath)
            return selected

    @app.post("/api/v1/connections/bitbucket", status_code=201)
    async def create_bitbucket(request: Request):
        user = authorized(request, "source:manage")
        require_secure_settings_channel(request, origin)
        body = await payload(request, "PrivateBitbucketInput")
        project = body["project_id"]
        with read_db() as db:
            verify_project(db, project, user.projects)
        try:
            key = await run_in_threadpool(create_profile, path, project, user.subject, user.projects, body)
        except OSError:
            raise HTTPException(503, "CONNECTION_SETTINGS_UNAVAILABLE") from None
        with read_db() as db:
            return as_row(db.execute(f"SELECT {RECORDS['connections']} FROM connection_profile s WHERE id=? AND project_id=?",
                                     (key, project)).fetchone())

    @app.get("/api/v1/connections/{connection_id}/repositories")
    def connection_repositories(request: Request, connection_id: str, project_id: str, cursor: int = 0):
        user = authorized(request, "source:manage")
        with read_db() as db:
            verify_project(db, project_id, user.projects)
            profile = project_connection(db, project_id, connection_id)
        try:
            with load_bitbucket(profile) as remote:
                return remote.repositories(cursor)
        except (ValueError, OSError):
            raise HTTPException(503, "CONNECTION_UNAVAILABLE") from None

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
        with read_db() as db:
            project_code = verify_project(db, project, user.projects)["code"]
            selected_profile = (project_connection(db, project, body["connection_profile_id"])
                                if kind == "git" and body.get("connection_profile_id") else None)
        subpath = body.get("subpath", ".")
        subpath = relative_path(subpath) if subpath != "." else subpath
        repository = repository_reference(body.get("repository_ref") or "", selected_profile) if kind == "git" else None
        branch = branch_name(body.get("default_branch")) if kind == "git" else None
        if selected_profile and selected_profile["server_profile"] == PRIVATE_PROFILE:
            branch = await run_in_threadpool(validate_remote, selected_profile, repository, branch, subpath)
        folder = await run_in_threadpool(check_folder, body["folder_path"], workspace, project_code) if kind == "local_folder" else None
        inferred = default_source_component(kind, repository, subpath)
        if kind in {"git", "local_folder"} and body.get("source_category") == "database" and not inferred.startswith("partner"):
            inferred = "db"
        component = body.get("component_id") or inferred
        source_key = body.get("source_key") or f"kaynak-{uuid4().hex}"
        if body.get("credential_ref") or body.get("input_handle") and kind in {"git", "local_folder"}:
            raise ValueError("SOURCE_INPUT_INVALID")
        config = {"binding_namespace": body.get("binding_namespace"), "display_name": body.get("display_name")}
        for name in ("check_minutes", "source_category"):
            if name in body:
                config[name] = body[name]
        with transaction(path) as db:
            verified = verify_project(db, project, user.projects)
            if verified["code"] != "gpu" and (component.casefold().startswith("partner") or inferred.startswith("partner")):
                raise PermissionError("COMPONENT_PROJECT_MISMATCH")
            if kind == "git":
                profile = body.get("connection_profile_id") or global_connection(db, project, user)
                key = new_git_source(db, project, user.subject, user.projects, profile=profile,
                                     key=source_key, component=component, repository=repository)
                db.execute("UPDATE source_config SET default_branch=?,subpath=?,auto_build=?,required_for_publish=?,config_json=? "
                           "WHERE id=?", (branch, subpath, body["auto_build"],
                                          body.get("required_for_publish", not local), json.dumps(config), key))
            else:
                if subpath != "." or any(body.get(key) for key in ("connection_profile_id", "repository_ref", "default_branch")):
                    raise ValueError("SOURCE_INPUT_INVALID")
                if folder:
                    config.update(folder_path=str(folder), filename=folder.name)
                    kind, handle = "document", None
                else:
                    imported = db.execute(
                        "SELECT id,relative_path FROM import_receipt WHERE id=? AND project_id=? AND kind=? AND status='VALIDATED'",
                        (body.get("input_handle"), project, kind),
                    ).fetchone()
                    if imported is None:
                        raise PermissionError("IMPORT_PROJECT_MISMATCH")
                    config["filename"], handle = imported["relative_path"], imported["id"]
                if not KEY.fullmatch(source_key) or not KEY.fullmatch(component):
                    raise ValueError("SOURCE_CONFIG_INVALID")
                key = str(uuid4())
                db.execute(
                    "INSERT INTO source_config (id,project_id,source_key,kind,component_id,input_handle,config_json,"
                    "auto_build,required_for_publish,created_by,created_at,updated_by,updated_at) VALUES "
                    "(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (key, project, source_key, kind, component, handle, json.dumps(config),
                     body["auto_build"], body.get("required_for_publish", not local),
                     user.subject, timestamp, user.subject, timestamp),
                )
            return as_row(db.execute(f"SELECT {RECORDS['sources']} FROM source_config s WHERE s.id=?", (key,)).fetchone())

    @app.post("/api/v1/sources/preview")
    async def preview_source(request: Request):
        user, body = authorized(request, "source:manage"), await payload(request, "SourcePreviewInput")
        project, profile_id = body["project_id"], body.get("connection_profile_id")
        with read_db() as db:
            project_code = verify_project(db, project, user.projects)["code"]
            profile = db.execute("SELECT * FROM connection_profile WHERE id=? AND project_id=?",
                                 (profile_id, project)).fetchone() if profile_id else None
            if profile_id and profile is None:
                raise PermissionError("CONNECTION_PROJECT_MISMATCH")
        return await run_in_threadpool(preview, body, workspace, profile, project_code)

    @app.post("/api/v1/imports", status_code=202)
    async def upload(request: Request):
        from starlette.concurrency import run_in_threadpool
        from starlette.datastructures import UploadFile
        user = authorized(request, "source:manage")
        length = request.headers.getlist("content-length")
        if len(length) != 1 or not length[0].isascii() or not length[0].isdecimal() or len(length[0]) > 10:
            raise HTTPException(411, "CONTENT_LENGTH_REQUIRED")
        if int(length[0]) > ODI_BYTES + 1024 * 1024:
            raise HTTPException(413, "IMPORT_RESOURCE_LIMIT")
        async with request.form(max_files=1, max_fields=2) as form:
            file, project_id, kind = form.get("file"), form.get("project_id"), form.get("kind")
            if not isinstance(file, UploadFile) or not isinstance(project_id, str) or not isinstance(kind, str):
                raise HTTPException(422, "IMPORT_INPUT_INVALID")
            if kind != "odi_export" and int(length[0]) > 129 * 1024 * 1024:
                raise HTTPException(413, "IMPORT_RESOURCE_LIMIT")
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
        if body["kind"] == "local_folder":
            with read_db() as db:
                project_code = verify_project(db, project, user.projects)["code"]
            folder = await run_in_threadpool(check_folder, body["folder_path"], workspace, project_code)
        else:
            folder = None
        remote_profile = None
        if body["kind"] == "git":
            with read_db() as db:
                verify_project(db, project, user.projects)
                stored = db.execute(f"SELECT s.connection_profile_id FROM source_config s "
                                    f"WHERE id=? AND project_id=? AND {ACTIVE_SOURCE}", (source_id, project)).fetchone()
                if stored is None:
                    raise PermissionError("SOURCE_PROJECT_MISMATCH")
                remote_profile = project_connection(db, project, body.get("connection_profile_id") or stored[0])
            repository = repository_reference(body.get("repository_ref") or "", remote_profile)
            branch = branch_name(body.get("default_branch"))
            if remote_profile["server_profile"] == PRIVATE_PROFILE:
                subpath = body.get("subpath", ".")
                subpath = relative_path(subpath) if subpath != "." else subpath
                branch = await run_in_threadpool(validate_remote, remote_profile, repository, branch, subpath)
        else:
            branch = None
        with transaction(path) as db:
            verified = verify_project(db, project, user.projects)
            existing = db.execute(f"SELECT s.*,{SOURCE_KIND} AS effective_kind FROM source_config s "
                                  f"WHERE id=? AND project_id=? AND {ACTIVE_SOURCE}",
                                  (source_id, project)).fetchone()
            if existing is None:
                raise PermissionError("SOURCE_PROJECT_MISMATCH")
            if request.headers.get("if-match", "").strip('"') != str(existing["resource_version"]):
                raise HTTPException(409, "VERSION_CONFLICT")
            component = body.get("component_id", existing["component_id"])
            if (body["kind"] != existing["effective_kind"] or body.get("source_key", existing["source_key"]) != existing["source_key"]
                or body.get("credential_ref")):
                raise ValueError("SOURCE_INPUT_INVALID")
            if not KEY.fullmatch(component) or component.casefold().startswith("partner") and verified["code"] != "gpu":
                raise ValueError("COMPONENT_PROJECT_MISMATCH")
            subpath = body.get("subpath", ".")
            subpath = relative_path(subpath) if subpath != "." else subpath
            current_config = json.loads(existing["config_json"])
            config = dict(binding_namespace=body.get("binding_namespace", current_config.get("binding_namespace")),
                          display_name=body.get("display_name", current_config.get("display_name")))
            for name in ("check_minutes", "source_category"):
                if name in body or name in current_config:
                    config[name] = body.get(name, current_config.get(name))
            if body["kind"] == "git":
                profile = remote_profile["id"]
                connection = db.execute("SELECT 1 FROM connection_profile WHERE id=? AND project_id=?",
                                        (profile, project)).fetchone()
                if not connection or body.get("input_handle"):
                    raise PermissionError("CONNECTION_PROJECT_MISMATCH")
                if default_source_component("git", repository, subpath).startswith("partner") and verified["code"] != "gpu":
                    raise PermissionError("COMPONENT_PROJECT_MISMATCH")
                handle = None
            else:
                profile, repository = None, None
                handle = body.get("input_handle")
                if subpath != "." or any(body.get(key) for key in ("connection_profile_id", "repository_ref", "default_branch")):
                    raise ValueError("SOURCE_INPUT_INVALID")
                if folder:
                    if handle:
                        raise ValueError("SOURCE_INPUT_INVALID")
                    config.update(filename=folder.name, folder_path=str(folder))
                else:
                    receipt = db.execute(
                        "SELECT relative_path FROM import_receipt WHERE id=? AND project_id=? AND kind=? AND status='VALIDATED'",
                        (handle, project, existing["kind"]),
                    ).fetchone()
                    if not receipt:
                        raise PermissionError("IMPORT_PROJECT_MISMATCH")
                    config["filename"] = receipt["relative_path"]
            db.execute(
                "UPDATE source_config SET component_id=?,connection_profile_id=?,input_handle=?,repository_ref=?,"
                "default_branch=?,subpath=?,config_json=?,auto_build=?,required_for_publish=?,updated_by=?,updated_at=?,"
                "resource_version=resource_version+1 WHERE id=?",
                (component, profile, handle, repository, branch, subpath, json.dumps(config),
                 body["auto_build"], body.get("required_for_publish", bool(existing["required_for_publish"])),
                 user.subject, now(), source_id),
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

    @app.post("/api/v1/sources/{source_id}/check")
    def observe(request: Request, source_id: str, project_id: str):
        user = authorized(request, "source:manage")
        return observe_source(path, workspace, project_id, source_id, user.projects)

    @app.get("/api/v1/sources/{source_id}/check")
    def check_source(request: Request, source_id: str, project_id: str):
        user = authorized(request, "source:manage")
        with read_db() as db:
            project_code = verify_project(db, project_id, user.projects)["code"]
            row = db.execute("SELECT s.*,r.content_sha256 AS upload_checksum FROM source_config s "
                             "LEFT JOIN import_receipt r ON s.input_handle=r.id AND r.project_id=s.project_id AND r.status='VALIDATED' "
                             f"WHERE s.id=? AND s.project_id=? AND {ACTIVE_SOURCE}", (source_id, project_id)).fetchone()
            if row is None:
                raise PermissionError("SOURCE_PROJECT_MISMATCH")
            previous = db.execute("SELECT i.revision FROM source_snapshot_item i JOIN source_snapshot s ON s.id=i.source_snapshot_id "
                                  "WHERE i.source_config_id=? AND s.project_id=? ORDER BY s.created_at DESC LIMIT 1",
                                  (source_id, project_id)).fetchone()
            profile = db.execute("SELECT * FROM connection_profile WHERE id=? AND project_id=?",
                                 (row["connection_profile_id"], project_id)).fetchone() if row["kind"] == "git" else oracle_sources.profile_for_source(db, row)
        try:
            revision = source_revision(row, profile, workspace, project_code)
        except (ValueError, OSError):
            return {"status": "UNAVAILABLE"}
        return {"status": revision_status(row, revision, previous)}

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

    def job_state(job_id, user, project_id=None):
        with read_db() as db:
            db.execute("BEGIN")
            job = queue._select(db, job_id, user.projects)
            if project_id is not None and job["project_id"] != project_id:
                raise PermissionError("JOB_PROJECT_MISMATCH")
            value = list_item("jobs", db.execute(f"SELECT {RECORDS['jobs']} FROM job s WHERE s.id=?", (job_id,)).fetchone())
            result = value | {"pipeline": build_progress.snapshot(db, job),
                              "can_view_diagnostics": "usage:read" in user.scopes}
            if report := incremental.report_state(db, job_id):
                result["incremental"] = report
            return result

    @app.get("/api/v1/jobs/{job_id}")
    def job(request: Request, job_id: str, project_id: str | None = None):
        return job_state(job_id, authorized(request, "job:read"), project_id)

    @app.post("/api/v1/jobs", status_code=202)
    async def add_job(request: Request):
        user, body = authorized(request, "job:create"), await payload(request, "JobInput")
        if not local and body.get("requested_release_id"):
            raise HTTPException(409, "RELEASE_RECEIPT_REQUIRED")
        request_key = request.headers.get("idempotency-key")
        if request_key and not KEY.fullmatch(request_key):
            raise HTTPException(422, "INPUT_INVALID")
        try:
            key = queue_build(queue, body["project_id"], body.get("source_ids"),
                              "incremental" if local else body.get("build_mode", "reuse_validated_cache"), request_key,
                              actor=user.subject, project_codes=user.projects,
                              structural_only=False if local else body.get("structural_only"),
                              embedding_only=not local and body.get("embedding_only", False),
                              reuse_oracle_snapshot=not local and body.get("reuse_oracle_snapshot", False), daily=local)
        except ModelFault as error:
            raise HTTPException(422, str(error)) from None
        except ValueError as error:
            if str(error) == "BUILD_SOURCE_LIMIT":
                raise HTTPException(422, "BUILD_SOURCE_LIMIT") from None
            if str(error) in {"BUILD_IDEMPOTENCY_CONFLICT", "ORACLE_SNAPSHOT_UNAVAILABLE", "SCAN_IN_PROGRESS"}:
                raise HTTPException(409, str(error)) from None
            if str(error) in {"BUILD_MODE_CONFLICT", "ORACLE_SNAPSHOT_SOURCE_REQUIRED"}:
                raise HTTPException(422, str(error)) from None
            raise
        return job_state(key, user)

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
    def resume(request: Request, job_id: str, continue_budget: bool = False):
        user = authorized(request, "job:create")
        if continue_budget:
            if local:
                raise HTTPException(404, "ROUTE_UNAVAILABLE")
            authorized(request, "settings:manage")
            authorized(request, "usage:read")
            try:
                continue_analysis(queue, workspace, job_id, user.subject, user.projects)
            except ValueError as error:
                known = {"ANALYSIS_CONTINUATION_UNAVAILABLE", "ANALYSIS_CONTINUATION_POLICY_REQUIRED", "ANALYSIS_CONTINUATION_ARTIFACT_INVALID"}
                code = str(error)
                raise HTTPException(409, code if code in known else "ANALYSIS_CONTINUATION_UNAVAILABLE") from None
        else:
            try:
                queue.transition(job_id, user.subject, user.projects, "resume")
            except ValueError as error:
                if str(error) == "SCAN_RESUME_CONFLICT":
                    raise HTTPException(409, str(error)) from None
                raise
        return job_state(job_id, user)

    @app.get("/api/v1/jobs/{job_id}/events")
    def events(request: Request, job_id: str):
        user = authorized(request, "job:read")
        return job_events(queue, request, job_id, user.projects, reauthorize=lambda: authorized(request, "job:read"))

    @app.get("/api/v1/jobs/{job_id}/model-calls")
    def model_calls(request: Request, job_id: str, limit: int = 25, cursor: int = 0, project_id: str | None = None):
        user = authorized(request, "usage:read")
        if not 1 <= limit <= 100 or not 0 <= cursor <= 100000:
            raise HTTPException(400, "CURSOR_INVALID")
        with read_db() as db:
            job = queue._select(db, job_id, user.projects)
            if project_id is not None and job["project_id"] != project_id:
                raise PermissionError("JOB_PROJECT_MISMATCH")
            rows = db.execute(
                "SELECT c.id,c.task_id,c.attempt_no,c.model_alias,c.operation,c.status,c.input_tokens,c.output_tokens,"
                "'Yönetim' AS call_profile,t.kind AS task_role,"
                "c.cached_input_tokens,c.reasoning_tokens,c.usage_status,c.cost_nano_usd,c.cost_status,c.duration_ms,"
                "c.started_at,c.finished_at FROM model_call c JOIN task t ON c.task_id=t.id "
                "WHERE t.job_id=? ORDER BY c.started_at,c.id LIMIT ? OFFSET ?", (job_id, limit+1, cursor),
            ).fetchall()
            return {"items": [as_row(row) for row in rows[:limit]],
                    "next_cursor": str(cursor+limit) if len(rows) > limit else None}

    @app.get("/api/v1/jobs/{job_id}/analysis")
    def job_analysis(request: Request, job_id: str, project_id: str | None = None):
        user = authorized(request, "job:read")
        with read_db() as db:
            db.execute("BEGIN")
            job = queue._select(db, job_id, user.projects)
            if project_id is not None and job["project_id"] != project_id:
                raise PermissionError("JOB_PROJECT_MISMATCH")
            records = dict(db.execute("SELECT task_key,checkpoint_json FROM task WHERE job_id=? "
                                      "AND task_key IN ('build-policy','analysis-plan')", (job_id,)))
            saved_policy = records.get("build-policy")
            tasks = db.execute(
                "SELECT kind AS task_role,status,json_extract(checkpoint_json,'$.reason') AS reason,count(*) AS total "
                "FROM task WHERE job_id=? AND kind IN ('discovery','analysis','synthesis','verification','vectorize') "
                "GROUP BY kind,status,reason ORDER BY kind,status,reason", (job_id,),
            ).fetchall()
            workers = sum(row["total"] for row in tasks if row["task_role"] == "analysis" and row["status"] == "RUNNING")
            report = json.loads(records.get("analysis-plan") or "null")
            continuation = continuation_state(db, workspace, job, report or {}, saved_policy,
                                              permitted={"job:create", "settings:manage", "usage:read"} <= user.scopes)
            if report:
                report.pop("index_sha256", None)
                if "usage:read" not in user.scopes:
                    report.pop("budget_plan", None)
                    report.pop("estimated_deferred_specialist_nano_usd", None)
            usage = None
            if "usage:read" in user.scopes:
                base = (
                    "count(*) AS attempts,count(c.cost_nano_usd) AS cost_count,"
                    "count(CASE WHEN c.usage_status='MEASURED' THEN 1 END) AS measured_count,"
                    "count(CASE WHEN c.status='STARTED' THEN 1 END) AS active_attempts,"
                    "count(CASE WHEN c.status='FAILED' THEN 1 END) AS failed_attempts,"
                    "count(CASE WHEN c.attempt_no>1 THEN 1 END) AS retry_count,"
                    "sum(c.input_tokens) AS input_tokens,sum(c.output_tokens) AS output_tokens,"
                    "sum(c.cached_input_tokens) AS cached_input_tokens,sum(c.reasoning_tokens) AS reasoning_tokens,"
                    "sum(min(?,c.cost_nano_usd)) AS cost_nano_usd,"
                    "count(CASE WHEN c.cost_nano_usd>? THEN 1 END) AS capped_cost_count,sum(c.duration_ms) AS duration_ms "
                    "FROM model_call c JOIN task t ON t.id=c.task_id WHERE t.job_id=?"
                )
                parameters = (MAX_TECHNICAL_NANO_USD + 1, MAX_TECHNICAL_NANO_USD + 1, job_id)
                usage = {"totals": as_row(db.execute("SELECT " + base, parameters).fetchone()),
                         "roles": [as_row(row) for row in db.execute("SELECT t.kind AS task_role,c.model_alias," + base +
                                   " GROUP BY t.kind,c.model_alias ORDER BY t.kind,c.model_alias", parameters)], "budget": None}
                if budget := _saved_budget(saved_policy):
                    usage["budget"] = budget_usage_details(db, job_id, budget) | {
                        "approved_attempts": budget.attempts, "approved_nano_usd": budget.nano_usd}
            return {"status": job["status"], "plan": report, "tasks": [as_row(row) for row in tasks],
                    "active_workers": workers if job["status"] == "RUNNING" else 0, "usage": usage,
                    "continuation": continuation}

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
            summary = dict(db.execute(
                "SELECT j.status,count(*) FROM job j WHERE j.project_id=? AND NOT EXISTS "
                "(SELECT 1 FROM task t WHERE t.job_id=j.id AND t.task_key IN ('embedding-preview','embedding-preview-query')) "
                "GROUP BY j.status", (project_id,)))
            return {"items": [as_row(row) for row in rows], "next_cursor": None, "job_counts": summary}

    @app.get("/api/v1/settings/instructions/{role}")
    def get_instruction(request: Request, role: str, project_id: str | None = None, revision: int | None = None):
        user = authorized(request, "settings:manage")
        with read_db() as db:
            data = instructions.inspect(db, role, project_id, user.projects, revision)
        return JSONResponse(data, headers={"Cache-Control": "no-store"})

    @app.put("/api/v1/settings/instructions/{role}")
    async def save_instruction(request: Request, role: str, project_id: str | None = None):
        user = authorized(request, "settings:manage")
        body = await payload(request, "InstructionInput")
        try:
            result = instructions.save(path, role, project_id, user.projects, user.subject,
                                       body["expected_revision"], text=body.get("text"), restore=body.get("restore"))
        except ValueError as error:
            if str(error) == "INSTRUCTION_VERSION_CONFLICT":
                raise HTTPException(409, "VERSION_CONFLICT") from None
            raise
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    @app.post("/api/v1/settings/instructions/{role}/test")
    def test_instruction(request: Request, role: str, project_id: str | None = None,
                         profile_key: str | None = None, revision: int | None = None):
        user = authorized(request, "settings:manage")
        try:
            return instructions.test_instruction(path, role, project_id, user.projects, user.subject,
                                                 profile_key, revision)
        except (ModelFault, OSError):
            raise HTTPException(422, "INSTRUCTION_TEST_UNAVAILABLE") from None

    @app.get("/api/v1/settings/models")
    def managed_models(request: Request):
        authorized(request, "settings:manage")
        with read_db() as db:
            return model_catalog.configuration(db)

    @app.post("/api/v1/settings/models/refresh")
    def refresh_managed_models(request: Request):
        authorized(request, "settings:manage")
        try:
            model_catalog.refresh(path)
        except (ModelFault, ValueError, OSError):
            raise HTTPException(503, "MODEL_CATALOG_UNAVAILABLE") from None
        with read_db() as db:
            return model_catalog.configuration(db)

    @app.post("/api/v1/settings/models/probe")
    async def probe_managed_model(request: Request):
        authorized(request, "settings:manage")
        body = await payload(request, "ManagedModelProbeInput")
        try:
            await run_in_threadpool(model_catalog.probe, path, body["alias"], body["operation"])
        except (ModelFault, ValueError, OSError):
            raise HTTPException(422, "MODEL_PROBE_UNAVAILABLE") from None
        with read_db() as db:
            return model_catalog.configuration(db)

    @app.put("/api/v1/settings/models/roles/{role}")
    async def set_managed_model_role(request: Request, role: str):
        user = authorized(request, "settings:manage")
        body = await payload(request, "ManagedModelRoleInput")
        try:
            model_catalog.assign(path, role, body["alias"], body.get("effort"), user.subject)
        except ModelFault as error:
            raise HTTPException(422, str(error)) from None
        with read_db() as db:
            return model_catalog.configuration(db)

    @app.post("/api/v1/settings/models/specialists", status_code=201)
    @app.put("/api/v1/settings/models/specialists/{key}")
    async def save_specialist(request: Request, key: str | None = None):
        user = authorized(request, "settings:manage")
        body = await payload(request, "SpecialistProfileInput")
        try:
            model_catalog.save_specialist(path, key, body, user.subject)
        except (ValueError, ModelFault) as error:
            code = str(error)
            raise HTTPException(409 if code in {"SPECIALIST_PROFILE_CONFLICT", "SPECIALIST_SELECTOR_CONFLICT"}
                                else 422, code) from None
        with read_db() as db:
            return model_catalog.configuration(db)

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

    def catalog_view(project_id, user, *, summary=False, job_id=None, **options):
        with read_db() as db:
            project = verify_project(db, project_id, user.projects)["code"]
            selected_scope = source_scope("j")
            if job_id is not None:
                if "job:read" not in user.scopes or db.execute("SELECT 1 FROM job WHERE id=? AND project_id=?",
                                                               (job_id, project_id)).fetchone() is None:
                    raise PermissionError("JOB_SCOPE_MISMATCH")
                restriction, params = "j.id=?", (project_id, job_id)
            else:
                restriction, params = "1=1" if local else f"{selected_scope}='full'", (project_id,)
            artifact_filter = (
                "FROM build_artifact a JOIN job j ON j.id=a.job_id AND j.project_id=a.project_id "
                "WHERE a.project_id=? AND j.status='SUCCEEDED' AND a.status IN ('VALIDATED','APPROVED')"
            )
            candidate = db.execute(
                f"SELECT a.package_id,a.manifest_sha256,j.id AS job_id,{selected_scope} AS source_scope,"
                "(EXISTS(SELECT 1 FROM source_config s WHERE s.project_id=a.project_id AND s.updated_at>j.created_at) "
                "OR EXISTS(SELECT 1 FROM source_snapshot_item previous WHERE previous.source_snapshot_id=a.source_snapshot_id "
                "AND previous.content_sha256 || ':' || previous.revision != ("
                "SELECT newer.content_sha256 || ':' || newer.revision FROM job observed "
                "JOIN source_snapshot_item newer ON newer.source_snapshot_id=observed.source_snapshot_id "
                "AND newer.source_config_id=previous.source_config_id "
                "WHERE observed.project_id=j.project_id AND observed.status='SUCCEEDED' AND observed.created_at>j.created_at "
                "ORDER BY observed.created_at DESC,observed.id DESC LIMIT 1)) "
                "OR EXISTS(SELECT 1 FROM source_snapshot_item old JOIN source_config s ON s.id=old.source_config_id "
                "JOIN source_observation o ON o.source_id=s.id AND o.source_version=s.resource_version "
                "WHERE old.source_snapshot_id=a.source_snapshot_id AND o.status IN ('CHANGED','UNCHANGED','NOT_BUILT') "
                "AND o.revision IS NOT NULL AND o.revision<>old.revision)) "
                f"AS sources_changed {artifact_filter} AND {restriction} "
                "ORDER BY a.created_at DESC,a.id DESC LIMIT 1", params,
            ).fetchone()
            partial_available = db.execute(
                f"SELECT 1 {artifact_filter} AND {selected_scope}='partial' LIMIT 1", (project_id,),
            ).fetchone() is not None
        active = None
        if current_catalog is not None and job_id is None:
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
                status = "active" if local and job_id is None else "history" if local else "candidate"
            else:
                selected, status = active, "active"
            if selected:
                result = read_catalog(selected, user, status, summary=summary, include_readiness=not local, **options)
                if local and summary:
                    result["catalog_warnings"] = selected[0]["coverage"]["known_limitations"]
                    result["analysis_applied"] = selected[0]["provenance"]["model_profile"]["reasoning_model_id"] is not None
                complete_visibility = all(set(policy["requires_all"]) <= user.scopes
                                          for policy in selected[0]["security"]["visibility_policies"])
                if not local and summary and candidate and complete_visibility and {"job:read", "catalog:source.read"} <= user.scopes:
                    with read_db() as db:
                        plan = db.execute("SELECT checkpoint_json FROM task WHERE job_id=? AND task_key='analysis-plan'",
                                          (candidate["job_id"],)).fetchone()
                    if plan:
                        report = json.loads(plan[0])
                        if report.get("mode") == "model":
                            states, claims = report.get("unit_states"), report.get("claims", {})
                            result["readiness"].update(
                                model_done=states.get("COMPLETE", 0) if states is not None else None,
                                model_total=sum(states.values()) if states is not None else None,
                                reviews_done=claims.get("validated_reviews"), reviews_total=claims.get("review_required"),
                            )
                        elif report.get("mode") == "structural":
                            result["readiness"].update(model_applied=False, reviews_applied=False)
                changed = bool(candidate and candidate["sources_changed"])
                if active and candidate is None:
                    with read_db() as db:
                        sources = db.execute(f"SELECT source_key,julianday(updated_at)>julianday(?),{ACTIVE_SOURCE} "
                                             "FROM source_config s WHERE s.project_id=?",
                                             (active[0]["built_at"], project_id)).fetchall()
                    current = {row[0] for row in sources if row[2]}
                    actual = {item["source_key"] for item in active[0]["source_snapshot"]["items"]}
                    changed = bool(sources) and (current != actual or any(row[1] for row in sources if row[2]))
                return result | {"active_available": bool(active_id) or local,
                                 "sqlite_job_id": candidate["job_id"] if local and candidate and
                                 not (workspace / "packages" / candidate["package_id"] / "manifest.json").exists() else None,
                                 "sources_changed": changed,
                                 "source_scope": candidate["source_scope"] if candidate else "full",
                                 "partial_available": partial_available}
        except PACKAGE_ERRORS:
            raise HTTPException(503, "CATALOG_UNAVAILABLE") from None
        return {"data_status": "empty", "items": [], "next_cursor": None, "available": False,
                "active_available": False, "source_scope": None, "partial_available": partial_available}

    @app.get("/api/v1/catalog/overview")
    def catalog_overview(request: Request, project_id: str, job_id: str | None = None):
        return catalog_view(project_id, authorized(request, "catalog:read"), summary=True, job_id=job_id)

    @app.get("/api/v1/catalog")
    def catalog(request: Request, project_id: str, query: str = "", component: str = "", kind: str = "",
                job_id: str | None = None, cursor: int = 0):
        user = authorized(request, "catalog:read")
        kinds = kind.split(",") if kind else []
        if (len(component) > 128 or len(kinds) > 32 or not 0 <= cursor <= 300
            or any(not re.fullmatch(r"[a-zA-Z0-9_:-]{1,64}", value) for value in kinds)):
            raise ValueError("CATALOG_FILTER_INVALID")
        return catalog_view(project_id, user, query=query, component=component, kinds=kinds, offset=cursor, job_id=job_id)

    @app.get("/api/v1/catalog/relations")
    def catalog_relations(request: Request, project_id: str, entity_id: str, direction: str = "both", depth: int = 1,
                          job_id: str | None = None, relation_id: str | None = None):
        user = authorized(request, "catalog:read")
        if (not re.fullmatch(r"[a-f0-9]{64}", entity_id) or direction not in {"outgoing", "incoming", "both"}
            or not 1 <= depth <= 3 or relation_id is not None and not re.fullmatch(r"[a-f0-9]{64}", relation_id)):
            raise ValueError("CATALOG_ENTITY_INVALID")
        return catalog_view(project_id, user, entity=entity_id, direction=direction, depth=depth, job_id=job_id,
                            preferred=relation_id)

    @app.get("/api/v1/catalog/evidence")
    def catalog_evidence(request: Request, project_id: str, ids: str, job_id: str | None = None):
        user = authorized(request, "catalog:source.read")
        if "catalog:read" not in user.scopes:
            raise HTTPException(403, "SCOPE_REQUIRED")
        identifiers = ids.split(",")
        if not 1 <= len(identifiers) <= 8 or any(not 1 <= len(key) <= 128 for key in identifiers):
            raise ValueError("EVIDENCE_INPUT_INVALID")
        return catalog_view(project_id, user, identifiers=identifiers, job_id=job_id)

    @app.get("/api/v1/jobs/{job_id}/sqlite")
    def download_sqlite(request: Request, job_id: str):
        user = authorized(request, "catalog:source.read")
        with read_db() as db:
            job = queue._select(db, job_id, user.projects)
            project = verify_project(db, job["project_id"], user.projects)["code"]
            record = db.execute(
                "SELECT package_id,manifest_sha256 FROM build_artifact "
                "WHERE job_id=? AND project_id=? AND status IN ('VALIDATED','APPROVED')",
                (job_id, job["project_id"]),
            ).fetchone()
        if not local or job["status"] != "SUCCEEDED" or record is None:
            raise HTTPException(404, "SQLITE_UNAVAILABLE")
        try:
            manifest, database = candidate_catalog(workspace, project, record)
            with closing(database):
                if database.execute("SELECT 1 FROM package_info WHERE singleton=1").fetchone() is None:
                    raise ValueError("SQLITE_UNAVAILABLE")
        except PACKAGE_ERRORS:
            raise HTTPException(503, "SQLITE_UNAVAILABLE") from None
        return FileResponse(workspace / "packages" / manifest["package_id"] / "knowledge.sqlite",
                            media_type="application/vnd.sqlite3", filename=f"{project}.sqlite",
                            headers={"Cache-Control": "no-store"})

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
        records = f"SELECT a.id,a.package_id,a.project_id,a.manifest_sha256,a.created_at,{source_scope('j')} AS source_scope " \
                  "FROM build_artifact a " \
                  "JOIN job j ON j.id=a.job_id AND j.project_id=a.project_id WHERE j.status='SUCCEEDED' " \
                  "AND a.status IN ('VALIDATED','APPROVED') "
        with read_db() as db:
            current = db.execute(records + "AND a.package_id=?", (package_id,)).fetchone()
            if current is None:
                raise PermissionError("PACKAGE_SCOPE_MISMATCH")
            project = verify_project(db, current["project_id"], user.projects)["code"]
            baseline = db.execute(records + f"AND a.project_id=? AND (a.created_at,a.id)<(?,?) AND {source_scope('j')}='full' "
                                            "ORDER BY a.created_at DESC,a.id DESC LIMIT 1",
                                  (current["project_id"], current["created_at"], current["id"])).fetchone() \
                if current["source_scope"] == "full" else None
        try:
            return package_difference(workspace, project, current, baseline, user)
        except (OSError, sqlite3.Error):
            raise HTTPException(503, "CATALOG_UNAVAILABLE") from None

    def approve_package(request: Request, package_id: str):
        user = authorized(request, "package:approve")
        try:
            approve(path, workspace / "packages", package_id, user.subject, user.projects, user.scopes)
        except ValueError as error:
            if str(error) != "PACKAGE_ENRICHMENT_BLOCKED":
                raise
            raise HTTPException(409, "PACKAGE_ENRICHMENT_BLOCKED") from None
        with read_db() as db:
            record = db.execute(f"SELECT {RECORDS['packages']} FROM build_artifact s WHERE s.package_id=?",
                                (package_id,)).fetchone()
            return list_item("packages", record)

    async def publish_package(request: Request):
        from starlette.concurrency import run_in_threadpool
        user, body = authorized(request, "package:publish"), await payload(request, "PublishRequest")
        if deployment is None:
            raise HTTPException(409, "DEPLOYMENT_RECEIPT_REQUIRED")
        return await run_in_threadpool(deployment.publish, user, body)

    if not local:
        app.add_api_route("/api/v1/packages/{package_id}", package, methods=["GET"])
        app.add_api_route("/api/v1/packages/{package_id}/approve", approve_package, methods=["POST"])
        app.add_api_route("/api/v1/activations", publish_package, methods=["POST"], status_code=202)

    def oracle_source_result(identifier):
        with read_db() as db:
            return as_row(db.execute(f"SELECT {RECORDS['sources']} FROM source_config s WHERE s.id=?", (identifier,)).fetchone())

    oracle_sources.register(app, path, authorized, payload, origin, oracle_source_result)
    register_connection_settings(app, authorized, origin, on_litellm_changed=lambda: model_catalog.invalidate(path))
    if isinstance(assets, Path) and assets.is_dir():
        app.mount("/", StaticFiles(directory=assets, html=True), name="management-ui")
    return app
