"""Snapshot'tan yerel ve etkin olmayan paket üretir."""
import os
import re
import sqlite3
import tempfile
from contextlib import ExitStack, closing, nullcontext
from dataclasses import asdict, replace
from functools import partial
from pathlib import Path
from uuid import uuid4

from apps.management.analysis_engine import ANALYSIS_VERSIONS, EXACT_VERSIONS, IMPORT_VERSIONS, MODEL_SCOPES, AnalysisEngine, structural_plan
from apps.management.bitbucket import Bitbucket, branch_ref
from apps.management.bitbucket_profiles import PRIVATE_PROFILE, client_for_profile
from apps.management.build_models import BuildModels, BuildPolicy
from apps.management.cache import ParserCache
from apps.management.catalog import candidate_catalog
from apps.management.embedding_preview import PREVIEW_TASK, QUERY_TASK, run_preview
from apps.management.local_sources import import_folder
from apps.management import build_progress, incremental, instructions, oracle_sources, specialist_profiles
from apps.management.model_catalog import job_configuration
from apps.management.models import EMBEDDING, ModelFault, from_environment
from apps.management.queue import _event, job_key
from apps.management.registry import ACTIVE_SOURCE, SOURCE_KIND, SOURCE_NAME, now, source_scope, transaction, verify_project
from apps.management.sbom import installed_sbom
from apps.management.settings import resolve, BUILD_FIELDS, settings_values
from apps.management.snapshots import freeze
from packages.compiler.build import COMPILER, POLICY, REDACTION, Source, analyze, build_package
from packages.compiler.embedding import PreviousVectors, _batches
from packages.compiler.ingest import Limits, SourceFile, digest, import_archive, import_file, inventory_hash
from packages.compiler.model import canonical, identity
from packages.contracts import parse_json, read_manifest
from packages.knowledge import file_digest, open_package
from packages.knowledge.current import IDENTIFIER
from packages.knowledge.vectors import CONTEXT_PREPROCESSING, LEGACY_PREPROCESSING


ANALYSIS_ROLES = ("discovery", "analysis", "synthesis", "verification", "vectorize")


def load_bitbucket(profile):
    if profile is None or profile["server_profile"] == "bitbucket-yerel":
        from apps.management.connection_settings import bitbucket_client
        return bitbucket_client()
    if profile["server_profile"] == PRIVATE_PROFILE:
        return client_for_profile(profile)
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


def _save_object(root, checksum, data, *, replace=False, suffix=".json"):
    root.mkdir(parents=True, exist_ok=True)
    target = root / f"{checksum}{suffix}"
    if not replace and target.is_file():
        return
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as file:
        temporary = Path(file.name)
        try:
            if isinstance(data, bytes):
                file.write(data)
            else:
                for chunk in data:
                    file.write(chunk)
            file.flush()
            os.fsync(file.fileno())
            file.close()
            os.replace(temporary, target)
        finally:
            file.close()
            temporary.unlink(missing_ok=True)


MAX_SNAPSHOT_ARTIFACT = 400 * 1024**2


def _snapshot_lines(files):
    size = 0
    for item in files:
        line = canonical(asdict(item)).encode() + b"\n"
        size += len(line)
        if size > MAX_SNAPSHOT_ARTIFACT:
            raise ValueError("SNAPSHOT_RESOURCE_LIMIT")
        yield line


def _read_snapshot(root, checksum):
    if not re.fullmatch(r"[a-f0-9]{64}", checksum):
        raise ValueError("SNAPSHOT_INTEGRITY_FAILED")
    path = root / f"{checksum}.jsonl"
    if path.is_symlink():
        raise ValueError("SNAPSHOT_INTEGRITY_FAILED")
    if path.is_file():
        if path.stat().st_size > MAX_SNAPSHOT_ARTIFACT:
            raise ValueError("SNAPSHOT_RESOURCE_LIMIT")
        with path.open("rb") as archive:
            files = tuple(SourceFile(**parse_json(line)) for line in archive)
    else:
        path = root / f"{checksum}.json"
        if path.is_symlink():
            raise ValueError("SNAPSHOT_INTEGRITY_FAILED")
        if path.stat().st_size > MAX_SNAPSHOT_ARTIFACT:
            raise ValueError("SNAPSHOT_RESOURCE_LIMIT")
        files = tuple(SourceFile(**entry) for entry in parse_json(path.read_bytes()))
    if inventory_hash(files) != checksum:
        raise ValueError("SNAPSHOT_INTEGRITY_FAILED")
    return files


def _previous_sources(db, root, state, lease, pinned, *, daily=False):
    previous = incremental.baseline(db, state["project_id"], lease.job, state["created_at"], package_id=pinned, daily=daily)
    if previous is None:
        return {}
    frozen = db.execute("SELECT config_sha256 FROM source_snapshot WHERE id=? AND project_id=?",
                        (previous["source_snapshot_id"], state["project_id"])).fetchone()
    if not frozen or not re.fullmatch(r"[a-f0-9]{64}", frozen[0]):
        return {}
    try:
        plan = parse_json((root / "snapshot-policies" / f"{frozen[0]}.json").read_bytes())
    except (OSError, ValueError):
        return {}
    if identity(plan) != frozen[0]:
        return {}
    return {source: (revision, checksum, plan.get("versions", {}).get(source), plan.get("git_profiles", {}).get(source))
            for source, revision, checksum in db.execute(
                "SELECT source_config_id,revision,content_sha256 FROM source_snapshot_item WHERE source_snapshot_id=?",
                (previous["source_snapshot_id"],),
            )}


class OracleCheckpoint:
    def __init__(self, queue, lease, root, task, row, profile, details):
        self.queue, self.lease, self.task, self.details = queue, lease, task, details
        self.root = root / "oracle-acquisitions"
        self.source = row["id"]
        self.scope = identity(lease.job, self.source, row["resource_version"], profile["resource_version"],
                              profile["target_fingerprint"], oracle_sources.oracle.ADAPTER)
        self.coverage = None

    def _state(self, db):
        if self.queue._owned(db, self.lease, self.queue._time())["status"] != "RUNNING":
            raise ValueError("ORACLE_CANCELLED")

    def start(self, signal, inventory):
        self.inventory = identity(self.scope, signal)
        self.slots = self.root / self.inventory
        encoded = canonical(inventory).encode()
        checksum = digest(encoded)
        with transaction(self.queue.path) as db:
            self._state(db)
            _save_object(self.root / "inventory", checksum, encoded)
            self._update(db, {"inventory_sha256": checksum, "signal": signal})

    def _update(self, db, values):
        task = db.execute("SELECT checkpoint_json FROM task WHERE id=?", (self.task,)).fetchone()
        checkpoint = parse_json(task["checkpoint_json"])
        acquisition = checkpoint.setdefault("oracle_acquisition", {}).setdefault(self.source, {})
        if "signal" in values and acquisition.get("signal") != values["signal"]:
            acquisition.clear()
        acquisition.update(values)
        db.execute("UPDATE task SET checkpoint_json=? WHERE id=?", (canonical(checkpoint), self.task))

    def load(self, row):
        slot = self.slots / f"{identity(row)}.json"
        try:
            pointer = slot.read_bytes()
            if len(pointer) != 66:
                return None
            checksum = parse_json(pointer)
            if not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-f]{64}", checksum):
                return None
            path = self.root / "objects" / f"{checksum}.json"
            if path.stat().st_size > 4 * Limits().file:
                return None
            encoded = path.read_bytes()
            if digest(encoded) != checksum:
                return None
            entry = parse_json(encoded)
            if entry["inventory"] != self.inventory or tuple(entry["row"]) != row:
                return None
            return [SourceFile(**item) for item in entry["files"]]
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def save(self, row, files):
        encoded = canonical({"inventory": self.inventory, "row": row,
                             "files": [asdict(file) for file in files]}).encode()
        checksum = digest(encoded)
        with transaction(self.queue.path) as db:
            self._state(db)
            _save_object(self.root / "objects", checksum, encoded, replace=True)
            _save_object(self.slots, identity(row), canonical(checksum).encode(), replace=True)

    def progress(self, total, completed, results):
        counts = {"oracle_total": total, "oracle_completed": completed,
                  "oracle_acquired": results["acquired"], "oracle_unavailable": results["unavailable"]}
        with transaction(self.queue.path) as db:
            self._state(db)
            stamp = self.queue._time()
            self._update(db, counts)
            _event(db, self.lease.job, "progress", stamp, self.task, code="ORACLE_OBJECTS_ACQUIRED",
                   details=self.details | counts)

    def finish(self, coverage):
        self.coverage = {key: value for key, value in coverage.items() if key != "by_schema_type"}
        with transaction(self.queue.path) as db:
            self._state(db)
            encoded = canonical(coverage).encode()
            checksum = digest(encoded)
            _save_object(self.root / "coverage", checksum, encoded)
            self._update(db, {"coverage_sha256": checksum})


def _acquire(root, row, profile, project_code, stopped=None, *, checkpoint=None, previous=None):
    limits = Limits()
    if row["kind"] == "git":
        with load_bitbucket(profile) as source, tempfile.TemporaryFile() as archive:
            revision = source.pin(row["repository_ref"], branch_ref(row["default_branch"]))
            if previous and revision == previous[0]:
                return revision, _read_snapshot(root / "snapshots", previous[1])
            source.archive(row["repository_ref"], revision, archive, limits.archive)
            files = import_archive(archive, limits)
        subpath = row["subpath"]
        if subpath != ".":
            files = tuple(item for item in files if item.path.startswith(subpath + "/"))
            if not files:
                raise ValueError("BITBUCKET_PATH_NOT_FOUND")
        return revision, files
    config = parse_json(row["config_json"])
    if config.get("acquisition") == oracle_sources.KIND:
        return oracle_sources.acquire(row, profile, project_code, stopped, checkpoint=checkpoint)
    if folder := config.get("folder_path"):
        files = import_folder(folder, root, project_code, limits, stopped=stopped)
        return inventory_hash(files), files
    receipt = root / "quarantine" / str(row["input_handle"])
    if not receipt.is_file() or file_digest(receipt) != row["upload_checksum"]:
        raise ValueError("IMPORT_INTEGRITY_FAILED")
    if previous and previous[0] == row["upload_checksum"]:
        return previous[0], _read_snapshot(root / "snapshots", previous[1])
    filename = config["filename"]
    kind = row["kind"]
    with receipt.open("rb") as file:
        if kind == "odi_export":
            from packages.compiler.odi_import import import_odi
            files = import_odi(file, filename)
        else:
            files = (import_archive(file, limits, kind=kind) if filename.lower().endswith(".zip")
                     else (import_file(file, filename, limits, kind=kind),))
    return row["upload_checksum"], files


def new_policy(db):
    configuration = job_configuration(db)
    if configuration:
        fields = {key: BUILD_FIELDS[key] for key in ("embedding_deployment_sha256", "encoding", "analysis_workers")}
        try:
            values = settings_values(fields.values())
        except (ValueError, OSError):
            raise ModelFault("BUILD_MODEL_POLICY_INVALID") from None
        return BuildPolicy.from_settings(configuration | {"unlimited": True}
                                         | {key: values[name] for key, name in fields.items()})
    policy = BuildPolicy.new_environment()
    profiles = specialist_profiles.profiles(db)
    if policy is None or not profiles:
        return policy
    active = [profile for profile in profiles if profile["enabled"]]
    if any(profile["alias"] is not None for profile in active):
        raise ModelFault("MODEL_ASSIGNMENT_UNAVAILABLE")
    return replace(policy, specialist_profiles=[profile | {"alias": policy.specialist, "effort": None} for profile in active])


def _previous_oracle_snapshot(db, project, source):
    # Başarılı ve paket bütünlüğü doğrulanmış işlerde aynı kaynak/profil sürümünü seç.
    row = db.execute(
        """SELECT ss.id FROM source_snapshot ss
           JOIN source_snapshot_item i ON i.source_snapshot_id=ss.id AND i.source_config_id=?
           JOIN job j ON j.source_snapshot_id=ss.id AND j.project_id=ss.project_id AND j.status='SUCCEEDED'
           JOIN build_artifact a ON a.job_id=j.id AND a.project_id=j.project_id AND a.source_snapshot_id=ss.id
           JOIN task t ON t.job_id=j.id AND t.task_key='acquire'
           JOIN json_each(t.checkpoint_json,'$.sources') selected
           WHERE ss.project_id=? AND a.status IN ('VALIDATED','APPROVED')
             AND json_extract(selected.value,'$.id')=i.source_config_id
             AND json_extract(selected.value,'$.resource_version')=?
             AND json_extract(selected.value,'$.oracle_profile_version')=?
             AND json_extract(selected.value,'$.oracle_snapshot') IS NULL
           ORDER BY ss.created_at DESC,ss.id DESC LIMIT 1""",
        (source["id"], project, source["resource_version"], source["oracle_profile_version"]),
    ).fetchone()
    if row is None:
        raise ValueError("ORACLE_SNAPSHOT_UNAVAILABLE")
    return row[0]


def _previous_oracle_snapshot_for_package(path, project, package):
    with transaction(path) as db:
        return db.execute("SELECT source_snapshot_id FROM build_artifact WHERE package_id=? AND project_id=?",
                          (package, project)).fetchone()[0]


def _reused_oracle_input(path, root, project, snapshot, source, target):
    with transaction(path) as db:
        row = db.execute(
            """SELECT ss.config_sha256,i.revision,i.content_sha256,ss.created_at FROM source_snapshot ss
               JOIN source_snapshot_item i ON i.source_snapshot_id=ss.id
               WHERE ss.id=? AND ss.project_id=? AND i.source_config_id=?""", (snapshot, project, source["id"]),
        ).fetchone()
    if row is None or not re.fullmatch(r"[a-f0-9]{64}", row[0]):
        raise ValueError("ORACLE_SNAPSHOT_UNAVAILABLE")
    config, revision, checksum, acquired_at = row
    try:
        path = root / "snapshot-policies" / f"{config}.json"
        if path.is_symlink() or path.stat().st_size > 1_048_576:
            raise ValueError("SNAPSHOT_POLICY_INVALID")
        saved = parse_json(path.read_bytes())
        if identity(saved) != config or saved["versions"][source["id"]] != source["resource_version"]:
            raise ValueError("SNAPSHOT_POLICY_INVALID")
        metadata = saved["oracle_inputs"][source["id"]]
        if metadata["adapter"] != oracle_sources.oracle.ADAPTER or metadata["environment"] != target.environment:
            raise ValueError("SNAPSHOT_POLICY_INVALID")
        return revision, _read_snapshot(root / "snapshots", checksum), metadata["coverage"], metadata.get("frozen_at", acquired_at)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise ValueError("ORACLE_SNAPSHOT_INTEGRITY_FAILED") from error


def queue_build(queue, project, source_ids, mode, request_key=None, *, actor, project_codes, structural_only=None,
                embedding_only=False, reuse_oracle_snapshot=False, daily=False):
    if embedding_only and structural_only:
        raise ValueError("BUILD_MODE_CONFLICT")
    with transaction(queue.path) as db:
        verify_project(db, project, project_codes)
        requested = None if source_ids is None else sorted(source_ids)
        request_fingerprint = identity(mode, requested, True) if structural_only else identity(mode, requested)
        if embedding_only:
            request_fingerprint = identity(mode, requested, "embedding_only")
        elif structural_only is False:
            request_fingerprint = identity(mode, requested, "configured_model_policy")
        if reuse_oracle_snapshot:
            request_fingerprint = identity(request_fingerprint, "reuse_oracle_snapshot")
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
        if daily and db.execute(
            "SELECT 1 FROM job WHERE project_id=? AND status IN ('QUEUED','RUNNING','CANCELLING')", (project,),
        ).fetchone():
            raise ValueError("SCAN_IN_PROGRESS")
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
        oracle_selected = False
        for source in sources:
            if source["kind"] == oracle_sources.KIND:
                oracle_selected = True
                current = db.execute("SELECT * FROM source_config WHERE project_id=? AND id=?",
                                     (project, source["id"])).fetchone()
                profile = oracle_sources.profile_for_source(db, current)
                source["oracle_profile_version"] = profile["resource_version"]
                if reuse_oracle_snapshot:
                    source["oracle_snapshot"] = _previous_oracle_snapshot(db, project, source)
        if reuse_oracle_snapshot and not oracle_selected:
            raise ValueError("ORACLE_SNAPSHOT_SOURCE_REQUIRED")
        # Eski Oracle istekleri yapısal varsayımı korur. UI ve yeni istemciler modu açıkça seçer.
        if structural_only is None and oracle_selected and not embedding_only:
            structural_only = True
        policy = None if structural_only else new_policy(db)
        if daily and policy is None:
            raise ModelFault("BUILD_MODEL_POLICY_REQUIRED")
        if (embedding_only or oracle_selected and structural_only is False) and policy is None:
            raise ModelFault("BUILD_MODEL_POLICY_REQUIRED")
        if not daily and policy and policy.embedding_alias != EMBEDDING:
            raise ModelFault("BUILD_EMBEDDING_PROFILE_UNSUPPORTED")
        if policy:
            policy = replace(policy, instruction_versions=instructions.freeze(db, project))
        settings = policy.as_settings() if policy else None
        policy_fingerprint = identity(settings) if settings else None
        selection = dict(sources=sources, mode=mode, expected=sorted(row["source_key"] for row in active),
                         source_scope="full" if len(selected) == len(active) else "partial",
                         analysis_grouping="oracle-schema-v1")
        if daily:
            selection["daily"] = True
            selection["semantic_only"] = True
            selection["analysis_join_grouping"] = "verified-column-pair-v1"
        if structural_only:
            selection["structural_only"] = True
        if policy_fingerprint is not None:
            selection["model_policy"] = policy_fingerprint
            selection["embedding_preprocessing"] = CONTEXT_PREPROCESSING
            if not embedding_only:
                selection["analysis_wire_format"] = "claims-json-schema-v1"
                selection["analysis_statement_recovery"] = "truncated-v1"
        if embedding_only:
            selection["embedding_only"] = True
        if mode == "incremental":
            selection["analysis_accounting"] = 2
            baseline = incremental.baseline(db, project, "", now(), daily=daily)
            selection["baseline_package"] = baseline["package_id"] if baseline else None
        fingerprint = identity(project, selection, request_key, COMPILER)
        if idempotency:
            selection["request_fingerprint"] = request_fingerprint
        fixed_inputs = all(row["kind"] not in {"git", "local_folder", oracle_sources.KIND} for row in sources)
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
        db.execute(
            "INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint,checkpoint_json,started_at,finished_at) "
            "VALUES (?,?,'build-policy','settings','SUCCEEDED',?,?,?,?)",
            (str(uuid4()), job, identity(settings), canonical(settings), stamp, stamp),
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
        pinned = selection.get("baseline_package")
        if pinned:
            previous_sources = _previous_sources(db, root, state, lease, pinned, daily=bool(selection.get("daily")))
        elif selection.get("daily"):
            previous_sources = _previous_sources(db, root, state, lease, None)
        else:
            previous_sources = {}
        records, profiles = [], {}
        selected_ids = {source["id"] for source in selection["sources"]}
        inherited = {}
        if selection.get("daily") and pinned:
            previous = db.execute(
                "SELECT i.source_config_id,i.revision,i.content_sha256 FROM build_artifact a "
                "JOIN source_snapshot_item i ON i.source_snapshot_id=a.source_snapshot_id "
                "JOIN source_config s ON s.id=i.source_config_id AND s.project_id=a.project_id "
                f"WHERE a.package_id=? AND a.project_id=? AND {ACTIVE_SOURCE}", (pinned, project),
            )
            inherited = {row[0]: tuple(row[1:]) for row in previous if row[0] not in selected_ids}
        wanted = selection["sources"] + [{"id": key} for key in inherited]
        for selected in wanted:
            source_id = selected["id"]
            row = db.execute(
                f"SELECT s.*,{SOURCE_KIND} AS effective_kind,r.content_sha256 AS upload_checksum FROM source_config s "
                "LEFT JOIN import_receipt r ON s.input_handle=r.id AND r.status='VALIDATED' AND r.project_id=s.project_id "
                f"WHERE s.id=? AND s.project_id=? AND {ACTIVE_SOURCE}", (source_id, project),
            ).fetchone()
            if row is None:
                raise ValueError("SOURCE_PROJECT_MISMATCH")
            if row["resource_version"] != selected.get("resource_version", row["resource_version"]):
                raise ValueError("SOURCE_CHANGED")
            if row["kind"] == "git":
                profile = db.execute(
                    "SELECT * FROM connection_profile WHERE id=? AND project_id=?",
                    (row["connection_profile_id"], project),
                ).fetchone()
                if profile is None:
                    raise ValueError("CONNECTION_PROJECT_MISMATCH")
                profiles[source_id] = profile
            elif row["effective_kind"] == oracle_sources.KIND:
                profile = oracle_sources.profile_for_source(db, row)
                if source_id not in inherited and profile["resource_version"] != selected.get("oracle_profile_version"):
                    raise ValueError("ORACLE_PROFILE_CHANGED")
                profiles[source_id] = profile
            records.append(row)
        db.execute("UPDATE task SET status='RUNNING',attempt_count=attempt_count+1,started_at=? WHERE id=?",
                   (now(), intake["id"]))
    acquisitions, oracle_coverage, oracle_frozen_at, unavailable = {}, {}, {}, set()
    selected_by_id = {entry["id"]: entry for entry in selection["sources"]}
    incremental_mode = selection["mode"] == "incremental"
    saved_sources = selection.get("source_checkpoints", {}) if incremental_mode else {}
    for position, row in enumerate(records, 1):
        if stopped.is_set():
            return
        details = {"source_number": position, "source_total": len(records), "source_kind": row["effective_kind"]}
        queue.progress(lease, "snapshot", "SOURCE_STARTED", task=intake["id"], details=details)
        try:
            profile = profiles.get(row["id"])
            pinned = saved_sources.get(row["id"])
            if row["id"] in inherited:
                revision, checksum = inherited[row["id"]]
                files = _read_snapshot(root / "snapshots", checksum)
                if row["effective_kind"] == oracle_sources.KIND:
                    snapshot = _previous_oracle_snapshot_for_package(queue.path, project, selection["baseline_package"])
                    target = oracle_sources.target_for_profile(profile, project_code)
                    revision, files, coverage, acquired_at = _reused_oracle_input(
                        queue.path, root, project, snapshot, row, target,
                    )
                    oracle_coverage[row["id"]], oracle_frozen_at[row["id"]] = coverage, acquired_at
            elif pinned and row["effective_kind"] != oracle_sources.KIND:
                revision = pinned["revision"]
                files = _read_snapshot(root / "snapshots", pinned["sha256"])
            elif row["effective_kind"] == oracle_sources.KIND:
                oracle_snapshot = selected_by_id[row["id"]].get("oracle_snapshot")
                if oracle_snapshot:
                    target = oracle_sources.target_for_profile(profile, project_code)
                    revision, files, coverage, acquired_at = _reused_oracle_input(
                        queue.path, root, project, oracle_snapshot, row, target,
                    )
                    oracle_coverage[row["id"]] = coverage
                    oracle_frozen_at[row["id"]] = acquired_at
                else:
                    checkpoint = OracleCheckpoint(queue, lease, root, intake["id"], row, profile, details)
                    revision, files = _acquire(root, row, profile, project_code, stopped, checkpoint=checkpoint)
                    oracle_coverage[row["id"]] = checkpoint.coverage
            else:
                previous = previous_sources.get(row["id"])
                profile_version = profile["resource_version"] if profile else None
                if previous and previous[2:] == (row["resource_version"], profile_version):
                    revision, files = _acquire(root, row, profile, project_code, stopped, previous=previous[:2])
                else:
                    revision, files = _acquire(root, row, profile, project_code, stopped)
        except (ValueError, PermissionError, OSError) as error:
            if stopped.is_set():
                return
            if incremental_mode and not selection.get("daily") and not selected_by_id[row["id"]].get("oracle_snapshot"):
                unavailable.add(row["id"])
                queue.progress(lease, "snapshot", "SOURCE_UNAVAILABLE", task=intake["id"], details=details)
                continue
            if row["effective_kind"] == oracle_sources.KIND:
                code = str(error) if str(error) in oracle_sources.ERRORS else "ORACLE_METADATA_UNAVAILABLE"
                with transaction(queue.path) as db:
                    queue._owned(db, lease, queue._time())
                    db.execute("UPDATE job SET error_code=? WHERE id=?", (code, lease.job))
            elif selection.get("daily"):
                with transaction(queue.path) as db:
                    queue._owned(db, lease, queue._time())
                    db.execute("UPDATE job SET error_code='SCAN_SOURCE_UNAVAILABLE' WHERE id=?", (lease.job,))
            raise
        checksum = inventory_hash(files)
        if row["id"] in inherited:
            pass
        elif row["effective_kind"] == oracle_sources.KIND:
            if not selected_by_id[row["id"]].get("oracle_snapshot"):
                _save_object(root / "snapshots", checksum, _snapshot_lines(files), suffix=".jsonl", replace=True)
        else:
            payload = canonical([asdict(item) for item in files]).encode()
            if len(payload) > MAX_SNAPSHOT_ARTIFACT:
                raise ValueError("SNAPSHOT_RESOURCE_LIMIT")
            _save_object(root / "snapshots", checksum, payload)
        acquisitions[row["id"]] = revision, files
        if incremental_mode and row["id"] not in inherited and row["effective_kind"] != oracle_sources.KIND and not pinned:
            saved_sources[row["id"]] = {"revision": revision, "sha256": checksum}
            with transaction(queue.path) as db:
                if queue._owned(db, lease, queue._time())["status"] != "RUNNING":
                    return
                db.execute("UPDATE task SET checkpoint_json=json_set(checkpoint_json,'$.source_checkpoints',json(?)) WHERE id=?",
                           (canonical(saved_sources), intake["id"]))
        queue.progress(lease, "snapshot", "SOURCE_READY", task=intake["id"],
                       details=details | {"file_count": len(files)})
    if not acquisitions:
        with transaction(queue.path) as db:
            queue._owned(db, lease, queue._time())
            db.execute("UPDATE job SET error_code='SNAPSHOT_NO_AVAILABLE_SOURCE' WHERE id=?", (lease.job,))
        raise ValueError("SNAPSHOT_NO_AVAILABLE_SOURCE")
    fingerprint = identity(sorted((row["source_key"], row["resource_version"], row["component_id"], row["kind"],
                                  bool(row["required_for_publish"])) for row in records))
    with transaction(queue.path) as db:
        if queue._owned(db, lease, queue._time())["status"] != "RUNNING":
            return
        for row in records:
            current = db.execute("SELECT * FROM source_config WHERE id=?", (row["id"],)).fetchone()
            if not current or current["resource_version"] != row["resource_version"]:
                raise ValueError("SOURCE_CHANGED")
            if row["kind"] == "git":
                current_profile = db.execute("SELECT resource_version FROM connection_profile WHERE id=? AND project_id=?",
                                             (row["connection_profile_id"], project)).fetchone()
                if current_profile is None or current_profile[0] != profiles[row["id"]]["resource_version"]:
                    raise ValueError("CONNECTION_PROFILE_CHANGED")
            if row["effective_kind"] == oracle_sources.KIND and (
                oracle_sources.profile_for_source(db, current)["resource_version"] != profiles[row["id"]]["resource_version"]
            ):
                raise ValueError("ORACLE_PROFILE_CHANGED")
        if selection.get("source_scope") == "full" or selection.get("daily"):
            current = {row[0] for row in db.execute(
                f"SELECT s.id FROM source_config s WHERE s.project_id=? AND {ACTIVE_SOURCE}", (project,),
            )}
            if selection.get("daily"):
                expected_now = {row[0] for row in db.execute(
                    f"SELECT source_key FROM source_config s WHERE s.project_id=? AND {ACTIVE_SOURCE}", (project,),
                )}
                if expected_now != set(selection["expected"]):
                    raise ValueError("SOURCE_CHANGED")
                scope = "full" if current == set(acquisitions) else "partial"
                db.execute("UPDATE task SET checkpoint_json=json_set(checkpoint_json,'$.source_scope',?) WHERE id=?",
                           (scope, intake["id"]))
            elif current != {row["id"] for row in records}:
                raise ValueError("SOURCE_CHANGED")
        source_index = identity([(key, rc[0], inventory_hash(rc[1])) for key, rc in sorted(acquisitions.items())])
        plan = {"source_index": source_index, "fingerprint": fingerprint, "expected": selection["expected"],
                "required": {row["id"]: bool(row["required_for_publish"]) for row in records},
                "versions": {row["id"]: row["resource_version"] for row in records}}
        git_profiles = {row["id"]: profiles[row["id"]]["resource_version"] for row in records if row["kind"] == "git"}
        if git_profiles:
            plan["git_profiles"] = git_profiles
        namespaces = {row["id"]: namespace for row in records
                      if (namespace := parse_json(row["config_json"]).get("binding_namespace"))}
        if namespaces:
            plan["namespaces"] = namespaces
        ddl_folders = sorted(row["id"] for row in records if row["effective_kind"] == "local_folder"
                             and parse_json(row["config_json"]).get("source_category") == "database")
        if ddl_folders:
            plan["ddl_folders"] = ddl_folders
        oracle_inputs = {}
        for row in records:
            if row["effective_kind"] == oracle_sources.KIND and row["id"] in acquisitions:
                target = oracle_sources.target_for_profile(profiles[row["id"]], project_code)
                oracle_inputs[row["id"]] = {"adapter": oracle_sources.oracle.ADAPTER, "environment": target.environment,
                                            "source_name": parse_json(row["config_json"])["display_name"],
                                            "coverage": oracle_coverage[row["id"]]}
                if row["id"] in oracle_frozen_at:
                    oracle_inputs[row["id"]]["frozen_at"] = oracle_frozen_at[row["id"]]
        if oracle_inputs:
            plan["oracle_inputs"] = oracle_inputs
        if unavailable:
            plan["unavailable"] = sorted(unavailable)
            db.execute("UPDATE task SET checkpoint_json=json_set(checkpoint_json,'$.source_scope','partial') WHERE id=?",
                       (intake["id"],))
        config = identity(plan)
        existing = db.execute("SELECT id FROM source_snapshot WHERE project_id=? AND config_sha256=?",
                              (project, config)).fetchone()
        snapshot = existing[0] if existing else freeze(db, project, state["created_by"], {project_code},
                                                       acquisitions, config)
        _save_object(root / "snapshot-policies", config, canonical(plan).encode())
        stamp = now()
        db.execute("UPDATE job SET source_snapshot_id=?,error_code=NULL,updated_by=?,updated_at=? WHERE id=?",
                   (snapshot, lease.owner, stamp, lease.job))
        db.execute("UPDATE task SET status='SUCCEEDED',output_ref=?,finished_at=? WHERE id=?",
                   (snapshot, stamp, intake["id"]))
        _event(db, lease.job, "progress", stamp, intake["id"], code="SNAPSHOT_READY")
        build_progress.record(db, lease.job, stamp, "snapshot", "SUCCEEDED")


def source_revision(row, profile, workspace, project_code):
    if row["kind"] == "git":
        if profile is None:
            raise ValueError("CONNECTION_PROJECT_MISMATCH")
        with load_bitbucket(profile) as source:
            revision = source.pin(row["repository_ref"], branch_ref(row["default_branch"]))
            if row["subpath"] != ".":
                source.check_directory(row["repository_ref"], revision, row["subpath"])
            return revision
    config = parse_json(row["config_json"])
    if config.get("acquisition") == oracle_sources.KIND:
        return oracle_sources.read_revision(row, profile, project_code)
    if folder := config.get("folder_path"):
        return inventory_hash(import_folder(folder, workspace, project_code))
    if row["upload_checksum"] is None:
        raise ValueError("SOURCE_IMPORT_UNAVAILABLE")
    return row["upload_checksum"]


def revision_status(row, revision, baseline):
    if baseline is None:
        return "NOT_BUILT"
    if parse_json(row["config_json"]).get("acquisition") == oracle_sources.KIND:
        return "UNKNOWN" if baseline[0] == revision else "POSSIBLY_CHANGED"
    return "UNCHANGED" if baseline[0] == revision else "CHANGED"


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


def _previous_vector_index(stack, queue, root, state, project, profile, job):
    # Paket, kapsam ve embedding dağıtımı kayıtları eşleşmeden vektör kullanma.
    with transaction(queue.path) as db:
        records = db.execute(
            """SELECT a.package_id,a.manifest_sha256 FROM build_artifact a
               JOIN job j ON j.id=a.job_id AND j.project_id=a.project_id
               JOIN task t ON t.job_id=j.id AND t.task_key='build-policy'
               WHERE a.project_id=? AND a.job_id!=? AND a.created_at<=?
                 AND a.status IN ('VALIDATED','APPROVED') AND j.status='SUCCEEDED'
                 AND json_extract(t.checkpoint_json,'$.embedding_deployment_sha256')=?
               ORDER BY a.created_at DESC, a.id DESC LIMIT 8""",
            (state["project_id"], job, state["created_at"], profile.fingerprint),
        ).fetchall()
    for record in records:
        try:
            with ExitStack() as candidate:
                manifest, database = candidate_catalog(root, project, record)
                candidate.enter_context(closing(database))
                security = manifest["security"]
                if (security["policy_version"], security["redaction_version"]) != (POLICY, REDACTION):
                    continue
                stored = manifest["provenance"]["model_profile"]["embedding"]
                if not stored["enabled"] or stored["preprocessing_version"] != profile.preprocessing:
                    continue
                vectors = PreviousVectors(database, profile)
                if vectors.model:
                    stack.enter_context(candidate.pop_all())
                    return vectors
        except (OSError, ValueError, sqlite3.Error):
            continue
    return None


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
    if "EMBEDDING_INDEX_PARTIAL" in limits:
        indexing = "PARTIAL"
    elif manifest["provenance"]["model_profile"]["embedding"]["enabled"]:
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
        repair = db.execute("SELECT checkpoint_json FROM task WHERE job_id=? AND task_key='analysis-repair'",
                            (lease.job,)).fetchone()
        prepared = db.execute("SELECT checkpoint_json FROM task WHERE job_id=? AND task_key='repair-prepared' AND status='PENDING'",
                              (lease.job,)).fetchone() if repair else None
        preview = {row["task_key"]: dict(row) for row in db.execute(
            "SELECT id,task_key,status FROM task WHERE job_id=? AND task_key IN (?,?)",
            (lease.job, PREVIEW_TASK, QUERY_TASK),
        )}
        if preview:
            project = db.execute("SELECT code FROM project WHERE id=?", (state["project_id"],)).fetchone()[0]
    if repair:
        from apps.management.analysis_repair import recover_prepared_repair, repair_worker
        if prepared:
            checkpoint = parse_json(prepared[0])
            stage = root / checkpoint["stage"]
            if stage.is_file():
                recover_prepared_repair(queue, root, lease, cancelled, stage, checkpoint["index_hash"])
                return
        repair_worker(queue, root, lease, cancelled, parse_json(repair[0]))
        return
    if preview:
        run_preview(queue, lease, cancelled, project, preview)
        return
    if state["source_snapshot_id"] is None:
        build_progress.transition(queue, lease, "snapshot", "RUNNING")
        _acquire_snapshot(queue, root, lease, cancelled)
    if cancelled.is_set():
        return
    with transaction(queue.path) as db:
        state = queue._owned(db, lease, queue._time())
        if state["status"] != "RUNNING":
            return
        project = db.execute("SELECT code FROM project WHERE id=?", (state["project_id"],)).fetchone()[0]
        config, frozen_at = db.execute("SELECT config_sha256,created_at FROM source_snapshot WHERE id=? AND project_id=?",
                            (state["source_snapshot_id"], state["project_id"])).fetchone()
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
        build_progress.transition(queue, lease, "package", "RUNNING")
        queue.progress(lease, "validate", "VALIDATION_STARTED")
        if config_record and parse_json(config_record[0]).get("daily"):
            _, archived = candidate_catalog(root, project, prior)
            archived.close()
        else:
            from apps.management.publication import validate_candidate
            validate_candidate(root / "packages" / prior["package_id"], project, prior["manifest_sha256"])
        queue.progress(lease, "package", "PACKAGE_READY")
        build_progress.transition(queue, lease, "package", "SUCCEEDED")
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
        files = _read_snapshot(root / "snapshots", checksum)
        oracle_input = plan.get("oracle_inputs", {}).get(item["source_config_id"])
        kind = "ddl_export" if item["source_config_id"] in plan.get("ddl_folders", ()) else item["kind"]
        sources.append(Source(item["source_key"], kind, item["component_id"], item["revision"], files,
                              ("catalog:read", "catalog:source.read"), plan["required"][item["source_config_id"]],
                              plan.get("namespaces", {}).get(item["source_config_id"]),
                              {"frozen_at": frozen_at} | oracle_input if oracle_input else None))
    cache = None
    daily = False
    oracle_build = False
    incremental_mode = False
    full_incremental_analysis = False
    if config_record:
        saved_selection = parse_json(config_record[0])
        daily = bool(saved_selection.get("daily"))
        incremental_mode = saved_selection["mode"] == "incremental"
        full_incremental_analysis = incremental_mode and saved_selection.get("analysis_accounting") == 2
        reuse_cache = saved_selection["mode"] in {"reuse_validated_cache", "incremental"}
        partial_scope = saved_selection.get("source_scope") == "partial"
        oracle_build = any(item["kind"] == oracle_sources.KIND for item in saved_selection["sources"])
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
    baseline_db, impact_report = None, None
    if incremental_mode:
        baseline_db, impact_report = incremental.prepare(queue, lease, root, state, project, items, saved_selection, plan,
                                                        _read_snapshot)
        incremental.save_report(queue, lease, impact_report)
        if impact_report["status"] == "NO_CHANGE":
            with closing(baseline_db):
                for phase in build_progress.PHASES[1:]:
                    build_progress.transition(queue, lease, phase, "SKIPPED")
                queue.progress(lease, "snapshot", "INCREMENTAL_NO_CHANGE")
            return
    try:
        with transaction(queue.path) as db:
            queue._owned(db, lease, queue._time())
            saved = db.execute("SELECT checkpoint_json FROM task WHERE job_id=? AND task_key='build-policy'",
                               (lease.job,)).fetchone()
            if saved is None:
                policy = None if config_record and saved_selection.get("structural_only") else BuildPolicy.environment()
                settings = policy.as_settings() if policy else None
                if config_record:
                    expected_policy = saved_selection.get("model_policy")
                    if expected_policy != (identity(settings) if settings else None):
                        raise ModelFault("BUILD_MODEL_POLICY_CHANGED")
                stamp = queue._time()
                db.execute(
                    "INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint,checkpoint_json,started_at,finished_at) "
                    "VALUES (?,?,'build-policy','settings','SUCCEEDED',?,?,?,?)",
                    (str(uuid4()), lease.job, identity(settings), canonical(settings), stamp, stamp),
                )
            else:
                settings = parse_json(saved[0])
                policy = BuildPolicy.from_settings(settings) if settings is not None else None
            if incremental_mode and baseline_db is None and not daily:
                policy = None
            pinned = instructions.load(db, state["project_id"], policy.instruction_versions or {}) if policy else {}
        if policy:
            try:
                gateway = from_environment("management")
                if policy.gateway and policy.gateway != gateway.gateway_id:
                    with gateway:
                        raise ModelFault("MODEL_GATEWAY_CHANGED")
            except (OSError, ValueError):
                raise ModelFault("BUILD_MANAGEMENT_CONNECTION_UNAVAILABLE") from None
        else:
            gateway = nullcontext()
            with transaction(queue.path) as db:
                if db.execute("SELECT 1 FROM model_call c JOIN task t ON t.id=c.task_id WHERE t.job_id=? LIMIT 1",
                              (lease.job,)).fetchone():
                    raise ModelFault("BUILD_MODEL_POLICY_CHANGED")
        with ExitStack() as stack:
            client = stack.enter_context(gateway)
            if baseline_db is not None:
                stack.enter_context(closing(baseline_db))
            preprocessing = saved_selection.get("embedding_preprocessing", LEGACY_PREPROCESSING) if config_record else LEGACY_PREPROCESSING
            models = BuildModels(queue, root, lease, cancelled, client, policy, state["source_snapshot_id"], state["project_id"],
                                 _save_object, reuse_cache=reuse_cache, instructions=pinned,
                                 preprocessing=preprocessing, single_pass=daily) if policy else None
            expected = set(plan["expected"]) | {source.key for source in sources}
            snapshot = state["source_snapshot_id"]
            if models and continuation:
                origin = parse_json(continuation["checkpoint_json"] or "null") or prior
                _load_legacy_vectors(models, root, origin, project, snapshot)
            embedding_only = config_record and saved_selection.get("embedding_only")
            group_oracle = bool(config_record and saved_selection.get("analysis_grouping") == "oracle-schema-v1")
            strict_claim_schema = bool(config_record and saved_selection.get("analysis_wire_format") == "claims-json-schema-v1")
            recover_truncated_statements = bool(config_record and saved_selection.get("analysis_statement_recovery") == "truncated-v1")
            analysis_sources = {source.key for source in sources} if daily else expected
            engine = (AnalysisEngine(models, analysis_sources, sources, group_oracle=group_oracle,
                                     strict_claim_schema=strict_claim_schema,
                                     recover_truncated_statements=recover_truncated_statements,
                                     semantic_only=bool(config_record and saved_selection.get("semantic_only")),
                                     skip_resolved_joins=bool(config_record and saved_selection.get("analysis_join_grouping")
                                                              == "verified-column-pair-v1"))
                      if models and not embedding_only else None)
            if engine and baseline_db is not None and full_incremental_analysis:
                models.load_incremental_outputs(impact_report["previous_job"])
            vectors = None
            if models and preprocessing == CONTEXT_PREPROCESSING:
                if baseline_db is not None:
                    vectors = PreviousVectors(baseline_db, models.embedding)
                if (not vectors or not vectors.model) and reuse_cache and policy.embedding_deployment_sha256:
                    vectors = _previous_vector_index(stack, queue, root, state, project, models.embedding, lease.job)
                if vectors:
                    models.embedding_options["previous"] = vectors

            def enrich(database):
                impact = incremental.describe_impact(baseline_db, database, impact_report) if baseline_db is not None else None
                if impact_report is not None:
                    impact_report.update(parsed_files=cache.misses, reused_parses=cache.hits)
                    incremental.save_report(queue, lease, impact_report)
                if engine is None or impact is not None and not impact.bounded and not daily:
                    for phase in ("discovery", "analysis", "synthesis", "verification"):
                        build_progress.transition(queue, lease, phase, "SKIPPED")
                    result = structural_plan(database, queue, lease, snapshot, expected, sources,
                                             root / "analysis-plans", _save_object, group_oracle=group_oracle)
                    if impact is not None and not impact.bounded:
                        result.update(analysis_incomplete=True, embedding_scope_rejected=True)
                    elif incremental_mode and baseline_db is None and settings:
                        result["analysis_incomplete"] = True
                else:
                    if impact is not None and not full_incremental_analysis:
                        impact_report["reused_claims"] = incremental.reuse_reviewed_claims(
                            baseline_db, database, impact, snapshot, prompt=engine.prompt_version,
                        )
                    result = engine.enrich(database,
                                           affected=impact.affected if impact is not None and not full_incremental_analysis else None,
                                           incremental=full_incremental_analysis and baseline_db is not None)
                    if daily and result["model_execution_failed"]:
                        raise ModelFault("SCAN_ANALYSIS_INCOMPLETE")
                    if impact is not None and full_incremental_analysis:
                        impact_report["reused_claims"] = engine.counts["reused_specialist_claims"]
                        impact_report["reused_model_tasks"] = dict(models.reused_completions)
                if models is None:
                    return result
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
                                     embedding_options=models.embedding_options if models else None,
                                     sbom=None if daily else installed_sbom(), standalone=daily,
                                     on_phase=lambda phase, status: build_progress.transition(queue, lease, phase, status))
            if daily and {"EMBEDDING_SCOPE_REJECTED", "EMBEDDING_BUDGET_DEFERRED",
                          "EMBEDDING_INDEX_PARTIAL"}.intersection(manifest["coverage"]["known_limitations"]):
                (destination / "knowledge.sqlite").unlink()
                destination.rmdir()
                raise ModelFault("SCAN_ANALYSIS_INCOMPLETE")
            if impact_report is not None:
                impact_report.update(reused_vectors=vectors.reused if vectors else 0,
                                     embedding_batches=models.batch if models else 0)
                incremental.save_report(queue, lease, impact_report)
    except ModelFault as error:
        with transaction(queue.path) as db:
            queue._owned(db, lease, queue._time())
            db.execute("UPDATE job SET error_code=? WHERE id=?", (str(error), lease.job))
        raise ValueError("BUILD_MODEL_STEP_FAILED") from None
    finally:
        if baseline_db is not None:
            baseline_db.close()
    if cancelled.is_set():
        return
    manifest_hash = (manifest["artifacts"]["knowledge"]["sha256"] if daily else file_digest(destination / "manifest.json"))
    with transaction(queue.path) as db:
        fresh = queue._owned(db, lease, queue._time())
        if fresh["status"] != "RUNNING":
            return
        _record_indexing(db, lease.job, manifest, models)
        if oracle_build and manifest["coverage"]["blocking_issue_count"]:
            partial_scope = True
            db.execute("UPDATE task SET checkpoint_json=json_set(checkpoint_json,'$.source_scope','partial') "
                       "WHERE job_id=? AND task_key='acquire'", (lease.job,))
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
        if models and not partial_scope and not incremental_mode and manifest["provenance"]["model_profile"]["embedding"]["enabled"]:
            models.drop_old_vector_keys(db)
        _event(db, lease.job, "progress", timestamp, task, code="PACKAGE_READY")
        build_progress.record(db, lease.job, timestamp, "package", "SUCCEEDED")
    if cache and not partial_scope and not incremental_mode and manifest["coverage"]["blocking_issue_count"] == 0:
        cache.invalidate_missing()
