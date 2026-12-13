"""Proje kapsamlı, yazmaya özel Bitbucket bağlantıları."""

import re
from uuid import UUID, uuid4

from apps.management.bitbucket import Bitbucket, https_origin
from apps.management.registry import CREDENTIAL, now, transaction, verify_project
from apps.management.settings import resolve, settings_values, update_local_settings


PRIVATE_PROFILE = "bitbucket-proje"


def _names(profile_id):
    return {field: f"CORTEX_BB_{UUID(profile_id).hex.upper()}_{field}" for field in ("URL", "SECRET", "USERNAME")}


def _base(base):
    if not isinstance(base, str) or len(base) > 512:
        raise ValueError("CONNECTION_PROFILE_INVALID")
    origin = resolve("env:PI_GIT_ALLOWED_ORIGIN")
    if https_origin(base, allow_context=True) != https_origin(origin):
        raise ValueError("ORIGIN_REJECTED")
    return base.rstrip("/"), origin


def create_profile(path, project, actor, project_codes, body):
    profile_id = str(uuid4())
    names = _names(profile_id)
    base, _ = _base(body["base_url"])
    label, auth, secret = body["label"].strip(), body["authentication"], body["secret"]
    username = body.get("username", "").strip()
    if (not label or not secret or auth not in CREDENTIAL or re.search(r"[\x00-\x1f\x7f]", label)
        or (auth == "user_password" and (not username or ":" in username))
        or (auth != "user_password" and (not secret.isascii() or re.search(r"\s", secret)))):
        raise ValueError("CONNECTION_PROFILE_INVALID")
    fields = {names["URL"]: base, names["SECRET"]: secret}
    if auth == "user_password":
        fields[names["USERNAME"]] = username
    timestamp = now()
    with transaction(path) as db:
        verify_project(db, project, project_codes)
        db.execute(
            "INSERT INTO connection_profile(id,project_id,label,server_profile,authentication,secret_ref,"
            "created_by,created_at,updated_by,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (profile_id, project, label, PRIVATE_PROFILE, auth, f"env:{names['SECRET']}", actor, timestamp, actor, timestamp),
        )
        update_local_settings(fields)
    return profile_id


def profile_base(profile):
    return _base(resolve("env:" + _names(profile["id"])["URL"]))[0]


def client_for_profile(profile, *, transport=None):
    names = _names(profile["id"])
    secret_reference = f"env:{names['SECRET']}"
    if profile["secret_ref"] != secret_reference:
        raise ValueError("CONNECTION_PROFILE_INVALID")
    base, origin = _base(resolve("env:" + names["URL"]))
    ca_file = settings_values(["PI_CA_BUNDLE"])["PI_CA_BUNDLE"]
    auth = profile["authentication"]
    username = resolve("env:" + names["USERNAME"]) if auth == "user_password" else None
    return Bitbucket(base_url=base, origin=origin, authentication=auth, credential=resolve(secret_reference),
                     username=username, ca_file=ca_file or None, transport=transport)
