"""Yetkili kaynakların revizyon gözlemleri ve kontrol lease'i."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from apps.management.registry import ACTIVE_SOURCE, transaction, verify_project


INTERVAL = "CASE WHEN json_type(s.config_json,'$.check_minutes') IS NULL THEN CASE WHEN s.auto_build=1 THEN 30 END " \
           "ELSE json_extract(s.config_json,'$.check_minutes') END"
SOURCE_SELECT = (
    "SELECT s.*,r.content_sha256 AS upload_checksum FROM source_config s "
    "LEFT JOIN import_receipt r ON r.id=s.input_handle AND r.project_id=s.project_id AND r.status='VALIDATED'"
)
OBSERVATION = (
    f"({INTERVAL}) AS check_minutes,"
    "(SELECT json_object('status',CASE WHEN o.status IN ('CHANGED','NOT_BUILT','POSSIBLY_CHANGED') AND o.revision=("
    "SELECT i.revision FROM source_snapshot_item i JOIN job j ON j.source_snapshot_id=i.source_snapshot_id "
    "WHERE i.source_config_id=s.id AND j.project_id=s.project_id AND j.status='SUCCEEDED' "
    "ORDER BY j.created_at DESC,j.id DESC LIMIT 1) THEN "
    "CASE WHEN json_extract(s.config_json,'$.acquisition')='oracle_metadata' THEN 'UNKNOWN' ELSE 'UNCHANGED' END "
    "ELSE o.status END,"
    "'checked_at',o.checked_at,'next_check_at',o.next_check_at) "
    "FROM source_observation o WHERE o.source_id=s.id AND o.source_version=s.resource_version) AS source_observation"
)


def migrate_source_checks(path):
    with transaction(path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS management_migration (version INTEGER PRIMARY KEY) STRICT")
        if db.execute("SELECT 1 FROM management_migration WHERE version=1").fetchone():
            return
        db.execute(
            "CREATE TABLE source_observation (source_id TEXT PRIMARY KEY REFERENCES source_config(id),"
            "source_version INTEGER NOT NULL,revision TEXT,status TEXT,checked_at TEXT,"
            "next_check_at TEXT,lease TEXT,lease_until TEXT) STRICT"
        )
        db.execute("INSERT INTO management_migration VALUES (1)")


def _stamp(value):
    return value.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _source(db, project, source_id):
    row = db.execute(SOURCE_SELECT + f" WHERE s.id=? AND s.project_id=? AND {ACTIVE_SOURCE}",
                     (source_id, project)).fetchone()
    if row is None:
        raise PermissionError("SOURCE_PROJECT_MISMATCH")
    return row


def _baseline(db, project, source_id):
    return db.execute(
        "SELECT i.revision FROM source_snapshot_item i JOIN job j ON j.source_snapshot_id=i.source_snapshot_id "
        "WHERE i.source_config_id=? AND j.project_id=? AND j.status='SUCCEEDED' "
        "ORDER BY j.created_at DESC,j.id DESC LIMIT 1", (source_id, project)
    ).fetchone()


def check_source(path, workspace, project, source_id, project_codes, *, due_only=False, clock=None):
    # Ağ işlemi boyunca DB yazma kilidi tutulmaz. Eski lease sonucu yeni kayıtla birleşmez.
    from apps.management.pipeline import source_revision, revision_status
    from apps.management import oracle_sources

    clock = clock or (lambda: datetime.now(UTC))
    checked = clock()
    stamp, lease = _stamp(checked), str(uuid4())
    with transaction(path) as db:
        code = verify_project(db, project, project_codes)["code"]
        row = _source(db, project, source_id)
        saved = db.execute(
            "SELECT * FROM source_observation WHERE source_id=? AND source_version=?",
            (source_id, row["resource_version"]),
        ).fetchone()
        if saved and saved["lease_until"] and saved["lease_until"] > stamp:
            return {"status": "CHECKING"}
        config = db.execute(f"SELECT {INTERVAL} FROM source_config s WHERE id=?", (source_id,)).fetchone()
        interval = config[0]
        if due_only and (interval is None or (saved and saved["next_check_at"] and saved["next_check_at"] > stamp)):
            return None
        profile = db.execute(
            "SELECT * FROM connection_profile WHERE id=? AND project_id=?",
            (row["connection_profile_id"], project),
        ).fetchone() if row["kind"] == "git" else oracle_sources.profile_for_source(db, row)
        db.execute(
            "INSERT INTO source_observation(source_id,source_version,lease,lease_until) VALUES (?,?,?,?) "
            "ON CONFLICT(source_id) DO UPDATE SET source_version=excluded.source_version,"
            "revision=CASE WHEN source_version=excluded.source_version THEN revision END,"
            "status=CASE WHEN source_version=excluded.source_version THEN status END,"
            "checked_at=CASE WHEN source_version=excluded.source_version THEN checked_at END,"
            "next_check_at=CASE WHEN source_version=excluded.source_version THEN next_check_at END,"
            "lease=excluded.lease,lease_until=excluded.lease_until",
            (source_id, row["resource_version"], lease, _stamp(checked + timedelta(minutes=5))),
        )
    try:
        revision = source_revision(row, profile, workspace, code)
    except (ValueError, PermissionError, OSError) as exc:
        code = str(exc)
        revision = None
        failure = code if code in oracle_sources.ERRORS and profile and row["kind"] != "git" else "UNAVAILABLE"
    else:
        failure = None
    finished = clock()
    with transaction(path) as db:
        current = _source(db, project, source_id)
        current_profile = oracle_sources.profile_for_source(db, current)
        if (current["resource_version"] != row["resource_version"] or current_profile is not None
            and current_profile["resource_version"] != profile["resource_version"]):
            return {"status": "CHECK_STALE"}
        baseline = _baseline(db, project, source_id)
        status = failure or revision_status(row, revision, baseline)
        next_check = _stamp(finished + timedelta(minutes=interval)) if interval else None
        updated = db.execute(
            "UPDATE source_observation SET revision=COALESCE(?,revision),status=?,checked_at=?,next_check_at=?,"
            "lease=NULL,lease_until=NULL WHERE source_id=? AND source_version=? AND lease=? AND lease_until>?",
            (revision, status, _stamp(finished), next_check, source_id, row["resource_version"], lease, _stamp(finished)),
        )
        if not updated.rowcount:
            return {"status": "CHECK_STALE"}
    return {"status": status, "checked_at": _stamp(finished), "next_check_at": next_check}


def poll_sources(queue, workspace, *, clock=None):
    clock = clock or (lambda: datetime.now(UTC))
    stamp = _stamp(clock())
    with transaction(queue.path) as db:
        due = db.execute(
            f"SELECT s.id,s.project_id,p.code FROM source_config s JOIN project p ON p.id=s.project_id "
            "LEFT JOIN source_observation o ON o.source_id=s.id AND o.source_version=s.resource_version "
            f"WHERE {ACTIVE_SOURCE} AND ({INTERVAL}) IS NOT NULL AND (o.lease_until IS NULL OR o.lease_until<=?) "
            "AND (o.next_check_at IS NULL OR o.next_check_at<=?) "
            "ORDER BY o.next_check_at,s.id LIMIT 32", (stamp, stamp)
        ).fetchall()
    for row in due:
        try:
            check_source(queue.path, workspace, row["project_id"], row["id"], {row["code"]}, due_only=True, clock=clock)
        except PermissionError:
            # Kaynak bu sırada kaldırılmış olabilir.
            continue
