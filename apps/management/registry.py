import re
import sqlite3
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import uuid4

from apps.management.settings import secret_name


REPO = re.compile(r"[A-Za-z0-9_-]{1,128}/[A-Za-z0-9_.-]{1,128}")
KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}")
PROJECT_CODE = re.compile(r"[a-z][a-z0-9_-]{0,63}")
ACTIVE_SOURCE = "COALESCE(json_extract(s.config_json,'$.removed'),0)=0"
SOURCE_KIND = ("CASE WHEN json_extract(s.config_json,'$.acquisition')='oracle_metadata' THEN 'oracle_metadata' "
               "WHEN json_type(s.config_json,'$.folder_path')='text' THEN 'local_folder' ELSE s.kind END")
SOURCE_NAME = ("COALESCE(json_extract(s.config_json,'$.display_name'),s.repository_ref,"
               "json_extract(s.config_json,'$.filename'),s.source_key)")
CREDENTIAL = {
    "user_password": "BITBUCKET_PASSWORD", "user_token": "BITBUCKET_TOKEN",
    "repository_token": "BITBUCKET_TOKEN", "project_token": "BITBUCKET_TOKEN",
}


def now():
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


@contextmanager
def transaction(path):
    connection = sqlite3.connect(path, isolation_level=None)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=5000")
        connection.execute("BEGIN IMMEDIATE")
        with connection:
            yield connection
    finally:
        connection.close()


def verify_project(database, project_id, project_codes):
    project = database.execute("SELECT * FROM project WHERE id=?", (project_id,)).fetchone()
    if project is None or project["code"] not in project_codes:
        raise PermissionError("PROJECT_SCOPE_MISMATCH")
    return project


def source_scope(job):
    """Yeni işler için kayıtlı kapsamı, eski işler için alım anındaki envanteri kullanır."""
    return (
        f"COALESCE((SELECT json_extract(t.checkpoint_json,'$.source_scope') FROM task t "
        f"WHERE t.job_id={job}.id AND t.task_key='acquire'),"
        f"CASE WHEN {job}.source_snapshot_id IS NOT NULL THEN CASE WHEN EXISTS("
        f"SELECT 1 FROM source_config sc WHERE sc.project_id={job}.project_id AND sc.created_at<={job}.created_at "
        f"AND (({ACTIVE_SOURCE.replace('s.', 'sc.')}) OR sc.updated_at>{job}.created_at) AND NOT EXISTS("
        f"SELECT 1 FROM source_snapshot_item i WHERE i.source_snapshot_id={job}.source_snapshot_id "
        f"AND i.source_config_id=sc.id)) THEN 'partial' ELSE 'full' END END)"
    )


def require_complete_sources(db, record):
    if db.execute(f"SELECT {source_scope('j')} FROM job j WHERE j.id=?", (record["job_id"],)).fetchone()[0] != "full":
        raise ValueError("PACKAGE_SCOPE_INCOMPLETE")
    # Coverage of a prior build cannot authorize publishing it after sources are added, removed or changed.
    if db.execute(
        f"SELECT 1 FROM source_config s JOIN source_snapshot ss ON ss.id=? "
        f"LEFT JOIN source_snapshot_item i ON i.source_snapshot_id=ss.id AND i.source_config_id=s.id "
        f"WHERE s.project_id=? AND ((({ACTIVE_SOURCE}) AND (i.id IS NULL OR s.updated_at>ss.created_at)) "
        f"OR (NOT ({ACTIVE_SOURCE}) AND i.id IS NOT NULL)) LIMIT 1",
        (record["source_snapshot_id"], record["project_id"]),
    ).fetchone():
        raise ValueError("PACKAGE_SCOPE_INCOMPLETE")


def new_project(database, code, label, actor, project_codes):
    if not PROJECT_CODE.fullmatch(code) or code not in project_codes:
        raise PermissionError("PROJECT_SCOPE_MISMATCH")
    project_id, timestamp = str(uuid4()), now()
    database.execute(
        "INSERT INTO project VALUES (?,?,?,1,?,?,?,?)",
        (project_id, code, label, actor, timestamp, actor, timestamp),
    )
    return project_id


def new_connection(database, project, actor, project_codes, *, label, server_profile, auth, reference):
    verify_project(database, project, project_codes)
    if auth not in CREDENTIAL or secret_name(reference) != CREDENTIAL[auth] or not KEY.fullmatch(server_profile):
        raise ValueError("CONNECTION_PROFILE_INVALID")
    profile_id, timestamp = str(uuid4()), now()
    database.execute(
        "INSERT INTO connection_profile "
        "(id,project_id,label,server_profile,authentication,secret_ref,created_by,created_at,updated_by,updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (profile_id, project, label, server_profile, auth, reference, actor, timestamp, actor, timestamp),
    )
    return profile_id


def new_git_source(database, project, actor, project_codes, *, profile, key, component, repository):
    record = verify_project(database, project, project_codes)
    if component == "partner" and record["code"] != "gpu":
        raise ValueError("COMPONENT_PROJECT_MISMATCH")
    if not KEY.fullmatch(key) or not KEY.fullmatch(component) or not REPO.fullmatch(repository):
        raise ValueError("SOURCE_CONFIG_INVALID")
    if repository.split("/")[1] in {".", ".."}:
        raise ValueError("SOURCE_CONFIG_INVALID")
    connection = database.execute("SELECT project_id FROM connection_profile WHERE id=?", (profile,)).fetchone()
    if not connection or connection[0] != project:
        raise PermissionError("CONNECTION_PROJECT_MISMATCH")
    source_id, timestamp = str(uuid4()), now()
    database.execute(
        "INSERT INTO source_config (id,project_id,source_key,kind,component_id,connection_profile_id,"
        "repository_ref,created_by,created_at,updated_by,updated_at) VALUES (?,?,?,'git',?,?,?,?,?,?,?)",
        (source_id, project, key, component, profile, repository, actor, timestamp, actor, timestamp),
    )
    return source_id


def default_source_component(kind, repository, subpath):
    if kind != "git":
        return {"ddl_export": "db", "odi_export": "odi", "document": "document", "local_folder": "local"}[kind]
    slug = (repository or "").split("/")[-1].casefold().removesuffix(".git")
    folder = subpath.split("/", 1)[0].casefold()
    if slug == "gpu-fusion" and folder in {"gpu-backend", "gpu-ui", "partner-backend", "partner-ui"}:
        return folder
    return {"sky-microservis": "backend", "sky-spring-ui": "frontend"}.get(slug, slug if KEY.fullmatch(slug) else "git")
