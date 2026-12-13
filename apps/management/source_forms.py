"""Kaydedilmemiş kaynakları güvenli çalışma kökü veya bağlantı üzerinden kontrol eder."""

import re
from urllib.parse import urlsplit

from apps.management.bitbucket import branch_ref, https_origin
from apps.management.bitbucket_profiles import PRIVATE_PROFILE, profile_base
from apps.management.local_sources import check_folder
from apps.management.pipeline import load_bitbucket
from apps.management.registry import CREDENTIAL, REPO, new_connection
from apps.management.settings import resolve
from packages.compiler.ingest import relative_path


LOCAL_ERRORS = {
    "FOLDER_ROOTS_REQUIRED": "ROOTS_REQUIRED",
    "FOLDER_OUTSIDE_ROOTS": "OUTSIDE_ROOTS",
    "FOLDER_PATH_INVALID": "INVALID_PATH",
    "FOLDER_UNREADABLE": "UNREADABLE",
    "FOLDER_ENTRY_REJECTED": "ENTRY_REJECTED",
}
REMOTE_ERRORS = {
    "SECRET_UNAVAILABLE": "MISSING_CREDENTIAL",
    "MISSING_CREDENTIAL": "MISSING_CREDENTIAL",
    "BITBUCKET_CREDENTIAL_MISSING": "MISSING_CREDENTIAL",
    "AUTH_PROFILE_INVALID": "MISSING_CREDENTIAL",
    "AUTH_METHOD_INVALID": "MISSING_CREDENTIAL",
    "ORIGIN_REQUIRED": "ORIGIN_REQUIRED",
    "ORIGIN_REJECTED": "ORIGIN_REJECTED",
    "BITBUCKET_AUTH_FAILED": "AUTH_REJECTED",
    "BITBUCKET_TLS_FAILED": "TLS_FAILED",
    "BITBUCKET_TRANSPORT_FAILED": "NETWORK_FAILED",
    "BITBUCKET_NOT_FOUND": "NOT_FOUND",
    "BITBUCKET_REF_UNRESOLVED": "NOT_FOUND",
    "BITBUCKET_BRANCH_NOT_FOUND": "NOT_FOUND",
    "BITBUCKET_PATH_NOT_FOUND": "PATH_NOT_FOUND",
    "BITBUCKET_RATE_LIMIT": "RATE_LIMITED",
    "REF_CURSOR_INVALID": "INVALID_CURSOR",
    "SOURCE_CONFIG_INVALID": "INVALID_REPOSITORY",
    "REF_INVALID": "INVALID_BRANCH",
    "SOURCE_PATH_REJECTED": "INVALID_PATH",
}


def repository_reference(value, profile=None):
    if "://" in value:
        base = profile_base(profile) if profile and profile["server_profile"] == PRIVATE_PROFILE else resolve("env:BITBUCKET_BASE_URL")
        origin = resolve("env:PI_GIT_ALLOWED_ORIGIN")
        parsed = urlsplit(value)
        path = parsed.path.rstrip("/")
        if (parsed.scheme != "https" or parsed.username is not None or parsed.password is not None
                or parsed.query or parsed.fragment or re.search(r"[\x00-\x20\x7f\\%?#]", value)
                or https_origin(f"{parsed.scheme}://{parsed.netloc}") != https_origin(origin)
                or https_origin(base, allow_context=True) != https_origin(origin)):
            raise ValueError("ORIGIN_REJECTED")
        context = urlsplit(base).path.rstrip("/")
        match = re.fullmatch(r"/scm/([^/]+)/([^/]+)|/projects/([^/]+)/repos/([^/]+)(?:/browse)?",
                             path[len(context):] if path.startswith(context + "/") else "")
        if not match:
            raise ValueError("SOURCE_CONFIG_INVALID")
        project, slug = (match[1], match[2].removesuffix(".git")) if match[1] else (match[3], match[4])
        value = f"{project}/{slug}"
    if not REPO.fullmatch(value) or value.split("/")[1] in {".", ".."}:
        raise ValueError("SOURCE_CONFIG_INVALID")
    return value


def branch_name(value):
    if value is None:
        return None
    branch = value.removeprefix("refs/heads/")
    if (not 1 <= len(branch) <= 245 or branch == "@" or branch.startswith(("-", "/"))
            or branch.endswith(".") or ".." in branch or "@{" in branch
            or any(not part or part.startswith(".") or part.endswith(".lock") for part in branch.split("/"))
            or re.search(r"[\x00-\x20\x7f~^:?*\[\\]", branch)):
        raise ValueError("REF_INVALID")
    return branch


def global_connection(db, project, user):
    row = db.execute("SELECT id FROM connection_profile WHERE project_id=? AND server_profile='bitbucket-yerel' "
                     "ORDER BY id LIMIT 1", (project,)).fetchone()
    if row:
        return row[0]
    # Existing profiles keep their own method. This profile resolves the current trusted global method at use time.
    from apps.management.connection_settings import bitbucket_configuration
    method = bitbucket_configuration().get("authentication") or "user_token"
    return new_connection(db, project, user.subject, user.projects, label="Bitbucket",
                          server_profile="bitbucket-yerel", auth=method, reference="env:" + CREDENTIAL[method])


def preview(body, workspace, profile, project_code):
    if body["kind"] == "local_folder":
        try:
            folder = check_folder(body["folder_path"], workspace, project_code)
        except ValueError as error:
            return {"status": LOCAL_ERRORS.get(str(error), "INVALID_PATH")}
        return {"status": "PASS", "folder_path": str(folder), "display_name": folder.name}

    try:
        repository = repository_reference(body["repository_ref"], profile)
        subpath = body.get("subpath", ".")
        subpath = relative_path(subpath) if subpath != "." else subpath
        branch = branch_name(body.get("default_branch"))
    except ValueError as error:
        return {"status": REMOTE_ERRORS.get(str(error), "INVALID_REPOSITORY")}
    result = {"repository_ref": repository, "subpath": subpath, "default_branch": branch,
              "items": [], "next_cursor": None}
    try:
        with load_bitbucket(profile) as remote:
            branches = remote.branches(repository, int(body.get("cursor", 0)))
            default_branch = branch_name(remote.default_branch(repository))
            result.update(items=branches["items"], next_cursor=branches["next_cursor"], default_branch=default_branch)
            selected = branch or default_branch
            revision = remote.pin(repository, branch_ref(selected))
            if subpath != ".":
                remote.check_directory(repository, revision, subpath)
            return result | {"status": "PASS"}
    except (ValueError, OSError) as error:
        return result | {"status": REMOTE_ERRORS.get(str(error), "UNAVAILABLE")}
