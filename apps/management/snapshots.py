import json
from uuid import uuid4

from apps.management.registry import now, verify_project
from packages.compiler.ingest import digest, inventory_hash


def freeze(database, project, actor, project_codes, acquisitions, config_hash):
    verify_project(database, project, project_codes)
    if not acquisitions:
        raise ValueError("SOURCE_SNAPSHOT_EMPTY")
    items = []
    for source_id, (revision, files) in sorted(acquisitions.items()):
        source = database.execute(
            "SELECT component_id,source_key FROM source_config WHERE project_id=? AND id=?",
            (project, source_id),
        ).fetchone()
        if source is None:
            raise PermissionError("SOURCE_PROJECT_MISMATCH")
        items.append((source_id, source["source_key"], revision, inventory_hash(files), source["component_id"]))
    snapshot = str(uuid4())
    manifest_hash = digest(json.dumps(items, separators=(",", ":"), ensure_ascii=False).encode())
    database.execute(
        "INSERT INTO source_snapshot VALUES (?,?,?,?,'unverified',NULL,?,?)",
        (snapshot, project, manifest_hash, config_hash, actor, now()),
    )
    database.executemany(
        "INSERT INTO source_snapshot_item VALUES (?,?,?,?,?,?,NULL)",
        [(str(uuid4()), snapshot, source_id, revision, checksum, component)
         for source_id, _key, revision, checksum, component in items],
    )
    return snapshot
