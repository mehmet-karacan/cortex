"""Snapshot'tan yerel ve etkin olmayan paket üretir."""
import os
import sqlite3
import tempfile
from contextlib import closing, nullcontext
from dataclasses import asdict, replace
from functools import partial
from pathlib import Path
from uuid import uuid4

from apps.management.analysis_engine import ANALYSIS_VERSIONS, EXACT_VERSIONS, IMPORT_VERSIONS, MODEL_SCOPES, AnalysisEngine, structural_plan
from apps.management.bitbucket import Bitbucket, branch_ref
from apps.management.build_models import BuildModels, BuildPolicy
from apps.management.cache import ParserCache
from apps.management.embedding_preview import PREVIEW_TASK, QUERY_TASK, run_preview
from apps.management.local_sources import import_folder
from apps.management.models import ModelFault, from_environment
from apps.management.queue import _event, job_key
from apps.management.registry import ACTIVE_SOURCE, SOURCE_KIND, SOURCE_NAME, now, source_scope, transaction, verify_project
from apps.management.sbom import installed_sbom
from apps.management.settings import resolve
from apps.management.snapshots import freeze
from packages.compiler.build import Source, analyze, build_package
from packages.compiler.embedding import _batches
from packages.compiler.ingest import Limits, SourceFile, import_archive, import_file, inventory_hash
from packages.compiler.model import canonical, identity
from packages.contracts import parse_json, read_manifest
from packages.knowledge import file_digest, open_package
from packages.knowledge.current import IDENTIFIER


ANALYSIS_ROLES = ("discovery", "analysis", "synthesis", "verification", "vectorize")


def load_bitbucket(profile):
    if profile is None or profile["server_profile"] == "bitbucket-yerel":
        from apps.management.connection_settings import bitbucket_client
        return bitbucket_client()
    if profile["server_profile"] != "kurum-bitbucket":
        raise ValueError("CONNECTION_PROFILE_UNKNOWN")
    try:
        ca_file = resolve("env:PI_CA_BUNDLE")
    except ValueError:
        ca_file = None
    return Bitbucket(base_url=resolve("env:BITBUCKET_BASE_URL"), origin=resolve("env:PI_GIT_ALLOWED_ORIGIN"),
                     authentication=profile["authentication"], credential=resolve(profile["secret_ref"]),
                     username=(profile["username"] or resolve("env:BITBUCKET_USERNAME"))
                     if profile["authentication"] == "user_password" else None, ca_file=ca_file)


def _save_object(root, checksum, data):
    root.mkdir(parents=True, exist_ok=True)
    target = root / f"{checksum}.json"
    if target.is_file():
        return
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as file:
        temporary = Path(file.name)
        try:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
            file.close()
            os.replace(temporary, target)
        finally:
            file.close()
            temporary.unlink(missing_ok=True)


def _acquire(root, row, profile, project_code, stopped=None):
    limits = Limits()
    if row["kind"] == "git":
        with load_bitbucket(profile) as source, tempfile.TemporaryFile() as archive:
            revision = source.pin(row["repository_ref"], branch_ref(row["default_branch"]))
            source.archive(row["repository_ref"], revision, archive, limits.archive)
            files = import_archive(archive, limits)
        subpath = row["subpath"]
        if subpath != ".":
            files = tuple(item for item in files if item.path.startswith(subpath + "/"))
            if not files:
                raise ValueError("BITBUCKET_PATH_NOT_FOUND")
        return revision, files
    config = parse_json(row["config_json"])
    if folder := config.get("folder_path"):
        files = import_folder(folder, root, project_code, limits, stopped=stopped)
        return inventory_hash(files), files
    receipt = root / "quarantine" / str(row["input_handle"])
    if not receipt.is_file() or file_digest(receipt) != row["upload_checksum"]:
        raise ValueError("IMPORT_INTEGRITY_FAILED")
    filename = config["filename"]
    kind = row["kind"]
    if kind == "odi_export":
        limits = replace(limits, file=64 * 1024 * 1024)
    with receipt.open("rb") as file:
        files = (import_archive(file, limits, kind=kind) if filename.lower().endswith(".zip")
                 else (import_file(file, filename, limits, kind=kind),))
    return row["upload_checksum"], files


def queue_build(queue, project, source_ids, mode, request_key=None, *, actor, project_codes):
    with transaction(queue.path) as db:
        verify_project(db, project, project_codes)
        requested = None if source_ids is None else sorted(source_ids)
        request_fingerprint = identity(mode, requested)
        idempotency = identity("build-request", project, actor, request_key) if request_key else None
        if idempotency:
            prior = db.execute(
                "SELECT j.id,json_extract(t.checkpoint_json,'$.request_fingerprint') FROM job j "
                "JOIN task t ON t.job_id=j.id AND t.task_key='acquire' WHERE j.idempotency_key=?", (idempotency,),
            ).fetchone()
            if prior:
                if prior[1] != request_fingerprint:
                    raise ValueError("BUILD_IDEMPOTENCY_CONFLICT")
                return prior[0]
        policy_fingerprint = BuildPolicy.configuration_fingerprint()
        active = db.execute(
            f"SELECT s.id,s.source_key,s.resource_version,s.component_id,{SOURCE_KIND} AS kind,"
            f"{SOURCE_NAME} AS name FROM source_config s WHERE s.project_id=? AND {ACTIVE_SOURCE} ORDER BY s.id",
            (project,),
        ).fetchall()
        by_id = {row["id"]: row for row in active}
        selected = list(by_id) if requested is None else requested
        if len(active) > 512 or not 1 <= len(selected) <= 512:
            raise ValueError("BUILD_SOURCE_LIMIT")
        if not set(selected).issubset(by_id):
            raise PermissionError("SOURCE_PROJECT_MISMATCH")
        if len(set(selected)) != len(selected):
            raise ValueError("BUILD_SOURCE_SELECTION_INVALID")
        sources = [dict(by_id[identifier]) for identifier in selected]
        selection = dict(sources=sources, mode=mode, expected=sorted(row["source_key"] for row in active),
                         source_scope="full" if len(selected) == len(active) else "partial")
        if policy_fingerprint is not None:
            selection["model_policy"] = policy_fingerprint
        fingerprint = identity(project, selection, request_key)
        if idempotency:
            selection["request_fingerprint"] = request_fingerprint
        fixed_inputs = all(row["kind"] not in {"git", "local_folder"} for row in sources)
        existing = db.execute(
            "SELECT j.id FROM job j JOIN task t ON t.job_id=j.id WHERE j.project_id=? AND t.task_key='acquire' "
            "AND t.input_fingerprint=? AND (j.status IN ('QUEUED','RUNNING','CANCELLING') OR ?) "
            "AND (? IS NULL OR j.created_by=?) ORDER BY j.created_at DESC LIMIT 1",
            (project, fingerprint, bool(request_key) or fixed_inputs, idempotency, actor),
        ).fetchone()
        if existing:
            return existing[0]
        job, stamp = str(uuid4()), now()
        db.execute(
            "INSERT INTO job (id,project_id,idempotency_key,status,stage,created_by,created_at,updated_by,updated_at) "
            "VALUES (?,?,?,'QUEUED','snapshot',?,?,?,?)",
            (job, project, idempotency or identity(fingerprint, job), actor, stamp, actor, stamp),
        )
        db.execute(
            "INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint,checkpoint_json) "
            "VALUES (?,?,'acquire','snapshot','PENDING',?,?)",
            (str(uuid4()), job, fingerprint, canonical(selection)),
        )
        _event(db, job, "queued", stamp)
        return job


def _acquire_snapshot(queue, root, lease, stopped):
    with transaction(queue.path) as db:
        state = queue._owned(db, lease, queue._time())
        project = state["project_id"]
        project_code = db.execute("SELECT code FROM project WHERE id=?", (project,)).fetchone()[0]
        intake = db.execute("SELECT id,checkpoint_json FROM task WHERE job_id=? AND task_key='acquire'",
                            (lease.job,)).fetchone()
        selection = parse_json(intake["checkpoint_json"])
        records, profiles = [], {}
        for selected in selection["sources"]:
            source_id = selected["id"]
            row = db.execute(
                f"SELECT s.*,{SOURCE_KIND} AS effective_kind,r.content_sha256 AS upload_checksum FROM source_config s "
                "LEFT JOIN import_receipt r ON s.input_handle=r.id AND r.status='VALIDATED' AND r.project_id=s.project_id "
                f"WHERE s.id=? AND s.project_id=? AND {ACTIVE_SOURCE}", (source_id, project),
            ).fetchone()
            if row is None:
                raise ValueError("SOURCE_PROJECT_MISMATCH")
            if row["resource_version"] != selected["resource_version"]:
                raise ValueError("SOURCE_CHANGED")
            if row["kind"] == "git":
                profile = db.execute(
                    "SELECT * FROM connection_profile WHERE id=? AND project_id=?",
                    (row["connection_profile_id"], project),
                ).fetchone()
                if profile is None:
                    raise ValueError("CONNECTION_PROJECT_MISMATCH")
                profiles[source_id] = profile
            records.append(row)
        db.execute("UPDATE task SET status='RUNNING',attempt_count=attempt_count+1,started_at=? WHERE id=?",
                   (now(), intake["id"]))
    acquisitions = {}
    for position, row in enumerate(records, 1):
        if stopped.is_set():
            return
        details = {"source_number": position, "source_total": len(records), "source_kind": row["effective_kind"]}
        queue.progress(lease, "snapshot", "SOURCE_STARTED", task=intake["id"], details=details)
        try:
            revision, files = _acquire(root, row, profiles.get(row["id"]), project_code, stopped)
        except ValueError:
            if stopped.is_set():
                return
            raise
        payload = canonical([asdict(item) for item in files]).encode()
        if len(payload) > 400 * 1024 ** 2:
            raise ValueError("SNAPSHOT_RESOURCE_LIMIT")
        _save_object(root / "snapshots", inventory_hash(files), payload)
        acquisitions[row["id"]] = revision, files
        queue.progress(lease, "snapshot", "SOURCE_READY", task=intake["id"],
                       details=details | {"file_count": len(files)})
    fingerprint = identity([(row["source_key"], row["resource_version"], row["component_id"], row["kind"],
                             bool(row["required_for_publish"])) for row in records])
    with transaction(queue.path) as db:
        if queue._owned(db, lease, queue._time())["status"] != "RUNNING":
            return
        for row in records:
            version = db.execute("SELECT resource_version FROM source_config WHERE id=?", (row["id"],)).fetchone()
            if not version or version[0] != row["resource_version"]:
                raise ValueError("SOURCE_CHANGED")
        if selection.get("source_scope") == "full":
            current = {row[0] for row in db.execute(
                f"SELECT s.id FROM source_config s WHERE s.project_id=? AND {ACTIVE_SOURCE}", (project,),
            )}
            if current != set(acquisitions):
                raise ValueError("SOURCE_CHANGED")
        source_index = identity([(key, rc[0], inventory_hash(rc[1])) for key, rc in sorted(acquisitions.items())])
        plan = {"source_index": source_index, "fingerprint": fingerprint, "expected": selection["expected"],
                "required": {row["id"]: bool(row["required_for_publish"]) for row in records},
                "versions": {row["id"]: row["resource_version"] for row in records}}
        namespaces = {row["id"]: namespace for row in records
                      if (namespace := parse_json(row["config_json"]).get("binding_namespace"))}
        if namespaces:
            plan["namespaces"] = namespaces
        config = identity(plan)
        existing = db.execute("SELECT id FROM source_snapshot WHERE project_id=? AND config_sha256=?",
                              (project, config)).fetchone()
        snapshot = existing[0] if existing else freeze(db, project, state["created_by"], {project_code},
                                                       acquisitions, config)
        _save_object(root / "snapshot-policies", config, canonical(plan).encode())
        stamp = now()
        db.execute("UPDATE job SET source_snapshot_id=?,updated_by=?,updated_at=? WHERE id=?",
                   (snapshot, lease.owner, stamp, lease.job))
        db.execute("UPDATE task SET status='SUCCEEDED',output_ref=?,finished_at=? WHERE id=?",
                   (snapshot, stamp, intake["id"]))
        _event(db, lease.job, "progress", stamp, intake["id"], code="SNAPSHOT_READY")


def source_revision(row, profile, workspace, project_code):
    if row["kind"] == "git":
        if profile is None:
            raise ValueError("CONNECTION_PROJECT_MISMATCH")
        with load_bitbucket(profile) as source:
            revision = source.pin(row["repository_ref"], branch_ref(row["default_branch"]))
            if row["subpath"] != ".":
                source.check_directory(row["repository_ref"], revision, row["subpath"])
            return revision
    if folder := parse_json(row["config_json"]).get("folder_path"):
        return inventory_hash(import_folder(folder, workspace, project_code))
    if row["upload_checksum"] is None:
        raise ValueError("SOURCE_IMPORT_UNAVAILABLE")
    return row["upload_checksum"]


def poll_sources(queue, workspace):
    """Parolaları saklamadan gözlenen değişiklikleri proje başına bir işe dönüştürür."""
    with closing(sqlite3.connect(queue.path)) as db:
        db.row_factory = sqlite3.Row
        projects = db.execute(f"SELECT DISTINCT p.id,p.code FROM project p JOIN source_config s ON s.project_id=p.id "
                              f"WHERE s.auto_build=1 AND {ACTIVE_SOURCE} ORDER BY p.code").fetchall()
        for project, code in projects:
            pending = db.execute(
                "SELECT 1 FROM job WHERE project_id=? AND created_by='cortex-source-poll' "
                "AND status IN ('QUEUED','RUNNING','CANCELLING') LIMIT 1", (project,),
            ).fetchone()
            if pending:
                continue
            rows = db.execute("SELECT s.*,r.content_sha256 AS upload_checksum FROM source_config s "
                              "LEFT JOIN import_receipt r ON s.input_handle=r.id AND r.project_id=s.project_id AND r.status='VALIDATED' "
                              f"WHERE s.project_id=? AND s.auto_build=1 AND {ACTIVE_SOURCE} ORDER BY s.id", (project,)).fetchall()
            previous = db.execute("SELECT ss.id,ss.config_sha256 FROM source_snapshot ss JOIN job j ON j.source_snapshot_id=ss.id "
                                  f"WHERE ss.project_id=? AND j.status='SUCCEEDED' AND {source_scope('j')}='full' "
                                  "ORDER BY j.created_at DESC,j.id DESC LIMIT 1",
                                  (project,)).fetchone()
            old_revisions = dict(db.execute("SELECT source_config_id,revision FROM source_snapshot_item WHERE source_snapshot_id=?",
                                            (previous[0],))) if previous else {}
            old_versions = {}
            if previous:
                checksum = previous[1]
                if len(checksum) != 64 or any(char not in "0123456789abcdef" for char in checksum):
                    continue
                plan = parse_json((workspace / "snapshot-policies" / f"{checksum}.json").read_bytes())
                if identity(plan) != checksum:
                    continue
                old_versions = plan.get("versions", {})
            observed = {}
            for row in rows:
                profile = db.execute("SELECT * FROM connection_profile WHERE id=? AND project_id=?",
                                     (row["connection_profile_id"], project)).fetchone() if row["kind"] == "git" else None
                try:
                    observed[row["id"]] = source_revision(row, profile, workspace, code)
                except (ValueError, OSError):
                    break
            if not rows or len(observed) != len(rows):
                continue
            versions = {row["id"]: row["resource_version"] for row in rows}
            if any(old_revisions.get(key) != revision or (old_versions and old_versions.get(key) != versions[key])
                   for key, revision in observed.items()):
                inventory = db.execute(
                    f"SELECT s.id,s.resource_version FROM source_config s WHERE s.project_id=? AND {ACTIVE_SOURCE} ORDER BY s.id",
                    (project,),
                )
                key = identity("auto-build", project, previous[0] if previous else None, observed, [tuple(row) for row in inventory])
                queue_build(queue, project, None, "reuse_validated_cache", key,
                            actor="cortex-source-poll", project_codes={code})


def _continuation_policy(saved):
    try:
        new = BuildPolicy.environment()
        old = BuildPolicy.from_settings(parse_json(saved or "null") or {})
    except ModelFault:
        raise ValueError("ANALYSIS_CONTINUATION_POLICY_REQUIRED") from None
    if (not new or not old or new.model_settings() != old.model_settings()
        or new.budget.attempts < old.budget.attempts or new.budget.nano_usd < old.budget.nano_usd
        or new.budget == old.budget):
        raise ValueError("ANALYSIS_CONTINUATION_POLICY_REQUIRED")
    return new.as_settings()


def _queue_continuation(queue, db, job, actor, settings, artifact, previous):
    stamp, fingerprint = queue._time(), identity(settings)
    artifact_ref = canonical({"package_id": artifact["package_id"], "manifest_sha256": artifact["manifest_sha256"]})
    db.execute("UPDATE task SET checkpoint_json=?,input_fingerprint=? WHERE job_id=? AND task_key='build-policy'",
               (canonical(settings), fingerprint, job))
    db.execute("INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint,checkpoint_json) "
               "VALUES (?,?,'analysis-continuation','settings','PENDING',?,?) ON CONFLICT(job_id,task_key) "
               "DO UPDATE SET status='PENDING',input_fingerprint=excluded.input_fingerprint,finished_at=NULL,"
               "checkpoint_json=COALESCE(task.checkpoint_json,excluded.checkpoint_json)",
               (str(uuid4()), job, fingerprint, artifact_ref))
    db.execute("UPDATE job SET status='QUEUED',updated_by=?,updated_at=?,cancel_requested_at=NULL WHERE id=?",
               (actor, stamp, job))
    values = ("maximum_nano_usd", "maximum_requests")
    changes = {"previous": {key: previous[key] for key in values}, "approved": {key: settings[key] for key in values}}
    db.execute("INSERT INTO audit_event VALUES (?,?,'continue_budget','job',?,'QUEUED',?,?)",
               (str(uuid4()), actor, job, canonical(changes), stamp))
    _event(db, job, "queued", stamp)


def _candidate_manifest(workspace, artifact, project, snapshot):
    package = artifact["package_id"]
    if not IDENTIFIER.fullmatch(package):
        raise ValueError("ANALYSIS_CONTINUATION_ARTIFACT_INVALID")
    directory = workspace / "packages" / package
    path = directory / "manifest.json"
    if (directory.is_symlink() or directory.is_junction() or path.is_symlink() or path.stat().st_size > 1024 * 1024
        or file_digest(path) != artifact["manifest_sha256"]):
        raise ValueError("ANALYSIS_CONTINUATION_ARTIFACT_INVALID")
    manifest = read_manifest(path)
    if (manifest["package_id"] != package or manifest["project_id"] != project
        or manifest["source_snapshot"]["snapshot_id"] != snapshot):
        raise ValueError("ANALYSIS_CONTINUATION_ARTIFACT_INVALID")
    return directory, manifest


def _deferred_analysis_roles(report):
    recorded = report.get("deferred_roles") or {}
    counts = {role: recorded[role] for role in ANALYSIS_ROLES
              if type(recorded.get(role)) is int and recorded[role] > 0}
    previous = report.get("deferred_specialist_requests")
    if type(previous) is int and previous > 0:
        counts.setdefault("analysis", previous)
    return counts


def _legacy_budget_deferral(report):
    if "deferred_roles" in report:
        return False
    plan = report.get("budget_plan") or {}
    return any(plan.get("rejections", {}).get(reason, 0) > 0
               for reason in ("MODEL_BUDGET_DEFERRED", "BUDGET_EXCEEDED", "MODEL_DISCOVERY_DEFERRED"))


def _ready_to_continue(state, artifact, report):
    from apps.management.analysis_engine import ANALYSIS_VERSIONS

    return (state["status"] == "SUCCEEDED" and artifact is not None and artifact["status"] == "VALIDATED"
            and report.get("analysis_version") in ANALYSIS_VERSIONS and report.get("finished") is True)


def _deferral(workspace, artifact, state, report):
    roles = _deferred_analysis_roles(report)
    legacy = _legacy_budget_deferral(report)
    if not roles and not legacy and "indexing_status" not in report:
        # Eski tamamlanmış işlerde indeks sonucu yalnız onaylı aday manifestinde bulunur.
        try:
            _, manifest = _candidate_manifest(workspace, artifact, state["code"], state["source_snapshot_id"])
        except (OSError, ValueError):
            raise ValueError("ANALYSIS_CONTINUATION_ARTIFACT_INVALID") from None
        if "EMBEDDING_BUDGET_DEFERRED" in manifest["coverage"]["known_limitations"]:
            roles["vectorize"] = 1
    return roles, legacy


def continuation_state(db, workspace, job, report, saved_policy, *, permitted):
    marker = db.execute("SELECT status FROM task WHERE job_id=? AND task_key='analysis-continuation'", (job["id"],)).fetchone()
    roles = _deferred_analysis_roles(report)
    state = "NONE"
    if marker and marker[0] in {"PENDING", "FAILED"} and job["status"] in {"QUEUED", "RUNNING", "CANCELLING"}:
        state = "QUEUED" if job["status"] == "QUEUED" else "RUNNING"
    elif marker and job["status"] in {"FAILED", "INTERRUPTED", "CANCELLED"}:
        state = job["status"]
    elif report and job["status"] == "SUCCEEDED":
        artifact = db.execute("SELECT package_id,manifest_sha256,status FROM build_artifact WHERE job_id=?",
                              (job["id"],)).fetchone()
        if _ready_to_continue(job, artifact, report):
            try:
                roles, legacy = _deferral(workspace, artifact, job, report)
            except ValueError:
                state = "UNAVAILABLE"
            else:
                if roles or legacy:
                    state = "DEFERRED"
                    if permitted:
                        try:
                            _continuation_policy(saved_policy)
                            state = "READY"
                        except ValueError:
                            state = "BUDGET_REQUIRED"
        elif roles:
            state = "UNAVAILABLE"
    return {"status": state, "deferred_roles": roles}


def continue_analysis(queue, workspace, job, actor, project_codes):
    with transaction(queue.path) as db:
        state = queue._select(db, job, project_codes)
        records = dict(db.execute("SELECT task_key,checkpoint_json FROM task WHERE job_id=? "
                                  "AND task_key IN ('build-policy','analysis-plan')", (job,)))
        report = parse_json(records.get("analysis-plan") or "{}")
        artifact = db.execute("SELECT package_id,manifest_sha256,status FROM build_artifact WHERE job_id=?", (job,)).fetchone()
        if not _ready_to_continue(state, artifact, report):
            raise ValueError("ANALYSIS_CONTINUATION_UNAVAILABLE")
        deferred, legacy_deferral = _deferral(workspace, artifact, state, report)
        if not deferred and not legacy_deferral:
            raise ValueError("ANALYSIS_CONTINUATION_UNAVAILABLE")
        saved = records.get("build-policy")
        _queue_continuation(queue, db, job, actor, _continuation_policy(saved), artifact, parse_json(saved))


def _load_legacy_vectors(models, workspace, artifact, project, snapshot):
    if not models.has_legacy_vectors():
        return
    if not artifact:
        raise ModelFault("ANALYSIS_CONTINUATION_ARTIFACT_INVALID")
    try:
        directory, expected = _candidate_manifest(workspace, artifact, project, snapshot)
        manifest, connection = open_package(directory, project)
        with closing(connection):
            if manifest != expected:
                raise ValueError("ANALYSIS_CONTINUATION_ARTIFACT_INVALID")
            groups = _batches(connection.execute("SELECT id,title,body FROM chunk ORDER BY id"), models.batch_size,
                              models.embedding_options["byte_limit"], models.embedding.max_tokens)
            models.register_legacy_vectors([value for _, value in group] for group in groups)
    except (OSError, ValueError, sqlite3.Error):
        raise ModelFault("ANALYSIS_CONTINUATION_ARTIFACT_INVALID") from None


def _record_indexing(db, job, manifest, models):
    row = db.execute("SELECT checkpoint_json FROM task WHERE job_id=? AND task_key='analysis-plan'", (job,)).fetchone()
    if row is None:
        return
    report = parse_json(row[0])
    limits = manifest["coverage"]["known_limitations"]
    deferred = _deferred_analysis_roles(report)
    if manifest["provenance"]["model_profile"]["embedding"]["enabled"]:
        indexing = "COMPLETE"
    elif "EMBEDDING_BUDGET_DEFERRED" in limits:
        indexing = "BUDGET_DEFERRED"
        deferred["vectorize"] = max(1, models.batch_total - max(0, models.batch - 1))
    elif "EMBEDDING_SCOPE_REJECTED" in limits:
        indexing = "SCOPE_BLOCKED"
    else:
        indexing = "NOT_CONFIGURED"
    report.update(deferred_roles=deferred, indexing_status=indexing,
                  semantic_status=("STRUCTURAL" if report["mode"] == "structural" else
                                   "INCOMPLETE" if "ANALYSIS_INCOMPLETE" in limits else "COMPLETE"))
    db.execute("UPDATE task SET checkpoint_json=? WHERE job_id=? AND task_key='analysis-plan'", (canonical(report), job))


def worker_build(queue, root, lease, cancelled):
    with transaction(queue.path) as db:
        state = queue._owned(db, lease, queue._time())
        preview = {row["task_key"]: dict(row) for row in db.execute(
            "SELECT id,task_key,status FROM task WHERE job_id=? AND task_key IN (?,?)",
            (lease.job, PREVIEW_TASK, QUERY_TASK),
        )}
        if preview:
            project = db.execute("SELECT code FROM project WHERE id=?", (state["project_id"],)).fetchone()[0]
    if preview:
        run_preview(queue, lease, cancelled, project, preview)
        return
    if state["source_snapshot_id"] is None:
        _acquire_snapshot(queue, root, lease, cancelled)
    if cancelled.is_set():
        return
    with transaction(queue.path) as db:
        state = queue._owned(db, lease, queue._time())
        if state["status"] != "RUNNING":
            return
        project = db.execute("SELECT code FROM project WHERE id=?", (state["project_id"],)).fetchone()[0]
        config = db.execute("SELECT config_sha256 FROM source_snapshot WHERE id=? AND project_id=?",
                            (state["source_snapshot_id"], state["project_id"])).fetchone()[0]
        prior = db.execute("SELECT package_id,manifest_sha256 FROM build_artifact WHERE job_id=?", (lease.job,)).fetchone()
        continuation = db.execute("SELECT checkpoint_json FROM task WHERE job_id=? AND task_key='analysis-continuation' "
                                  "AND status IN ('PENDING','FAILED')", (lease.job,)).fetchone()
        config_record = db.execute("SELECT checkpoint_json FROM task WHERE job_id=? AND task_key='acquire'",
                                   (lease.job,)).fetchone()
        previous = db.execute("SELECT json_extract(checkpoint_json,'$.analysis_version') FROM task "
                              "WHERE job_id=? AND task_key='analysis-plan'", (lease.job,)).fetchone()
        items = db.execute(
            "SELECT i.*,s.source_key,s.kind FROM source_snapshot_item i "
            "JOIN source_config s ON s.id=i.source_config_id AND s.project_id=? WHERE i.source_snapshot_id=?",
            (state["project_id"], state["source_snapshot_id"]),
        ).fetchall()
    if prior and not continuation:
        from apps.management.publication import validate_candidate
        queue.progress(lease, "validate", "VALIDATION_STARTED")
        validate_candidate(root / "packages" / prior["package_id"], project, prior["manifest_sha256"])
        queue.progress(lease, "package", "PACKAGE_READY")
        return
    if len(config) != 64 or not all(char in "0123456789abcdef" for char in config):
        raise ValueError("SNAPSHOT_POLICY_INVALID")
    plan = parse_json((root / "snapshot-policies" / f"{config}.json").read_bytes())
    if identity(plan) != config:
        raise ValueError("SNAPSHOT_POLICY_INVALID")
    sources = []
    for item in items:
        if cancelled.is_set():
            return
        checksum = item["content_sha256"]
        if len(checksum) != 64 or not all(char in "0123456789abcdef" for char in checksum):
            raise ValueError("SNAPSHOT_INTEGRITY_FAILED")
        file = root / "snapshots" / f"{checksum}.json"
        if file.stat().st_size > 400 * 1024 ** 2:
            raise ValueError("SNAPSHOT_RESOURCE_LIMIT")
        files = tuple(SourceFile(**entry) for entry in parse_json(file.read_bytes()))
        if inventory_hash(files) != checksum:
            raise ValueError("SNAPSHOT_INTEGRITY_FAILED")
        sources.append(Source(item["source_key"], item["kind"], item["component_id"], item["revision"], files,
                              ("catalog:read", "catalog:source.read"), plan["required"][item["source_config_id"]],
                              plan.get("namespaces", {}).get(item["source_config_id"])))
    cache = None
    if config_record:
        saved_selection = parse_json(config_record[0])
        reuse_cache = saved_selection["mode"] == "reuse_validated_cache"
        partial_scope = saved_selection.get("source_scope") == "partial"
    else:
        reuse_cache = state["idempotency_key"] == job_key(state["project_id"], state["source_snapshot_id"], config, "normal")
        partial_scope = False
    java_condition_evidence = not previous or previous[0] not in ANALYSIS_VERSIONS - EXACT_VERSIONS
    java_import_evidence = not previous or previous[0] not in ANALYSIS_VERSIONS - IMPORT_VERSIONS
    if reuse_cache:
        dependencies = file_digest(Path(__file__).with_name("requirements.txt"))
        cache = ParserCache(queue.path, root / "parser-cache", state["project_id"], dependencies,
                            java_condition_evidence=java_condition_evidence, java_import_evidence=java_import_evidence)
    package = str(uuid4())
    destination = root / "packages" / package
    progress_codes = {"parse": "PARSE_STARTED", "resolve": "RESOLUTION_STARTED", "index": "INDEX_STARTED",
                      "validate": "VALIDATION_STARTED"}
    try:
        with transaction(queue.path) as db:
            queue._owned(db, lease, queue._time())
            saved = db.execute("SELECT checkpoint_json FROM task WHERE job_id=? AND task_key='build-policy'",
                               (lease.job,)).fetchone()
            if saved is None:
                policy = BuildPolicy.environment()
                settings = policy.as_settings() if policy else None
                stamp = queue._time()
                db.execute(
                    "INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint,checkpoint_json,started_at,finished_at) "
                    "VALUES (?,?,'build-policy','settings','SUCCEEDED',?,?,?,?)",
                    (str(uuid4()), lease.job, identity(settings), canonical(settings), stamp, stamp),
                )
            else:
                settings = parse_json(saved[0])
                policy = BuildPolicy.from_settings(settings) if settings is not None else None
        if policy:
            try:
                gateway = from_environment("management")
            except (OSError, ValueError):
                raise ModelFault("BUILD_MANAGEMENT_CONNECTION_UNAVAILABLE") from None
        else:
            gateway = nullcontext()
            with transaction(queue.path) as db:
                if db.execute("SELECT 1 FROM model_call c JOIN task t ON t.id=c.task_id WHERE t.job_id=? LIMIT 1",
                              (lease.job,)).fetchone():
                    raise ModelFault("BUILD_MODEL_POLICY_CHANGED")
        with gateway as client:
            models = BuildModels(queue, root, lease, cancelled, client, policy, state["source_snapshot_id"], state["project_id"],
                                 _save_object, reuse_cache=reuse_cache) if policy else None
            expected = set(plan["expected"]) | {source.key for source in sources}
            snapshot = state["source_snapshot_id"]
            if models and continuation:
                origin = parse_json(continuation["checkpoint_json"] or "null") or prior
                _load_legacy_vectors(models, root, origin, project, snapshot)
            engine = AnalysisEngine(models, expected, sources) if models else None

            def enrich(database):
                if engine is None:
                    return structural_plan(database, queue, lease, snapshot, expected, sources,
                                           root / "analysis-plans", _save_object)
                result = engine.enrich(database)
                visibility = database.execute("SELECT DISTINCT p.required_scopes_json FROM chunk c "
                                              "JOIN visibility_policy p ON p.id=c.visibility_scope")
                if any(not set(parse_json(value)).issubset(MODEL_SCOPES) for value, in visibility):
                    result["embedding_scope_rejected"] = True
                return result
            manifest = build_package(destination, project, state["source_snapshot_id"], sources, package_id=package,
                                     expected_sources=expected, cache=cache,
                                     analyze_file=partial(analyze, java_condition_evidence=java_condition_evidence,
                                                          java_import_evidence=java_import_evidence),
                                     on_stage=lambda stage: queue.progress(lease, stage, progress_codes[stage]),
                                     enrich=enrich,
                                     embedding=(models.embedding, models.encode) if models else None,
                                     embedding_options=models.embedding_options if models else None, sbom=installed_sbom())
    except ModelFault as error:
        with transaction(queue.path) as db:
            queue._owned(db, lease, queue._time())
            db.execute("UPDATE job SET error_code=? WHERE id=?", (str(error), lease.job))
        raise ValueError("BUILD_MODEL_STEP_FAILED") from None
    if cancelled.is_set():
        return
    manifest_hash = file_digest(destination / "manifest.json")
    with transaction(queue.path) as db:
        fresh = queue._owned(db, lease, queue._time())
        if fresh["status"] != "RUNNING":
            return
        _record_indexing(db, lease.job, manifest, models)
        if continuation:
            changed = db.execute("UPDATE build_artifact SET package_id=?,manifest_sha256=?,relative_path=?,created_at=? "
                                 "WHERE job_id=? AND status='VALIDATED'", (package, manifest_hash, f"packages/{package}",
                                 now(), lease.job)).rowcount
            if changed != 1:
                raise ValueError("ANALYSIS_CONTINUATION_ARTIFACT_CONFLICT")
            db.execute("UPDATE task SET status='SUCCEEDED',finished_at=? WHERE job_id=? AND task_key='analysis-continuation'",
                       (now(), lease.job))
        else:
            db.execute("INSERT INTO build_artifact VALUES (?,?,?,?,?,?,?,'VALIDATED',NULL,NULL,NULL,?)",
                       (str(uuid4()), lease.job, state["project_id"], state["source_snapshot_id"], package, manifest_hash,
                        f"packages/{package}", now()))
        timestamp, task = now(), str(uuid4())
        task = db.execute("INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint,output_ref,attempt_count,"
                   "checkpoint_json,started_at,finished_at) VALUES (?,?,?,'package','SUCCEEDED',?,?,1,?,?,?) "
                   "ON CONFLICT(job_id,task_key) DO UPDATE SET output_ref=excluded.output_ref,"
                   "checkpoint_json=excluded.checkpoint_json,finished_at=excluded.finished_at RETURNING id",
                   (task, lease.job, "package", state["source_snapshot_id"], package,
                    canonical({"sha256": manifest_hash}), timestamp, timestamp)).fetchone()[0]
        db.execute("UPDATE job SET stage='package',completed_units=1,total_units=1,error_code=NULL,updated_by=?,updated_at=? WHERE id=?",
                   (lease.owner, timestamp, lease.job))
        if models and not partial_scope and manifest["provenance"]["model_profile"]["embedding"]["enabled"]:
            models.drop_old_vector_keys(db)
        _event(db, lease.job, "progress", timestamp, task, code="PACKAGE_READY")
    if cache and not partial_scope and manifest["coverage"]["blocking_issue_count"] == 0:
        cache.invalidate_missing()
