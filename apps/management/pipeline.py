"""Snapshot'tan yerel ve etkin olmayan paket üretir."""
import os
import sqlite3
import tempfile
from contextlib import closing, nullcontext
from dataclasses import asdict, replace
from pathlib import Path
from uuid import uuid4

from apps.management.bitbucket import Bitbucket
from apps.management.build_models import BuildModels, BuildPolicy
from apps.management.cache import ParserCache
from apps.management.embedding_preview import PREVIEW_TASK, QUERY_TASK, run_preview
from apps.management.models import ModelFault, from_environment
from apps.management.queue import _event, job_key
from apps.management.registry import ACTIVE_SOURCE, now, transaction, verify_project
from apps.management.sbom import installed_sbom
from apps.management.settings import resolve
from apps.management.snapshots import freeze
from packages.compiler.build import Source, build_package
from packages.compiler.ingest import Limits, SourceFile, import_archive, import_file, inventory_hash
from packages.compiler.model import canonical, identity
from packages.contracts import parse_json
from packages.knowledge import file_digest


def load_bitbucket(profile):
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


def _acquire(root, row, profile):
    limits = Limits()
    if row["kind"] == "git":
        with load_bitbucket(profile) as source, tempfile.TemporaryFile() as archive:
            revision = source.pin(row["repository_ref"], row["default_branch"])
            source.archive(row["repository_ref"], revision, archive, limits.archive)
            files = import_archive(archive, limits)
        subpath = row["subpath"]
        if subpath != ".":
            files = tuple(item for item in files if item.path.startswith(subpath + "/"))
        return revision, files
    receipt = root / "quarantine" / str(row["input_handle"])
    if not receipt.is_file() or file_digest(receipt) != row["upload_checksum"]:
        raise ValueError("IMPORT_INTEGRITY_FAILED")
    filename = parse_json(row["config_json"])["filename"]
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
        if not 1 <= len(source_ids) <= 512:
            raise ValueError("BUILD_SOURCE_LIMIT")
        sources = []
        for identifier in sorted(source_ids):
            row = db.execute(f"SELECT id,resource_version,kind FROM source_config s WHERE id=? AND project_id=? AND {ACTIVE_SOURCE}",
                             (identifier, project)).fetchone()
            if row is None:
                raise PermissionError("SOURCE_PROJECT_MISMATCH")
            sources.append(dict(row))
        expected = [entry[0] for entry in db.execute(
            "SELECT source_key FROM source_config WHERE project_id=? AND required_for_publish=1 ORDER BY source_key",
            (project,),
        )]
        selection = dict(sources=sources, mode=mode, expected=expected)
        fingerprint = identity(project, selection, request_key)
        local_only = all(row["kind"] != "git" for row in sources)
        existing = db.execute(
            "SELECT j.id FROM job j JOIN task t ON t.job_id=j.id WHERE j.project_id=? AND t.task_key='acquire' "
            "AND t.input_fingerprint=? AND (j.status IN ('QUEUED','RUNNING','CANCELLING') OR ?) "
            "ORDER BY j.created_at DESC LIMIT 1", (project, fingerprint, bool(request_key) or local_only),
        ).fetchone()
        if existing:
            return existing[0]
        job, stamp = str(uuid4()), now()
        db.execute(
            "INSERT INTO job (id,project_id,idempotency_key,status,stage,created_by,created_at,updated_by,updated_at) "
            "VALUES (?,?,?,'QUEUED','snapshot',?,?,?,?)",
            (job, project, identity(fingerprint, job), actor, stamp, actor, stamp),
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
                "SELECT s.*,r.content_sha256 AS upload_checksum FROM source_config s "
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
        details = {"source_number": position, "source_total": len(records), "source_kind": row["kind"]}
        queue.progress(lease, "snapshot", "SOURCE_STARTED", task=intake["id"], details=details)
        revision, files = _acquire(root, row, profiles.get(row["id"]))
        _save_object(root / "snapshots", inventory_hash(files), canonical([asdict(item) for item in files]).encode())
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


def source_revision(row, profile=None):
    if row["kind"] == "git":
        if profile is None:
            raise ValueError("CONNECTION_PROJECT_MISMATCH")
        with load_bitbucket(profile) as source:
            return source.pin(row["repository_ref"], row["default_branch"])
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
            rows = db.execute("SELECT s.*,r.content_sha256 AS upload_checksum FROM source_config s "
                              "LEFT JOIN import_receipt r ON s.input_handle=r.id AND r.project_id=s.project_id AND r.status='VALIDATED' "
                              f"WHERE s.project_id=? AND {ACTIVE_SOURCE} ORDER BY s.id", (project,)).fetchall()
            previous = db.execute("SELECT ss.id,ss.config_sha256 FROM source_snapshot ss JOIN job j ON j.source_snapshot_id=ss.id "
                                  "WHERE ss.project_id=? AND j.status='SUCCEEDED' ORDER BY ss.created_at DESC,ss.id DESC LIMIT 1",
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
                    observed[row["id"]] = source_revision(row, profile)
                except (ValueError, OSError):
                    break
            if not rows or len(observed) != len(rows):
                continue
            versions = {row["id"]: row["resource_version"] for row in rows}
            if old_revisions != observed or old_versions and versions != old_versions:
                key = identity("auto-build", project, previous[0] if previous else None, observed, versions)
                queue_build(queue, project, list(observed), "reuse_validated_cache", key,
                            actor="cortex-source-poll", project_codes={code})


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
        config_record = db.execute("SELECT checkpoint_json FROM task WHERE job_id=? AND task_key='acquire'",
                                   (lease.job,)).fetchone()
        items = db.execute(
            "SELECT i.*,s.source_key,s.kind FROM source_snapshot_item i "
            "JOIN source_config s ON s.id=i.source_config_id AND s.project_id=? WHERE i.source_snapshot_id=?",
            (state["project_id"], state["source_snapshot_id"]),
        ).fetchall()
    if prior:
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
        reuse_cache = parse_json(config_record[0])["mode"] == "reuse_validated_cache"
    else:
        reuse_cache = state["idempotency_key"] == job_key(state["project_id"], state["source_snapshot_id"], config, "normal")
    if reuse_cache:
        dependencies = file_digest(Path(__file__).with_name("requirements.txt"))
        cache = ParserCache(queue.path, root / "parser-cache", state["project_id"], dependencies)
    package = str(uuid4())
    destination = root / "packages" / package
    progress_codes = {"parse": "PARSE_STARTED", "resolve": "RESOLUTION_STARTED", "index": "INDEX_STARTED",
                      "validate": "VALIDATION_STARTED"}
    try:
        policy = BuildPolicy.environment()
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
            manifest = build_package(destination, project, state["source_snapshot_id"], sources, package_id=package,
                                     expected_sources=set(plan["expected"]) | {source.key for source in sources}, cache=cache,
                                     on_stage=lambda stage: queue.progress(lease, stage, progress_codes[stage]),
                                     enrich=models.enrich if models else None,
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
        db.execute(
            "INSERT INTO build_artifact VALUES (?,?,?,?,?,?,?,'VALIDATED',NULL,NULL,NULL,?)",
            (str(uuid4()), lease.job, state["project_id"], state["source_snapshot_id"], package, manifest_hash,
             f"packages/{package}", now()),
        )
        timestamp, task = now(), str(uuid4())
        db.execute("INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint,output_ref,attempt_count,"
                   "checkpoint_json,started_at,finished_at) VALUES (?,?,?,'package','SUCCEEDED',?,?,1,?,?,?)",
                   (task, lease.job, "package", state["source_snapshot_id"], package,
                    canonical({"sha256": manifest_hash}), timestamp, timestamp))
        db.execute("UPDATE job SET stage='package',completed_units=1,total_units=1,error_code=NULL,updated_by=?,updated_at=? WHERE id=?",
                   (lease.owner, timestamp, lease.job))
        if models:
            models.drop_old_vector_keys(db)
        _event(db, lease.job, "progress", timestamp, task, code="PACKAGE_READY")
    if cache and manifest["coverage"]["blocking_issue_count"] == 0:
        cache.invalidate_missing()
