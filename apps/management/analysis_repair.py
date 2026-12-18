"""Tamamlanmış günlük pakette yalnız açık analiz kapsamının onarımı."""
from collections import Counter, defaultdict
from contextlib import closing
from copy import deepcopy
from datetime import UTC, datetime
import json
import re
import shutil
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from apps.management.analysis_claims import ClaimContract, COMPACT_CLAIMS_INSTRUCTION, structurally_covered_relations
from apps.management.analysis_engine import AnalysisEngine, MODEL_SCOPES, PROMPT, analysis_targets, specialist_window
from apps.management.analysis_plan import _proof_cost, _safe_context
from apps.management.build_models import BuildModels, BuildPolicy
from apps.management.catalog import candidate_catalog
from apps.management.models import ModelFault
from apps.management.queue import _event
from apps.management.registry import transaction
from packages.compiler.build import Source, _scope, validate_content
from packages.compiler.cross_source import resolve_cross_source
from packages.compiler.embedding import PreviousVectors, index_vectors
from packages.compiler.ingest import SIGNATURE, digest
from packages.compiler.model import canonical, identity
from packages.compiler.retrieval_context import contextualize, validate_context
from packages.contracts import parse_json
from packages.knowledge import file_digest
from packages.knowledge.standalone import validate_file


REPAIR_TASK = "analysis-repair"
PREPARED_TASK = "repair-prepared"
ODI_COLUMN = re.compile(r'^(?:"?[A-Za-z][\w$#]*"?\.)?"?[A-Za-z][\w$#]*"?$', re.I)
ODI_JOIN = re.compile(r'^\s*\(?\s*\w+\.\w+\s*=\s*\w+\.\w+\s*\)?\s*$', re.I)
ODI_METADATA_FIELDS = {None, "IDataSet", "IDataSet/ITable", "TargetTable", "ITable/OptCtxCode", "LschemaName/IndWorkTarg/OptCtxCode"}
UNCERTAIN_REASONS = {"UNRESOLVED_TARGET", "AMBIGUOUS_TARGET", "CONFLICTING_EVIDENCE", "INSUFFICIENT_EVIDENCE", "CLAIM_NOT_SUPPORTED"}


def queue_repair(queue, previous, actor, project_codes, *, evidence_only=False):
    with transaction(queue.path) as db:
        state = queue._select(db, previous, project_codes)
        artifact = db.execute("SELECT * FROM build_artifact WHERE job_id=? AND status='VALIDATED'", (previous,)).fetchone()
        tasks = dict(db.execute("SELECT task_key,checkpoint_json FROM task WHERE job_id=? AND task_key IN "
                                "('acquire','build-policy','analysis-plan')", (previous,)))
        if (state["status"] != "SUCCEEDED" or not artifact or not parse_json(tasks.get("acquire") or "{}").get("daily")
                or not parse_json(tasks.get("analysis-plan") or "{}").get("finished")):
            raise ValueError("ANALYSIS_REPAIR_BASELINE_INVALID")
        key = identity("daily-analysis-repair-evidence-v1" if evidence_only else "daily-analysis-repair-v1",
                       previous, artifact["package_id"])
        existing = db.execute("SELECT id FROM job WHERE idempotency_key=?", (key,)).fetchone()
        if existing:
            return existing[0]
        if db.execute("SELECT 1 FROM job WHERE project_id=? AND (status IN ('QUEUED','RUNNING','CANCELLING') "
                      "OR status='SUCCEEDED' AND created_at>?)", (state["project_id"], state["created_at"])).fetchone():
            raise ValueError("ANALYSIS_REPAIR_BASELINE_STALE")
        job, stamp = str(uuid4()), queue._time()
        db.execute("INSERT INTO job (id,project_id,source_snapshot_id,idempotency_key,status,stage,created_by,created_at,"
                   "updated_by,updated_at) VALUES (?,?,?,?,'QUEUED','analysis',?,?,?,?)",
                   (job, state["project_id"], state["source_snapshot_id"], key, actor, stamp, actor, stamp))
        baseline = canonical({"job": previous, "package_id": artifact["package_id"],
                              "manifest_sha256": artifact["manifest_sha256"], "evidence_only": evidence_only})
        for task_key, value, status in (("acquire", tasks["acquire"], "SUCCEEDED"),
                                        ("build-policy", tasks["build-policy"], "SUCCEEDED"),
                                        (REPAIR_TASK, baseline, "PENDING")):
            db.execute("INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint,checkpoint_json) "
                       "VALUES (?,?,?,'settings',?,?,?)", (str(uuid4()), job, task_key, status, digest(value.encode()), value))
        _event(db, job, "queued", stamp)
        return job


def _frozen_sources(db, root, state):
    from apps.management.pipeline import _read_snapshot

    config, frozen = db.execute("SELECT config_sha256,created_at FROM source_snapshot WHERE id=? AND project_id=?",
                                (state["source_snapshot_id"], state["project_id"])).fetchone()
    if not re.fullmatch(r"[0-9a-f]{64}", config):
        raise ValueError("SNAPSHOT_POLICY_INVALID")
    plan = parse_json((root / "snapshot-policies" / f"{config}.json").read_bytes())
    if identity(plan) != config:
        raise ValueError("SNAPSHOT_POLICY_INVALID")
    sources = []
    for item in db.execute("SELECT i.*,s.source_key,s.kind FROM source_snapshot_item i JOIN source_config s "
                           "ON s.id=i.source_config_id AND s.project_id=? WHERE i.source_snapshot_id=?",
                           (state["project_id"], state["source_snapshot_id"])):
        key = item["source_config_id"]
        kind = "ddl_export" if key in plan.get("ddl_folders", ()) else item["kind"]
        oracle_input = plan.get("oracle_inputs", {}).get(key)
        sources.append(Source(item["source_key"], kind, item["component_id"], item["revision"],
                              _read_snapshot(root / "snapshots", item["content_sha256"]),
                              ("catalog:read", "catalog:source.read"), plan["required"][key],
                              plan.get("namespaces", {}).get(key), {"frozen_at": frozen} | oracle_input if oracle_input else None))
    return sources


def _proofs(database, ids):
    proofs = {}
    for identifier, locator, excerpt, checksum, source, path, source_hash, es, fs in database.execute(
        "SELECT e.id,e.locator_json,e.excerpt,e.excerpt_sha256,s.source_key,f.relative_path,f.content_sha256,"
        "ep.required_scopes_json,fp.required_scopes_json FROM evidence e JOIN source_file f ON f.id=e.source_file_id "
        "JOIN source_snapshot_item s ON s.id=f.source_snapshot_item_id JOIN visibility_policy ep ON ep.id=e.visibility_scope "
        "JOIN visibility_policy fp ON fp.id=f.visibility_scope WHERE e.id IN (SELECT value FROM json_each(?))",
        (canonical(sorted(ids)),)):
        scopes = set(parse_json(es)) | set(parse_json(fs))
        location = parse_json(locator)
        if (scopes <= MODEL_SCOPES and location.get("path") == path and digest(excerpt.encode()) == checksum
                and not SIGNATURE.search(excerpt) and not SIGNATURE.search(locator) and not SIGNATURE.search(path)):
            proofs[identifier] = {"source": source, "path": path, "source_hash": source_hash, "locator": location,
                                  "excerpt": excerpt, "scopes": sorted(scopes)}
    return proofs


def _prior_results(models, previous):
    with transaction(models.queue.path) as db:
        ancestors, cursor = [], previous
        while cursor and cursor not in ancestors:
            ancestors.append(cursor)
            marker = db.execute("SELECT checkpoint_json FROM task WHERE job_id=? AND task_key=?", (cursor, REPAIR_TASK)).fetchone()
            cursor = parse_json(marker[0]).get("job") if marker else None
        rows = db.execute("SELECT kind,output_ref FROM task WHERE job_id IN (SELECT value FROM json_each(?)) "
                          "AND kind IN ('analysis','verification') AND status='SUCCEEDED' AND output_ref IS NOT NULL",
                          (canonical(ancestors),)).fetchall()
    claims, reviewed = defaultdict(dict), defaultdict(set)
    for role, ref in rows:
        value = models._load(ref)
        if role == "analysis":
            for claim in value.get("claims", ()):
                claims[claim["unit_id"]][claim["claim_id"]] = claim
        else:
            for row in value.get("reviews", ()):
                reviewed[row["claim_id"]].add(row["decision"])
    return claims, reviewed


def _reviewed_units(index, claims, reviewed):
    complete = set()
    for batch in index["batches"]:
        for unit in batch["units"]:
            if unit["state"] != "OPEN" or unit.get("reason") in UNCERTAIN_REASONS:
                continue
            prior = list(claims.get(unit["id"], {}).values())
            if not prior or any(reviewed.get(claim["claim_id"]) != {"SUPPORTED"} for claim in prior):
                continue
            cited = {ref["id"] for claim in prior for ref in claim["evidence"]}
            if set(unit["evidence_ids"]) <= cited:
                complete.add(unit["id"])
    return complete


def _metadata_covered(proof, identifier, facts):
    kinds = facts.get(identifier, set())
    field = proof["locator"].get("field")
    if field in ODI_METADATA_FIELDS:
        return bool(kinds)
    if field == "ITxtMap":
        return "transforms_to" in kinds and bool(ODI_COLUMN.fullmatch(proof["excerpt"].strip()))
    if field == "ITxtSql":
        return "joins_column" in kinds and bool(ODI_JOIN.fullmatch(proof["excerpt"]))
    return False


def _deterministic_odi(database, index):
    """Yalnız native XML bağı ve doğrudan ayrıştırılmış ifade ile kapsanan parçalar."""
    from sqlglot import exp, parse_one
    from sqlglot.errors import SqlglotError

    units = [unit for batch in index["batches"] for unit in batch["units"] if unit["state"] == "OPEN"
             and unit["kind"] == "odi_mapping" and unit.get("reason") not in UNCERTAIN_REASONS]
    needed = {key for unit in units for key in unit["evidence_ids"]}
    proofs = _proofs(database, needed)
    facts, bound = defaultdict(set), defaultdict(set)
    for key, kind, origin, target in database.execute(
        "SELECT l.evidence_id,r.kind,r.from_entity_id,r.to_entity_id FROM relation_evidence l JOIN relation r ON r.id=l.relation_id "
        "WHERE r.verification_status='VERIFIED'"):
        if key in needed:
            facts[key].add(kind)
            bound[key].update((origin, target))
    for key, identifier in database.execute("SELECT l.evidence_id,e.id FROM entity_evidence l JOIN entity e ON e.id=l.entity_id "
                                             "WHERE e.verification_status='VERIFIED' AND l.claim_kind='definition'"):
        if key in needed:
            facts[key].add("definition")
            bound[key].add(identifier)
    anchors = {identifier: (kind, name, file_id, scope) for identifier, kind, name, file_id, scope in database.execute(
        "SELECT id,kind,qualified_name,source_file_id,visibility_scope FROM entity WHERE verification_status='VERIFIED'")}
    known, expressions, parsed = set(), {}, {}
    for key, proof in proofs.items():
        if _metadata_covered(proof, key, facts):
            known.add(key)
            continue
        field, excerpt = proof["locator"].get("field"), proof["excerpt"].strip()
        if (field not in {"ITxtMap", "ITxtSql"} or not facts[key] or not excerpt
                or proof["locator"].get("xml_class") not in {"SnpPopMapping", "SnpPopClause"}):
            continue
        token = field, excerpt
        if token not in parsed:
            try:
                tree = parse_one(excerpt, read="oracle")
                valid = isinstance(tree, exp.Expression) and not isinstance(tree, (exp.Command, exp.DDL, exp.DML, exp.Query,
                                                                                      exp.Table, exp.Identifier))
                if field == "ITxtSql":
                    valid = valid and isinstance(tree, (exp.Predicate, exp.And, exp.Or, exp.Not, exp.Paren))
                parsed[token] = valid
            except (SqlglotError, ValueError, RecursionError):
                parsed[token] = False
        if parsed[token]:
            expressions[key] = "business_rule" if field == "ITxtSql" else "transformation"

    complete, planned = set(), defaultdict(set)
    for unit in units:
        selected = set(unit["evidence_ids"])
        if not selected <= known | expressions.keys():
            continue
        unit_facts = []
        for key in sorted(selected & expressions.keys()):
            choices = [anchor for anchor in unit["entities"] if anchor in bound[key] and anchor in anchors]
            if not choices:
                break
            anchor = min(choices, key=lambda item: (anchors[item][0] != "odi_mapping", anchors[item][0] != "odi_clause", item))
            proof = proofs[key]
            token = (anchor, expressions[key], proof["source_hash"], canonical(proof["locator"].get("native_key")), proof["excerpt"])
            unit_facts.append((token, key))
        else:
            complete.add(unit["id"])
            for token, key in unit_facts:
                planned[token].add(key)

    inserted = 0
    for (anchor, kind, checksum, native, excerpt), proof_ids in planned.items():
        _, name, file_id, anchor_scope = anchors[anchor]
        required = set(parse_json(database.execute("SELECT required_scopes_json FROM visibility_policy WHERE id=?", (anchor_scope,)).fetchone()[0]))
        required.update(scope for key in proof_ids for scope in proofs[key]["scopes"])
        visibility = _scope(database, required)
        identifier = identity("odi-source-expression-v1", anchor, kind, checksum, native, excerpt, visibility)
        title = "ODI filtre koşulu" if kind == "business_rule" else "ODI dönüşüm ifadesi"
        qualified = f"{name[:120]} · {title} · {identifier[:16]}"
        primary = min(proof_ids)
        body = proofs[primary]["excerpt"]
        # Ad ve kaynak ifadesi aynı doğrulanmış native XML kaydından alınır.
        written = database.execute("INSERT OR IGNORE INTO entity VALUES (?,?,?,?,?,?,?,?,?)",
                                   (identifier, file_id, visibility, kind, qualified, qualified, title,
                                    canonical({"source_expression": {"anchor_id": anchor, "field": proofs[primary]["locator"]["field"],
                                                                     "method": "PARSER"}}), "VERIFIED")).rowcount
        if written:
            inserted += 1
            database.execute("INSERT INTO entity_evidence VALUES (?,?,'definition')", (identifier, primary))
            chunk = database.execute("INSERT INTO chunk (entity_id,visibility_scope,chunk_key,title,body,content_hash,verification_status) "
                                     "VALUES (?,?,?,?,?,?,'VERIFIED')", (identifier, visibility, identity(identifier, "definition"),
                                                                         title, body, digest(body.encode()))).lastrowid
            database.execute("INSERT INTO chunk_evidence VALUES (?,?)", (chunk, primary))
        database.executemany("INSERT OR IGNORE INTO entity_evidence VALUES (?,?,'context')",
                             [(identifier, key) for key in sorted(proof_ids - {primary})])
        relation = identity(anchor, identifier, "declares", "REFERENCE")
        database.execute("INSERT OR IGNORE INTO relation VALUES (?,?,?,?,?,'VERIFIED','REFERENCE',?)",
                         (relation, anchor, identifier, visibility, "declares", "Kaynak XML ifadesiyle açıkça bağlıdır."))
        database.executemany("INSERT OR IGNORE INTO relation_evidence VALUES (?,?)", [(relation, key) for key in sorted(proof_ids)])
    return complete, inserted


def _repair_items(database, index, claims, reviewed):
    open_rows = [(batch, unit) for batch in index["batches"] for unit in batch["units"] if unit["state"] == "OPEN"]
    pending = {unit["id"]: [claim for claim in claims.get(unit["id"], {}).values() if claim["claim_id"] not in reviewed]
               for _, unit in open_rows if unit.get("reason") == "VERIFICATION_PENDING"}
    needs = {key for _, unit in open_rows for key in unit["evidence_ids"]}
    needs.update(ref["id"] for rows in pending.values() for claim in rows for ref in claim["evidence"])
    cross_links = defaultdict(dict)
    for relation, origin, target, kind, state, encoded, proof in database.execute(
        "SELECT r.id,r.from_entity_id,r.to_entity_id,r.kind,r.verification_status,p.required_scopes_json,l.evidence_id "
        "FROM relation r JOIN entity a ON a.id=r.from_entity_id JOIN source_file af ON af.id=a.source_file_id "
        "JOIN entity b ON b.id=r.to_entity_id JOIN source_file bf ON bf.id=b.source_file_id "
        "JOIN relation_evidence l ON l.relation_id=r.id JOIN visibility_policy p ON p.id=r.visibility_scope "
        "WHERE af.source_snapshot_item_id<>bf.source_snapshot_item_id ORDER BY r.id,l.evidence_id"):
        scopes = parse_json(encoded)
        if set(scopes) <= MODEL_SCOPES:
            link = cross_links[origin].setdefault(relation, {"origin": origin, "target": target, "kind": kind,
                                                               "state": state, "scopes": scopes, "evidence_ids": []})
            link["evidence_ids"].append(proof)
            needs.add(proof)
    proofs = _proofs(database, needs)
    facts = defaultdict(set)
    for proof, kind in database.execute("SELECT l.evidence_id,r.kind FROM relation_evidence l JOIN relation r ON r.id=l.relation_id "
                                       "WHERE r.verification_status='VERIFIED'"):
        if proof in needs:
            facts[proof].add(kind)
    for (proof,) in database.execute("SELECT l.evidence_id FROM entity_evidence l JOIN entity e ON e.id=l.entity_id "
                                     "WHERE e.verification_status='VERIFIED' AND l.claim_kind='definition'"):
        if proof in needs:
            facts[proof].add("definition")
    labels = {identifier: _safe_context(name).encode()[:100].decode(errors="ignore")
              for identifier, name in database.execute("SELECT id,qualified_name FROM entity") if not SIGNATURE.search(name)}
    items, reviews, deterministic = [], [], set()
    for batch, original in open_rows:
        unit = dict(original)
        wanted = set(unit["evidence_ids"])
        existing = pending.get(unit["id"], [])
        if existing:
            wanted = {ref["id"] for claim in existing for ref in claim["evidence"]}
        elif batch["component"] and unit["kind"] == "odi_mapping" and wanted <= proofs.keys():
            wanted = {key for key in wanted if not _metadata_covered(proofs[key], key, facts)}
            if not wanted:
                deterministic.add(unit["id"])
                continue
        if not wanted <= proofs.keys() or not wanted:
            continue
        # Aynı XML ifade metninin farklı native bağ kanıtları aynı semantik incelemeyi gerektirmez.
        if not existing and unit["kind"] == "odi_mapping":
            distinct = {}
            for key in sorted(wanted):
                proof = proofs[key]
                locator = proof["locator"]
                token = canonical([proof["source_hash"], locator.get("xml_class"), locator.get("native_key"),
                                   locator.get("field"), proof["excerpt"]])
                distinct.setdefault(token, key)
            wanted = set(distinct.values())
        links = []
        for link in batch["dependencies"]:
            selected = wanted.intersection(link["evidence_ids"])
            if selected:
                links.append({key: value for key, value in link.items() if key != "target_evidence_ids"} |
                             {"evidence_ids": sorted(selected)})
        if not existing:
            for anchor in unit["entities"]:
                for link in cross_links.get(anchor, {}).values():
                    if set(link["evidence_ids"]) <= proofs.keys():
                        links.append(link)
                        wanted.update(link["evidence_ids"])
        unit.update(evidence_ids=sorted(wanted), label=labels.get(unit["entities"][0], unit["kind"]))
        entry = {"id": identity("repair-unit", index["snapshot"], unit["id"]), "source": batch["source"],
                 "component": batch["component"], "units": [unit], "links": links,
                 "evidence": {key: proofs[key] for key in sorted(wanted)},
                 "entity_labels": {key: labels.get(key, "") for key in set(unit["entities"]) |
                                   {link[end] for link in links for end in ("origin", "target")}},
                 "context_scopes": sorted({scope for key in wanted for scope in proofs[key]["scopes"]})}
        if existing:
            reviews.append((entry, {"claims": existing, "unresolved": [], "rejections": {}}))
        else:
            items.append(entry)
    return items, reviews, deterministic


def _group_items(items):
    by_source = defaultdict(list)
    for item in items:
        by_source[item["source"], item["component"]].append(item)
    for _, source_items in sorted(by_source.items()):
        group, cost = [], 0
        for item in source_items:
            size = sum(_proof_cost(proof) for proof in item["evidence"].values()) + 240
            if group and (len(group) >= 6 or cost + size > 10500):
                yield _merge(group)
                group, cost = [], 0
            group.append(item)
            cost += size
        if group:
            yield _merge(group)


def _merge(group):
    units = [unit for item in group for unit in item["units"]]
    return {"id": identity("repair-group-v1", [item["id"] for item in group]), "source": group[0]["source"],
            "component": group[0]["component"], "units": units,
            "links": [link for item in group for link in item["links"]],
            "evidence": {key: proof for item in group for key, proof in item["evidence"].items()},
            "entity_labels": {key: label for item in group for key, label in item["entity_labels"].items()},
            "context_scopes": sorted({scope for item in group for scope in item["context_scopes"]})}


def _repair_spec(engine, batch):
    context = engine.context.for_batch(batch, exact_sql=True, exact_predicates=True)
    contract = ClaimContract(batch, engine.snapshot, exact_context=True, numeric_context=context["evidence"], bind_expressions=True,
                             claim_limit=32)
    hints = {"ddl_export": "data", "odi_export": "processing"}
    payload = {"batch": contract.encode_batch(context), "source_role": hints.get(engine.source_kinds.get(batch["source"]), "unknown")}
    payload["analysis_targets"] = analysis_targets(payload["batch"], exact_context=True, prioritize=True)
    instruction = COMPACT_CLAIMS_INSTRUCTION + (
        " JSON alanlarını aynen kullan. En çok 32 iddia, her iddiada en çok dört kanıt kullan. Gereksiz alan değerleri null olabilir. Her birimde yalnız kaynak kanıtının "
        "doğrudan gösterdiği koşul, hesap veya ilişkileri yaz. Aynı kanıtı tekrar etme. Açık koşulun değişkenini, işaretini "
        "ve sayısını, dönüşümün işlevini belirt. CANDIDATE bağın çalışma zamanı sonucunu varsayma. Yetersiz kanıtta unresolved kaydı kullan."
    )
    technology, expert = engine.specialist_profile(batch)
    alias = expert["alias"] if expert else (engine.policy.specialists or {}).get(technology, engine.policy.specialist)
    return engine.spec("analysis-" + batch["id"], "analysis", alias, instruction, payload, contract.parse,
                       batch["id"], len(batch["units"]), technology=technology, expert=expert)


def _update_report(index, report, outcomes, deterministic, counts):
    result = deepcopy(index)
    by_unit = {item: (status, reasons.get(item)) for _, _, states, reasons in outcomes.values() for item, status in states.items()}
    all_states, reasons, batch_states = Counter(), Counter(), Counter()
    for batch in result["batches"]:
        for unit in batch["units"]:
            if unit["state"] == "OPEN":
                if unit["id"] in deterministic:
                    unit.update(state="COMPLETE", reason=None)
                elif unit["id"] in by_unit:
                    status, reason = by_unit[unit["id"]]
                    unit.update(state=status, reason=reason)
            all_states[unit["state"]] += 1
            if unit.get("reason"):
                reasons[unit["reason"]] += 1
        batch["state"] = "COMPLETE" if all(unit["state"] == "COMPLETE" for unit in batch["units"]) else "OPEN"
        batch["reason"] = next((unit["reason"] for unit in batch["units"] if unit.get("reason")), None)
        batch_states[batch["state"]] += 1
    return result, report | {"unit_states": dict(all_states), "reasons": dict(reasons), "batch_states": dict(batch_states),
                             "repair": counts | {"deterministic_units": len(deterministic)}, "finished": True}


def _semantic_coverage(database, index):
    counts = defaultdict(Counter)
    for batch in index["batches"]:
        counts[batch["source"]].update(unit["state"] for unit in batch["units"])
    for identifier, source in database.execute("SELECT id,source_key FROM source_snapshot_item"):
        scopes = {scope for (value,) in database.execute("SELECT p.required_scopes_json FROM source_file f "
                 "JOIN visibility_policy p ON p.id=f.visibility_scope WHERE f.source_snapshot_item_id=?", (identifier,))
                  for scope in parse_json(value)}
        if not scopes:
            continue
        total, unresolved = sum(counts[source].values()), counts[source]["OPEN"]
        database.execute("INSERT OR REPLACE INTO coverage VALUES (?,?,?,?,?,?,?,?,?)",
                         (identity(identifier, "semantic_analysis"), identifier, _scope(database, scopes), "semantic_analysis",
                          "PARTIAL" if unresolved else "SUPPORTED", total, unresolved,
                          "ANALYSIS_INCOMPLETE" if unresolved else None, "Güncel uzman birimi kapsamı"))


def recover_prepared_repair(queue, root, lease, cancelled, stage, index_hash):
    """Worker'ın commit ettiği dosyayı model çağrısı yapmadan sonlandırır."""
    from apps.management import build_progress

    parent = (root / "packages").resolve()
    if (stage.name != "knowledge.sqlite" or not stage.parent.name.startswith(".repair-")
            or stage.parent.resolve().parent != parent or stage.is_symlink() or stage.parent.is_symlink()
            or not re.fullmatch(r"[a-f0-9]{64}", index_hash)):
        raise ValueError("REPAIR_PREPARED_PATH_INVALID")
    with transaction(queue.path) as db:
        state = dict(queue._owned(db, lease, queue._time()))
        project = db.execute("SELECT code FROM project WHERE id=?", (state["project_id"],)).fetchone()[0]
        rows = dict(db.execute("SELECT task_key,checkpoint_json FROM task WHERE job_id=? AND task_key IN ('analysis-plan',?)",
                               (lease.job, REPAIR_TASK)))
        report = parse_json(rows["analysis-plan"])
        marker = parse_json(rows[REPAIR_TASK])
        prepared = db.execute("SELECT checkpoint_json FROM task WHERE job_id=? AND task_key=?", (lease.job, PREPARED_TASK)).fetchone()
        if report.get("finished") or report.get("repair", {}).get("previous_job") != marker["job"]:
            raise ValueError("REPAIR_PREPARED_REPORT_INVALID")
    directory = root / "model-checkpoints"

    def read_index(checksum):
        if not re.fullmatch(r"[a-f0-9]{64}", checksum):
            raise ValueError("ANALYSIS_CHECKPOINT_INVALID")
        value = (directory / (checksum + ".json")).read_bytes()
        if digest(value) != checksum:
            raise ValueError("ANALYSIS_CHECKPOINT_INVALID")
        return parse_json(value)

    previous, repaired = read_index(report["index_sha256"]), read_index(index_hash)
    if (previous["id"] != repaired["id"] or repaired["snapshot"] != state["source_snapshot_id"]
            or repaired["project"] != project or previous["totals"] != repaired["totals"]):
        raise ValueError("ANALYSIS_CHECKPOINT_INVALID")
    baseline_units = {unit["id"]: unit for batch in previous["batches"] for unit in batch["units"]}
    repaired_units = {unit["id"]: unit for batch in repaired["batches"] for unit in batch["units"]}
    if baseline_units.keys() != repaired_units.keys():
        raise ValueError("ANALYSIS_CHECKPOINT_INVALID")
    for identifier, unit in repaired_units.items():
        original = baseline_units[identifier]
        if ({k: v for k, v in original.items() if k not in {"state", "reason"}} !=
                {k: v for k, v in unit.items() if k not in {"state", "reason"}}
                or original["state"] == "COMPLETE" and unit["state"] != "COMPLETE"):
            raise ValueError("ANALYSIS_CHECKPOINT_INVALID")
    manifest = validate_file(stage, project)
    package = manifest["package_id"]
    if manifest["source_snapshot"]["snapshot_id"] != state["source_snapshot_id"] or package == marker["package_id"]:
        raise ValueError("REPAIR_PREPARED_PACKAGE_INVALID")
    source_states = defaultdict(Counter)
    for batch in repaired["batches"]:
        source_states[batch["source"]].update(unit["state"] for unit in batch["units"])
    with closing(sqlite3.connect(stage.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as database:
        observed = {source: (total, open_count) for source, total, open_count in database.execute(
            "SELECT s.source_key,c.inspected_count,c.unresolved_count FROM coverage c JOIN source_snapshot_item s "
            "ON s.id=c.source_snapshot_item_id WHERE c.capability='semantic_analysis'")}
        if (observed != {key: (sum(values.values()), values["OPEN"]) for key, values in source_states.items()}
                or database.execute("SELECT 1 FROM chunk c WHERE NOT EXISTS(SELECT 1 FROM chunk_vector v WHERE v.chunk_id=c.id) LIMIT 1").fetchone()):
            raise ValueError("REPAIR_PREPARED_COVERAGE_INVALID")
    units = Counter(unit["state"] for unit in repaired_units.values())
    reasons = Counter(unit["reason"] for unit in repaired_units.values() if unit.get("reason"))
    batches = Counter(batch["state"] for batch in repaired["batches"])
    report.update(index_sha256=index_hash, unit_states=dict(units), reasons=dict(reasons), batch_states=dict(batches),
                  finished=True, indexing_status="COMPLETE", semantic_status="INCOMPLETE" if units["OPEN"] else "COMPLETE")
    if prepared:
        checkpoint = parse_json(prepared[0])
        if checkpoint["index_hash"] != index_hash or checkpoint["package"] != package:
            raise ValueError("REPAIR_PREPARED_REPORT_INVALID")
        saved_report = checkpoint["report"]
        if saved_report["unit_states"] != dict(units) or saved_report["reasons"] != dict(reasons):
            raise ValueError("REPAIR_PREPARED_REPORT_INVALID")
        report["repair"] = saved_report["repair"]
    else:
        report["repair"]["prepared_recovery"] = True
    if cancelled.is_set():
        return
    checksum = file_digest(stage)
    destination = parent / package
    if destination.exists():
        raise ValueError("REPAIR_PREPARED_PACKAGE_EXISTS")
    destination.mkdir()
    stage.replace(destination / "knowledge.sqlite")
    stamp = queue._time()
    with transaction(queue.path) as db:
        queue._owned(db, lease, stamp)
        db.execute("UPDATE task SET status='SUCCEEDED',input_fingerprint=?,checkpoint_json=?,finished_at=? "
                   "WHERE job_id=? AND task_key='analysis-plan'", (index_hash, canonical(report), stamp, lease.job))
        db.execute("INSERT INTO build_artifact VALUES (?,?,?,?,?,?,?,'VALIDATED',NULL,NULL,NULL,?)",
                   (str(uuid4()), lease.job, state["project_id"], state["source_snapshot_id"], package, checksum,
                    f"packages/{package}", stamp))
        db.execute("UPDATE task SET status='SUCCEEDED',finished_at=? WHERE job_id=? AND task_key=?", (stamp, lease.job, REPAIR_TASK))
        db.execute("UPDATE task SET status='SUCCEEDED',finished_at=? WHERE job_id=? AND task_key=?", (stamp, lease.job, PREPARED_TASK))
        db.execute("UPDATE job SET stage='package',completed_units=1,total_units=1,error_code=NULL WHERE id=?", (lease.job,))
        _event(db, lease.job, "progress", stamp, code="PACKAGE_READY")
        build_progress.record(db, lease.job, stamp, "package", "SUCCEEDED")


def repair_worker(queue, root, lease, cancelled, baseline):
    from apps.management import build_progress, instructions
    from apps.management.pipeline import _save_object, from_environment
    from apps.management.source_fact_repair import TARGET_UNCERTAINTY, resolve_source_facts

    with transaction(queue.path) as db:
        state = dict(queue._owned(db, lease, queue._time()))
        project = db.execute("SELECT code FROM project WHERE id=?", (state["project_id"],)).fetchone()[0]
        previous = baseline["job"]
        report = parse_json(db.execute("SELECT checkpoint_json FROM task WHERE job_id=? AND task_key='analysis-plan'", (previous,)).fetchone()[0])
        saved = dict(db.execute("SELECT task_key,checkpoint_json FROM task WHERE job_id=? AND task_key IN ('build-policy','acquire')", (lease.job,)))
        policy = BuildPolicy.from_settings(parse_json(saved["build-policy"]))
        pinned = instructions.load(db, state["project_id"], policy.instruction_versions or {})
        sources = _frozen_sources(db, root, state)
    directory = root / "model-checkpoints"
    index_path = directory / (report["index_sha256"] + ".json")
    raw = index_path.read_bytes()
    if digest(raw) != report["index_sha256"]:
        raise ValueError("ANALYSIS_CHECKPOINT_INVALID")
    index = parse_json(raw)
    if index["snapshot"] != state["source_snapshot_id"] or index["project"] != project:
        raise ValueError("ANALYSIS_SNAPSHOT_MISMATCH")
    manifest, connection = candidate_catalog(root, project, baseline)
    connection.close()
    original = root / "packages" / baseline["package_id"] / "knowledge.sqlite"
    package = str(uuid4())
    destination = root / "packages" / package
    timestamp = datetime.now(UTC).isoformat()
    if cancelled.is_set():
        return
    for phase in ("snapshot", "parse", "discovery"):
        build_progress.transition(queue, lease, phase, "SKIPPED")
    try:
        with from_environment("management") as client, TemporaryDirectory(dir=destination.parent, prefix=".repair-") as temp:
            if policy.gateway and policy.gateway != client.gateway_id:
                raise ModelFault("MODEL_GATEWAY_CHANGED")
            models = BuildModels(queue, root, lease, cancelled, client, policy, state["source_snapshot_id"], state["project_id"],
                                 _save_object, reuse_cache=True, instructions=pinned, preprocessing=parse_json(saved["acquire"])["embedding_preprocessing"],
                                 single_pass=True)
            evidence_only = baseline.get("evidence_only", False)
            review_size = (1 if report.get("reasons", {}).get("VERIFICATION_PENDING", 0) <= 50 else 4) if evidence_only else None
            engine = AnalysisEngine(models, {source.key for source in sources}, sources, semantic_only=True, strict_claim_schema=True,
                                    review_group_size=review_size)
            engine.prompt_version = PROMPT
            stage = Path(temp) / "knowledge.sqlite"
            shutil.copyfile(original, stage)
            with closing(sqlite3.connect(stage)) as database, database:
                database.execute("PRAGMA foreign_keys=ON")
                database.execute("UPDATE package_metadata SET package_id=?,built_at=? WHERE singleton=1", (package, timestamp))
                cross = {} if report.get("repair") else resolve_cross_source(database, sources)
                claims, reviewed = _prior_results(models, previous)
                items, successes, deterministic = _repair_items(database, index, claims, reviewed)
                exact_units, expression_count = _deterministic_odi(database, index)
                deterministic.update(exact_units)
                source_units, source_fact_count, metadata_count = resolve_source_facts(database, index, sources)
                deterministic.update(source_units)
                prior_units = _reviewed_units(index, claims, reviewed)
                deterministic.update(prior_units)
                items = [item for item in items if item["units"][0].get("reason") not in TARGET_UNCERTAINTY]
                if evidence_only:
                    items = []
                original_batches = list(_group_items(items))
                with transaction(queue.path) as db:
                    attempted = {key for (key,) in db.execute("SELECT DISTINCT t.task_key FROM task t JOIN model_call c ON c.task_id=t.id "
                                                                "WHERE t.job_id=? AND t.kind='analysis'", (lease.job,))}
                batches = []
                for batch in original_batches:
                    remainder = [unit for unit in batch["units"] if unit["id"] not in deterministic]
                    if not remainder:
                        continue
                    if len(remainder) == len(batch["units"]) or "analysis-" + batch["id"] in attempted:
                        batches.append(batch)
                    else:
                        batches.append(specialist_window(batch, remainder))
                successes = [(batch, result) for batch, result in successes
                             if any(unit["id"] not in deterministic for unit in batch["units"])]
                outcomes = {}
                pending_report = report | {"finished": False, "repair": {"previous_job": previous,
                    "requests_planned": len(batches), "cross_source": cross, "deterministic_units": len(deterministic),
                    "source_expression_records": expression_count, "source_syntax_records": source_fact_count,
                    "metadata_units": metadata_count,
                    "previously_reviewed_units": len(prior_units),
                    "reused_pending_review_units": len(successes), "evidence_only": evidence_only}}
                with transaction(queue.path) as db:
                    queue._owned(db, lease, queue._time())
                    db.execute("INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint,checkpoint_json) "
                               "VALUES (?,?,'analysis-plan','analysis','RUNNING',?,?) ON CONFLICT(job_id,task_key) "
                               "DO UPDATE SET status='RUNNING',checkpoint_json=excluded.checkpoint_json",
                               (str(uuid4()), lease.job, report["index_sha256"], canonical(pending_report)))
                build_progress.transition(queue, lease, "analysis", "RUNNING" if batches else "SKIPPED")

                def analyze(batch):
                    try:
                        spec = _repair_spec(engine, batch)
                    except ModelFault as error:
                        if str(error) != "ANALYSIS_CONTEXT_LIMIT":
                            raise
                        return batch, None, str(error)
                    result, issue = engine.run_if_admitted(spec)
                    return batch, result, issue

                for batch, result, issue in models.run_specialists(batches, analyze, prefetch=True):
                    if result:
                        remaining = [unit for unit in batch["units"] if unit["id"] not in deterministic]
                        if remaining:
                            visible = {unit["id"] for unit in remaining}
                            successes.append((batch | {"units": remaining}, result | {
                                "claims": [claim for claim in result["claims"] if claim["unit_id"] in visible],
                                "unresolved": [gap for gap in result["unresolved"] if gap["unit_id"] in visible]}))
                    else:
                        outcomes[batch["id"]] = ("OPEN", issue, {unit["id"]: "OPEN" for unit in batch["units"]},
                                                   {unit["id"]: issue for unit in batch["units"]})
                if batches:
                    build_progress.transition(queue, lease, "analysis", "PARTIAL" if outcomes else "SUCCEEDED")
                build_progress.transition(queue, lease, "synthesis", "SKIPPED")
                build_progress.transition(queue, lease, "verification", "RUNNING")
                engine.verify(database, project, successes, [], outcomes, structurally_covered_relations(database, successes))
                pending_units = {unit["id"] for batch in index["batches"] for unit in batch["units"]
                                 if unit["state"] == "OPEN" and unit.get("reason") == "VERIFICATION_PENDING"}
                negative = {unit for unit in pending_units if any(reviewed.get(claim["claim_id"], set()) - {"SUPPORTED"}
                            for claim in claims.get(unit, {}).values())}
                for _, _, states, reasons in outcomes.values():
                    for unit in negative & states.keys():
                        if states[unit] == "COMPLETE":
                            states[unit], reasons[unit] = "OPEN", "CLAIM_NOT_SUPPORTED"
                build_progress.transition(queue, lease, "verification", "PARTIAL" if engine.counts["pending_reviews"] else "SUCCEEDED")
                index, report = _update_report(index, report, outcomes, deterministic,
                                               {"requests_planned": len(batches), "cross_source": cross, "claims": dict(engine.counts),
                                                "source_expression_records": expression_count, "source_syntax_records": source_fact_count,
                                                "metadata_units": metadata_count,
                                                "previously_reviewed_units": len(prior_units),
                                                "evidence_only": evidence_only,
                                                "previous_job": previous})
                _semantic_coverage(database, index)
                report["index_sha256"] = digest(canonical(index).encode())
                _save_object(directory, report["index_sha256"], canonical(index).encode())
                contextualize(database)
                database.execute("INSERT INTO chunk_fts(chunk_fts) VALUES('rebuild')")
                build_progress.transition(queue, lease, "vectorize", "RUNNING")
                previous_vectors = PreviousVectors(database, models.embedding)
                vectors = index_vectors(database, models.embedding, models.encode, **models.embedding_options,
                                        previous=previous_vectors, missing_only=True)
                if database.execute("SELECT 1 FROM chunk c WHERE NOT EXISTS(SELECT 1 FROM chunk_vector v WHERE v.chunk_id=c.id) LIMIT 1").fetchone():
                    raise ModelFault("EMBEDDING_INDEX_PARTIAL")
                build_progress.transition(queue, lease, "vectorize", "SUCCEEDED")
                build_progress.transition(queue, lease, "package", "RUNNING")
                manifest.update(package_id=package, built_at=timestamp)
                manifest.pop("artifacts", None)
                limitations = set(manifest["coverage"]["known_limitations"])
                if report["unit_states"].get("OPEN", 0):
                    limitations.add("ANALYSIS_INCOMPLETE")
                else:
                    limitations.discard("ANALYSIS_INCOMPLETE")
                manifest["coverage"]["known_limitations"] = sorted(limitations)
                manifest["security"]["visibility_policies"] = [{"id": key, "requires_all": parse_json(value)} for key, value in
                    database.execute("SELECT id,required_scopes_json FROM visibility_policy ORDER BY id")]
                manifest["provenance"]["model_profile"]["embedding"] = vectors
                database.execute("UPDATE package_info SET metadata=? WHERE singleton=1", (canonical(manifest),))
                database.execute("INSERT INTO chunk_fts(chunk_fts,rank) VALUES('integrity-check',1)")
                validate_content(database)
                validate_context(database)
            if cancelled.is_set():
                return
            report.update(indexing_status="COMPLETE", semantic_status="INCOMPLETE" if report["unit_states"].get("OPEN", 0) else "COMPLETE")
            with transaction(queue.path) as db:
                queue._owned(db, lease, queue._time())
                db.execute("INSERT INTO task (id,job_id,task_key,kind,status,input_fingerprint,checkpoint_json) "
                           "VALUES (?,?,?,'settings','PENDING',?,?) ON CONFLICT(job_id,task_key) DO UPDATE SET "
                           "status='PENDING',input_fingerprint=excluded.input_fingerprint,checkpoint_json=excluded.checkpoint_json",
                           (str(uuid4()), lease.job, PREPARED_TASK, report["index_sha256"], canonical({"index_hash": report["index_sha256"],
                               "package": package, "stage": str(stage.resolve().relative_to(root.resolve())), "report": report})))
            # Büyük kaynak snapshot'ları ve model bağlamları paket kontrolü için gerekli değildir.
            del engine, sources, claims, reviewed, items, successes, batches, original_batches, previous_vectors, database
            import gc
            gc.collect()
            recover_prepared_repair(queue, root, lease, cancelled, stage, report["index_sha256"])
    except ModelFault as error:
        with transaction(queue.path) as db:
            queue._owned(db, lease, queue._time())
            db.execute("UPDATE job SET error_code=? WHERE id=?", (str(error), lease.job))
        raise ValueError("BUILD_MODEL_STEP_FAILED") from None
