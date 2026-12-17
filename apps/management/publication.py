import os
import sqlite3
import stat
from contextlib import closing
from pathlib import Path
from shutil import copyfile
from tempfile import NamedTemporaryFile, TemporaryDirectory
from uuid import uuid4

from apps.management.registry import now, require_complete_sources, transaction, verify_project
from packages.compiler.build import validate_content
from packages.compiler.model import canonical
from packages.compiler.retrieval_context import validate_context
from packages.contracts import ROOT, manifest_validator
from packages.knowledge import file_digest, open_package
from packages.knowledge.catalog import CONTEXT_COMPILER_VERSIONS
from packages.knowledge.current import (
    IDENTIFIER, candidate_digest, read_bounded, read_pointer, signed_json, verify_receipt,
)
from packages.knowledge.vectors import CONTEXT_PREPROCESSING, unpack_vector


PACKAGE_ENRICHMENT_BLOCKERS = frozenset({
    "ANALYSIS_INCOMPLETE", "EMBEDDING_BUDGET_DEFERRED", "EMBEDDING_SCOPE_REJECTED", "EMBEDDING_INDEX_PARTIAL",
    "ORACLE_SNAPSHOT_SCOPE_OVERLAP",
})


def require_publishable_coverage(manifest):
    coverage = manifest["coverage"]
    if coverage["blocking_issue_count"]:
        raise ValueError("PACKAGE_COVERAGE_BLOCKED")
    if PACKAGE_ENRICHMENT_BLOCKERS.intersection(coverage["known_limitations"]):
        raise ValueError("PACKAGE_ENRICHMENT_BLOCKED")


def _schema(connection):
    return connection.execute("SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name").fetchall()


def _verify_vectors(db, manifest):
    profile = manifest["provenance"]["model_profile"]["embedding"]
    models = db.execute("SELECT model_alias,deployment_fingerprint,dimensions,dtype,metric,normalized "
                        "FROM vector_model").fetchall()
    if not profile["enabled"]:
        if models or db.execute("SELECT 1 FROM chunk_vector LIMIT 1").fetchone():
            raise ValueError("EMBEDDING_MANIFEST_MISMATCH")
        return
    if models != [(profile["model_id"], profile["model_revision"], profile["dimensions"], "float32-le", "cosine", 1)]:
        raise ValueError("EMBEDDING_MANIFEST_MISMATCH")
    chunks = db.execute("SELECT count(*) FROM chunk").fetchone()[0]
    vectors = db.execute("SELECT count(*) FROM chunk_vector").fetchone()[0]
    partial = "EMBEDDING_INDEX_PARTIAL" in manifest["coverage"]["known_limitations"]
    if chunks != vectors and not (partial and 0 < vectors < chunks and profile["preprocessing_version"] == CONTEXT_PREPROCESSING):
        raise ValueError("EMBEDDING_COVERAGE_MISMATCH")
    if partial and db.execute(
        "SELECT 1 FROM chunk c WHERE c.verification_status='VERIFIED' "
        "AND NOT EXISTS(SELECT 1 FROM chunk_vector v WHERE v.chunk_id=c.id) LIMIT 1"
    ).fetchone():
        raise ValueError("EMBEDDING_VERIFIED_COVERAGE_MISMATCH")
    for dimensions, blob in db.execute("SELECT dimensions,vector FROM chunk_vector"):
        if dimensions != profile["dimensions"]:
            raise ValueError("EMBEDDING_DIMENSION_MISMATCH")
        unpack_vector(blob, dimensions)


def validate_candidate(candidate: Path, project, expected_hash, *, verify_index=True, for_publication=False):
    manifest_file = candidate / "manifest.json"
    if candidate.is_symlink() or candidate.is_junction() or manifest_file.is_symlink():
        raise ValueError("RELEASE_PATH_INVALID")
    files = {entry.name: entry for entry in candidate.iterdir()}
    if not {"manifest.json", "knowledge.sqlite"}.issubset(files) or set(files) - {
        "manifest.json", "knowledge.sqlite", "sbom.json",
    }:
        raise ValueError("RELEASE_FILE_SET_INVALID")
    if any(path.is_symlink() or not path.is_file() or path.stat().st_nlink > 1 for path in files.values()):
        raise ValueError("RELEASE_FILE_REJECTED")
    if file_digest(manifest_file) != expected_hash:
        raise ValueError("RELEASE_HASH_MISMATCH")
    manifest, db = open_package(candidate, project)
    with closing(db), closing(sqlite3.connect(":memory:")) as expected:
        expected.executescript((ROOT / "knowledge.sql").read_text(encoding="utf-8"))
        current, required = _schema(db), _schema(expected)
        context = any(row[0] == "table" and row[1] == "chunk_context" for row in current)
        if not context and manifest["provenance"]["compiler_version"] not in CONTEXT_COMPILER_VERSIONS:
            required = [row for row in required if row[2] != "chunk_context"]
        if current != required:
            raise ValueError("RELEASE_SCHEMA_REJECTED")
        if for_publication and db.execute(
            "SELECT 1 FROM source_file WHERE parser_id GLOB 'odi-12c-*' LIMIT 1"
        ).fetchone():
            raise ValueError("ODI_VERSION_UNSUPPORTED")
        validate_content(db)
        if context:
            validate_context(db)
        _verify_vectors(db, manifest)
    if verify_index:
        with TemporaryDirectory(dir=candidate.parent, prefix=".check-") as temporary:
            path = Path(temporary) / "knowledge.sqlite"
            copyfile(files["knowledge.sqlite"], path)
            with closing(sqlite3.connect(path)) as staged:
                staged.execute("PRAGMA trusted_schema=OFF")
                staged.execute("INSERT INTO chunk_fts(chunk_fts,rank) VALUES('integrity-check',1)")
    return manifest


def approve(db_path, candidate_root, package, subject, project_scopes, permissions):
    if "package:approve" not in permissions:
        raise PermissionError("APPROVAL_SCOPE_REQUIRED")
    with transaction(db_path) as db:
        record = db.execute("SELECT a.*,j.status AS job_status FROM build_artifact a JOIN job j ON j.id=a.job_id "
                            "WHERE a.package_id=?", (package,)).fetchone()
        if record is None:
            raise PermissionError("PACKAGE_SCOPE_MISMATCH")
        project = verify_project(db, record["project_id"], project_scopes)["code"]
    if not IDENTIFIER.fullmatch(package) or record["status"] != "VALIDATED" or record["job_status"] != "SUCCEEDED":
        raise ValueError("PACKAGE_NOT_APPROVABLE")
    manifest = validate_candidate(candidate_root / package, project, record["manifest_sha256"], for_publication=True)
    require_publishable_coverage(manifest)
    timestamp = now()
    with transaction(db_path) as db:
        require_complete_sources(db, record)
        change = db.execute(
            "UPDATE build_artifact SET status='APPROVED',approved_by=?,approved_at=? "
            "WHERE id=? AND status='VALIDATED' AND manifest_sha256=? "
            "AND EXISTS(SELECT 1 FROM job WHERE id=build_artifact.job_id AND status='SUCCEEDED')",
            (subject, timestamp, record["id"], record["manifest_sha256"]),
        )
        if change.rowcount != 1:
            raise ValueError("PACKAGE_APPROVAL_CONFLICT")
        db.execute("INSERT INTO audit_event VALUES (?,?,'approve','build_artifact',?,'APPROVED','{}',?)",
                   (str(uuid4()), subject, record["id"], timestamp))


def _durable_write(destination, data):
    with NamedTemporaryFile(dir=destination.parent, delete=False) as file:
        source = Path(file.name)
        try:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
            file.close()
            os.replace(source, destination)
        finally:
            file.close()
            source.unlink(missing_ok=True)


def _sync_file(path):
    with path.open("r+b") as file:
        os.fsync(file.fileno())


def activate(root, candidate, *, project, environment, release_id, expected_previous, receipt_bytes,
             key, expected_hash):
    if not all(IDENTIFIER.fullmatch(value) for value in (candidate.name, release_id, environment)):
        raise ValueError("RELEASE_ID_INVALID")
    receipt = signed_json(receipt_bytes, key)
    manifest = validate_candidate(candidate, project, expected_hash, for_publication=True)
    require_publishable_coverage(manifest)
    if candidate.name != manifest["package_id"] or candidate_digest(manifest) != expected_hash:
        raise ValueError("RECEIPT_MANIFEST_MISMATCH")
    if receipt["candidate_sha256"] != expected_hash:
        raise ValueError("RECEIPT_MANIFEST_MISMATCH")
    if manifest["security"]["attestation"]["mode"] != "unsigned":
        raise ValueError("ATTESTATION_MODE_UNAVAILABLE")
    verify_receipt(manifest, receipt, release_id, environment)
    releases, receipts = root / "releases", root / "receipts"
    releases.mkdir(parents=True, exist_ok=True)
    receipts.mkdir(parents=True, exist_ok=True)
    if any(folder.is_symlink() or folder.is_junction() for folder in (root, releases, receipts)):
        raise ValueError("RELEASE_PATH_INVALID")
    lock = root / ".publish.lock"
    try:
        with lock.open("xb"):
            pass
    except FileExistsError:
        raise ValueError("PUBLICATION_BUSY") from None
    try:
        return _activate_locked(root, candidate, manifest, release_id, expected_previous, receipt_bytes, project)
    finally:
        lock.unlink(missing_ok=True)


def _activate_locked(root, candidate, manifest, release_id, expected_previous, receipt_bytes, project):
    current_file = root / "current.json"
    previous = read_pointer(root) if current_file.exists() else None
    if (previous and previous["package_id"]) != expected_previous:
        raise ValueError("PUBLICATION_CONFLICT")
    package = manifest["package_id"]
    release = root / "releases" / package
    receipt_path = root / "receipts" / f"{package}.json"
    manifest["source_snapshot"]["production_status"] = "current_deployment_verified"
    manifest["compatibility"].update(activation_allowed=True, application_release_id=release_id)
    if not manifest_validator().is_valid(manifest):
        raise ValueError("RELEASE_MANIFEST_INVALID")
    sealed = canonical(manifest).encode()
    if release.exists():
        if read_bounded(release / "manifest.json", 1024 * 1024) != sealed:
            raise ValueError("RELEASE_ALREADY_EXISTS")
        digest = file_digest(release / "manifest.json")
        validate_candidate(release, project, digest, verify_index=False)
    else:
        with TemporaryDirectory(dir=root / "releases", prefix=".publish-") as temporary:
            stage = Path(temporary) / package
            stage.mkdir()
            for artifact in manifest["artifacts"].values():
                if artifact is not None:
                    path = stage / artifact["path"]
                    copyfile(candidate / artifact["path"], path)
                    _sync_file(path)
            _durable_write(stage / "manifest.json", sealed)
            digest = file_digest(stage / "manifest.json")
            validate_candidate(stage, project, digest, verify_index=False)
            for file in stage.iterdir():
                file.chmod(stat.S_IREAD if os.name == "nt" else 0o444)
            os.rename(stage, release)
    if receipt_path.exists():
        if read_bounded(receipt_path, 1024 * 1024) != receipt_bytes:
            raise ValueError("RECEIPT_ALREADY_EXISTS")
    else:
        _durable_write(receipt_path, receipt_bytes)
    pointer = dict(package_id=package, application_release_id=release_id, manifest_sha256=digest,
                   activation_sequence=previous["activation_sequence"] + 1 if previous else 1)
    _durable_write(current_file, canonical(pointer).encode())
    return pointer
