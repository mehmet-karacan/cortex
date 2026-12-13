"""Sürümlü uzman seçicileri ve dondurulmuş iş atamaları."""

import re
from uuid import uuid4

from apps.management.registry import now, transaction
from packages.compiler.ingest import SIGNATURE
from packages.compiler.model import canonical
from packages.contracts import parse_json

TECHNOLOGIES = {
    "oracle": "Oracle", "application": "Uygulama Kodu", "odi": "ODI", "document": "Belge",
}
SOURCE_KINDS = {
    "git": "Git Kaynağı",
    "ddl_export": "DDL Export", "odi_export": "ODI Export", "document": "Belge",
}
OBJECT_KINDS = {
    "oracle": {"table", "view", "routine", "package", "trigger", "sequence", "synonym", "column", "schema"},
    "application": {"backend_class", "backend_method", "frontend_component", "frontend_route",
                    "endpoint", "api_client_call", "service"},
    "odi": {"odi_mapping", "odi_interface", "odi_package", "odi_procedure", "odi_datastore", "odi_step"},
    "document": {"document", "document_section", "report", "jrxml_report"},
}
MAX_PROFILES = 64


def migrate(path):
    with transaction(path) as db:
        if db.execute("SELECT 1 FROM management_migration WHERE version=4").fetchone():
            return
        db.execute("""CREATE TABLE specialist_profile_revision (
            profile_key TEXT NOT NULL, revision INTEGER NOT NULL, definition TEXT NOT NULL,
            created_by TEXT NOT NULL, created_at TEXT NOT NULL,
            PRIMARY KEY(profile_key, revision)
        ) STRICT""")
        previous = {row["role"]: (row["alias"], row["effort"]) for row in db.execute("SELECT * FROM managed_model_role")}
        for technology, name in TECHNOLOGIES.items():
            alias, effort = previous.get("specialist:" + technology, (None, None))
            _insert(db, technology, 1, dict(name=name + " Uzmanı", description="", technology=technology,
                    source_kind=None, object_kind=None, enabled=True, alias=alias, effort=effort,
                    instruction_role=technology), "migration")
        db.execute("INSERT INTO management_migration VALUES (4)")


def _insert(db, key, revision, definition, actor):
    db.execute("INSERT INTO specialist_profile_revision VALUES(?,?,?,?,?)",
               (key, revision, canonical(definition), actor, now()))


def profiles(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='specialist_profile_revision'").fetchone():
        return []
    return [parse_json(row["definition"]) | {"key": row["profile_key"], "revision": row["revision"]}
            for row in db.execute("""SELECT p.* FROM specialist_profile_revision p
                WHERE p.revision=(SELECT max(v.revision) FROM specialist_profile_revision v
                                  WHERE v.profile_key=p.profile_key) ORDER BY p.created_at,p.profile_key""")]


def options():
    return {"technologies": TECHNOLOGIES, "source_kinds": SOURCE_KINDS,
            "object_kinds": {key: sorted(values) for key, values in OBJECT_KINDS.items()}}


def _specificity(profile):
    return int(profile["source_kind"] is not None) + int(profile["object_kind"] is not None)


def _overlap(left, right):
    return (left["technology"] == right["technology"] and _specificity(left) == _specificity(right)
            and all(left[field] == right[field] or None in (left[field], right[field])
                    for field in ("source_kind", "object_kind")))


def save(db, key, body, actor, verify_model):
    previous = profiles(db)
    existing = next((item for item in previous if item["key"] == key), None)
    if key is not None and existing is None:
        raise ValueError("SPECIALIST_PROFILE_INVALID")
    if key is None and len(previous) >= MAX_PROFILES:
        raise ValueError("SPECIALIST_PROFILE_LIMIT")
    if body["expected_revision"] != (existing["revision"] if existing else 0):
        raise ValueError("SPECIALIST_PROFILE_CONFLICT")
    key = key or "profile-" + uuid4().hex
    technology = body["technology"]
    source, obj = body.get("source_kind"), body.get("object_kind")
    name, description = body["name"].strip(), body.get("description", "").strip()
    instruction_role = body.get("instruction_role") or key
    if (technology not in TECHNOLOGIES or source is not None and source not in SOURCE_KINDS
        or obj is not None and obj not in OBJECT_KINDS.get(technology, ())
        or instruction_role not in {*TECHNOLOGIES, key} or not name
        or re.search(r"[\x00-\x1f\x7f]|https?://", name + description, re.I)
        or SIGNATURE.search(name + description)):
        raise ValueError("SPECIALIST_PROFILE_INVALID")
    alias, effort = body.get("alias"), body.get("effort")
    if alias is None and effort is not None:
        raise ValueError("MODEL_EFFORT_UNSUPPORTED")
    if body["enabled"] and alias is not None:
        verify_model(alias, effort)
    definition = dict(name=name, description=description, technology=technology, source_kind=source, object_kind=obj,
                      enabled=body["enabled"], alias=alias, effort=effort, instruction_role=instruction_role)
    if definition["enabled"] and any(p["enabled"] and p["key"] != key and _overlap(p, definition) for p in previous):
        raise ValueError("SPECIALIST_SELECTOR_CONFLICT")
    revision = body["expected_revision"] + 1
    _insert(db, key, revision, definition, actor)
    db.execute("INSERT INTO audit_event VALUES (?,?,'specialist_save','specialist',?,'SUCCEEDED',?,?)",
               (str(uuid4()), actor, key, canonical({"revision": revision, "enabled": definition["enabled"]}), now()))
    return key


def match(profiles, technology, source_kind, object_kinds):
    matching = [p for p in profiles if p["technology"] == technology
                and p["source_kind"] in (None, source_kind)
                and (p["object_kind"] is None or object_kinds == {p["object_kind"]})]
    return max(matching, key=_specificity, default=None)
