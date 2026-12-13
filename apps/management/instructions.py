"""Yerel, sürümlü ajan talimatları. İşler metnin sürümüne sabitlenir."""

import re
from uuid import uuid4

from apps.management.specialist_profiles import profiles
from apps.management.models import ModelFault, completion_content, from_environment, usage_metrics
from apps.management.registry import now, transaction, verify_project
from packages.contracts import parse_json
from packages.compiler.ingest import SIGNATURE
from packages.compiler.model import canonical, identity


DEFAULTS = {
    "common": "Açıklamayı Türkçe, kısa ve doğrudan kanıtın gösterdiği davranışla sınırlı yaz.",
    "discovery": "Kaynak rolünü isimden tahmin etmek yerine sağlanan envanterle eşleştir.",
    "specialist": "Koşul ve sonucu, hesap ve girdiyi, bağlantı ve hedefi kendi kanıtıyla açıkla.",
    "oracle": "SQL koşulunu, nesne başvurusunu ve bağlanamayan hedefi ayrı değerlendir.",
    "application": "Davranışı ilgili kod penceresi ve açık çağrıyla ilişkilendir.",
    "odi": "Eşleme, dönüşüm ve yükleme yönünü sağlanan metadata üzerinden açıkla.",
    "document": "Belgede açıkça yazılan kuralı ilgili başlık veya konumla ilişkilendir.",
    "synthesis": "Ayrı kaynak bulgularını yalnız aralarındaki bağ kanıtlandığında birleştir.",
    "verification": "Her iddiayı kaynak konumuyla bağımsız değerlendir; eksik kanıtta olumlu karar verme.",
    "project": "",
}


def migrate_instructions(path):
    with transaction(path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS management_migration (version INTEGER PRIMARY KEY) STRICT")
        if db.execute("SELECT 1 FROM management_migration WHERE version=3").fetchone():
            return
        db.execute(
            "CREATE TABLE instruction_revision (id TEXT PRIMARY KEY, project_id TEXT REFERENCES project(id),"
            "role TEXT NOT NULL, revision INTEGER NOT NULL, body TEXT NOT NULL, digest TEXT NOT NULL,"
            "created_by TEXT NOT NULL, created_at TEXT NOT NULL) STRICT"
        )
        db.execute("CREATE UNIQUE INDEX instruction_by_scope ON instruction_revision "
                   "(coalesce(project_id,''),role,revision)")
        db.execute("INSERT INTO management_migration VALUES (3)")


def migrate_defaults(path):
    with transaction(path) as db:
        if db.execute("SELECT 1 FROM management_migration WHERE version=5").fetchone():
            return
        for role, body in DEFAULTS.items():
            if role != "project":
                db.execute("INSERT INTO instruction_revision VALUES(?,NULL,?,0,?,?,?,?)",
                           (str(uuid4()), role, body, identity(role, None, 0, body), "migration", now()))
        db.execute("INSERT INTO management_migration VALUES (5)")


def _scope(db, role, project, project_codes):
    if (role not in DEFAULTS and role not in {p["key"] for p in profiles(db)}) or (role == "project" and not project):
        raise ValueError("INSTRUCTION_ROLE_INVALID")
    if project:
        verify_project(db, project, project_codes)
    return project if role == "project" else None


def _revision(db, role, scope, revision=None):
    return db.execute(
        "SELECT * FROM instruction_revision WHERE project_id IS ? AND role=? AND (? IS NULL OR revision=?) "
        "ORDER BY revision DESC LIMIT 1", (scope, role, revision, revision),
    ).fetchone()


def _safe_meta(row):
    return {key: row[key] for key in ("revision", "created_by", "created_at")}


def inspect(db, role, project, project_codes, revision=None):
    scope = _scope(db, role, project, project_codes)
    row = _revision(db, role, scope, revision)
    if revision not in (None, 0) and row is None:
        raise ValueError("INSTRUCTION_REVISION_UNAVAILABLE")
    default = _revision(db, role, scope, 0)
    history = db.execute(
        "SELECT revision,created_by,created_at FROM instruction_revision WHERE project_id IS ? AND role=? AND revision>0 "
        "ORDER BY revision DESC LIMIT 50", (scope, role),
    ).fetchall()
    initial = default["body"] if default else DEFAULTS.get(role, "")
    return {"role": role, "revision": row["revision"] if row else 0, "text": row["body"] if row else initial,
            "history": [_safe_meta(item) for item in history]}


def _validate(body):
    if (len(body.encode()) > 2048 or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]|https?://", body, re.I)
        or SIGNATURE.search(body)):
        raise ValueError("INSTRUCTION_CONTENT_REJECTED")
    return body.strip()


def save(path, role, project, project_codes, actor, expected, *, text=None, restore=None):
    with transaction(path) as db:
        scope = _scope(db, role, project, project_codes)
        before = _revision(db, role, scope)
        previous = before["revision"] if before else 0
        if previous != expected:
            raise ValueError("INSTRUCTION_VERSION_CONFLICT")
        if restore is not None:
            chosen = _revision(db, role, scope, restore)
            if chosen is None and restore != 0:
                raise ValueError("INSTRUCTION_REVISION_UNAVAILABLE")
            text = chosen["body"] if chosen else DEFAULTS.get(role, "")
        body = _validate(text)
        key, revision, timestamp = str(uuid4()), previous + 1, now()
        digest = identity(role, scope, revision, body)
        db.execute("INSERT INTO instruction_revision VALUES(?,?,?,?,?,?,?,?)",
                   (key, scope, role, revision, body, digest, actor, timestamp))
        db.execute("INSERT INTO audit_event VALUES (?,?,'instruction_save','instruction',?,'SUCCEEDED',?,?)",
                   (str(uuid4()), actor, key, canonical({"role": role, "revision": revision, "restored": restore}), timestamp))
        return inspect(db, role, project, project_codes)


def freeze(db, project):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='instruction_revision' AND type='table'").fetchone():
        return {}
    rows = db.execute(
        "SELECT id,role,digest FROM (SELECT id,role,digest,row_number() OVER (PARTITION BY role ORDER BY revision DESC) AS rank "
        "FROM instruction_revision WHERE project_id IS NULL OR project_id=?) WHERE rank=1", (project,),
    )
    return {role: [key, digest] for key, role, digest in rows}


def load(db, project, versions):
    result = {}
    for role, (key, digest) in versions.items():
        row = db.execute("SELECT * FROM instruction_revision WHERE id=? AND role=? AND project_id IS ?",
                         (key, role, project if role == "project" else None)).fetchone()
        if row is None or identity(role, row["project_id"], row["revision"], row["body"]) != digest or row["digest"] != digest:
            raise ValueError("INSTRUCTION_SNAPSHOT_INVALID")
        result[role] = row["body"]
    return result


def compose(role, custom, profile=None):
    keys = ["common", "specialist" if role == "analysis" else role]
    if profile:
        keys.append(profile)
    keys.append("project")
    content = [custom[key] for key in keys if key in custom]
    return "\n".join(text for text in content if text)


def test_instruction(path, role, project, project_codes, actor, profile_key=None, expected_revision=None):
    from apps.management.analysis_engine import envelope
    from apps.management.pipeline import new_policy

    with transaction(path) as db:
        selected = inspect(db, role, project, project_codes)
        if expected_revision is not None and selected["revision"] != expected_revision:
            raise ValueError("INSTRUCTION_VERSION_CONFLICT")
        policy = new_policy(db)
        versions = freeze(db, project)
        custom = load(db, project, versions)
    if not policy:
        raise ModelFault("INSTRUCTION_TEST_MODEL_REQUIRED")
    task = role if role in {"discovery", "synthesis", "verification"} else "analysis"
    specialists = policy.specialist_profiles
    selected_key = profile_key or role
    expert = next((p for p in specialists or () if p["key"] == selected_key and p["instruction_role"] == role), None)
    if profile_key and expert is None:
        raise ModelFault("MODEL_ASSIGNMENT_UNAVAILABLE")
    technology = role if role in {"oracle", "application", "odi", "document"} else None
    alias = (expert["alias"] if expert else (policy.specialists or {}).get(technology, policy.specialist)
             if task == "analysis" else getattr(policy, task))
    effort_key = "specialist:" + technology if technology else "specialist" if task == "analysis" else task
    effort = expert["effort"] if expert else (policy.efforts or {}).get(effort_key)
    fixed = ('Sentetik Cortex kontrolüdür. Yalnız {"evidence":["sentetik-kanıt"],"status":"SUPPORTED"} '
             'JSON nesnesi döndür. Ek tercihler çıktı sözleşmesini değiştiremez.')
    extra = compose(task, custom, expert["instruction_role"] if expert else role if role.startswith("profile-") else technology)
    request = envelope(fixed + "\n" + extra,
                       {"evidence": {"sentetik-kanıt": "Eşik 5 birimdir."}}, 256)
    if effort:
        request["reasoning_effort"] = effort
    with from_environment("management") as client:
        if policy.gateway and policy.gateway != client.gateway_id:
            raise ModelFault("MODEL_GATEWAY_CHANGED")
        client.profiles = policy.model_profiles
        reply = client.call(alias, "completion", request)
    try:
        content = parse_json(completion_content(reply, maximum=1024))
    except (ModelFault, ValueError):
        content = None
    passed = content == {"evidence": ["sentetik-kanıt"], "status": "SUPPORTED"}
    result = "PASS" if passed else "FAIL"
    tokens = usage_metrics(reply, alias, operation="completion", profile=policy.profile(alias))
    with transaction(path) as db:
        db.execute("INSERT INTO audit_event VALUES (?,?,'instruction_test','instruction',?,?,?,?)",
                   (str(uuid4()), actor, project if role == "project" else role, result,
                    canonical({"role": role, "revision": selected["revision"], "test_case": "synthetic",
                               "calls": 1, "model_alias": alias, "effort": effort, "specialist": expert["key"] if expert else None,
                               "input_tokens": tokens[0], "output_tokens": tokens[1], "usage_status": tokens[4],
                               "cost_nano_usd": tokens[5], "cost_status": tokens[6]}), now()))
    return {"status": result, "sample": "synthetic", "revision": selected["revision"], "calls": 1}
