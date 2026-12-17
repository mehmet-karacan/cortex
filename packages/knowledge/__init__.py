"""Doğrulanmış pakete salt okunur erişim."""
import hashlib
import json
import sqlite3

from packages.contracts import SCHEMA_VERSION, read_manifest


def file_digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _verify_artifact(directory, artifact):
    path = directory / artifact["path"]
    if path.is_symlink() or not path.is_file() or path.stat().st_size != artifact["bytes"]:
        raise ValueError("ARTIFACT_FILE_MISMATCH")
    if file_digest(path) != artifact["sha256"]:
        raise ValueError("ARTIFACT_HASH_MISMATCH")
    return path


def _readonly_authorizer(action, first, second, _db, _trigger):
    if action in {sqlite3.SQLITE_ATTACH, sqlite3.SQLITE_DETACH}:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_PRAGMA and second is not None:
        return sqlite3.SQLITE_DENY
    if action == sqlite3.SQLITE_FUNCTION and second == "load_extension":
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK


def open_package(directory, project):
    manifest_path = directory / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError("PACKAGE_MISSING")
    manifest = read_manifest(manifest_path)
    if manifest["project_id"] != project:
        raise ValueError("PACKAGE_PROJECT_MISMATCH")
    artifacts = manifest["artifacts"]
    path = _verify_artifact(directory, artifacts["knowledge"])
    if artifacts["sbom"] is not None:
        _verify_artifact(directory, artifacts["sbom"])
    return manifest, connect_readonly(path, manifest, project)


def connect_readonly(path, manifest, project):
    database = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        database.execute("PRAGMA query_only=ON")
        database.execute("PRAGMA trusted_schema=OFF")
        database.execute("PRAGMA cache_size=-32768")
        database.execute("PRAGMA mmap_size=268435456")
        database.execute("PRAGMA temp_store=MEMORY")
        if database.execute("PRAGMA user_version").fetchone() != (SCHEMA_VERSION,):
            raise ValueError("PACKAGE_SCHEMA_MISMATCH")
        metadata = database.execute(
            "SELECT package_id, project_id, snapshot_id, schema_version, built_at, "
            "compiler_version, policy_version, source_manifest_sha256 "
            "FROM package_metadata WHERE singleton=1"
        ).fetchone()
        expected = (
            manifest["package_id"], project, manifest["source_snapshot"]["snapshot_id"],
            SCHEMA_VERSION, manifest["built_at"], manifest["provenance"]["compiler_version"],
            manifest["security"]["policy_version"], manifest["provenance"]["source_manifest_sha256"],
        )
        if metadata != expected:
            raise ValueError("PACKAGE_METADATA_MISMATCH")
        items = manifest["source_snapshot"]["items"]
        manifest_sources = {
            (item["source_key"], item["kind"], item["revision"], item["content_sha256"],
             item["component_id"], item["deployment_marker"])
            for item in items
        }
        recorded_sources = set(database.execute(
            "SELECT source_key,kind,revision,content_sha256,component_id,deployment_marker FROM source_snapshot_item"
        ))
        if len({item["source_key"] for item in items}) != len(items) or manifest_sources != recorded_sources:
            raise ValueError("PACKAGE_SOURCE_MISMATCH")
        policies = manifest["security"]["visibility_policies"]
        manifest_policies = {policy["id"]: sorted(policy["requires_all"]) for policy in policies}
        recorded_policies = {
            scope: sorted(json.loads(requirements)) for scope, requirements in database.execute(
                "SELECT id,required_scopes_json FROM visibility_policy"
            )
        }
        if len(policies) != len(manifest_policies) or manifest_policies != recorded_policies:
            raise ValueError("PACKAGE_SCOPE_MISMATCH")
        database.set_authorizer(_readonly_authorizer)
        return database
    except BaseException:
        database.close()
        raise
