"""Elle başlatılan artımlı işin kaynak ve etki kaydı."""
import sqlite3
from uuid import uuid4

from apps.management.analysis_claims import safe_analysis_text
from apps.management.catalog import candidate_catalog
from apps.management.registry import source_scope, transaction
from packages.compiler.build import COMPILER
from packages.compiler.incremental import graph_impact, resource_changes
from packages.compiler.model import canonical, identity
from packages.contracts import parse_json


TASK = "incremental-impact"


def baseline(database, project, job, queued_at, *, package_id=None, daily=False):
    scope = ("EXISTS(SELECT 1 FROM task WHERE job_id=j.id AND task_key='acquire' "
             "AND json_extract(checkpoint_json,'$.daily')=1)") if daily else f"{source_scope('j')}='full'"
    return database.execute(
        f"""SELECT a.package_id,a.manifest_sha256,a.source_snapshot_id,a.job_id,
                   (SELECT checkpoint_json FROM task WHERE job_id=j.id AND task_key='build-policy') AS policy
            FROM build_artifact a JOIN job j ON j.id=a.job_id AND j.project_id=a.project_id
            WHERE a.project_id=? AND a.job_id!=? AND a.created_at<=? AND j.status='SUCCEEDED'
              AND a.status IN ('VALIDATED','APPROVED') AND {scope}
              AND (? IS NULL OR a.package_id=?)
            ORDER BY a.created_at DESC,a.id DESC LIMIT 1""",
        (project, job, queued_at, package_id, package_id),
    ).fetchone()


def report_state(database, job):
    row = database.execute("SELECT checkpoint_json FROM task WHERE job_id=? AND task_key=?", (job, TASK)).fetchone()
    return parse_json(row[0]) if row else None


def save_report(queue, lease, report):
    with transaction(queue.path) as database:
        stamp = queue._time()
        if queue._owned(database, lease, stamp)["status"] != "RUNNING":
            return
        database.execute("""INSERT INTO task(id,job_id,task_key,kind,status,input_fingerprint,checkpoint_json,
                                             started_at,finished_at) VALUES (?,?,?,'incremental','SUCCEEDED',?,?,?,?)
                            ON CONFLICT(job_id,task_key) DO UPDATE SET checkpoint_json=excluded.checkpoint_json,
                                                                       finished_at=excluded.finished_at""",
                         (str(uuid4()), lease.job, TASK, identity(lease.job, TASK), canonical(report), stamp, stamp))


def prepare(queue, lease, root, state, project, records, selection, plan, read_snapshot):
    daily = bool(selection.get("daily"))
    with transaction(queue.path) as database:
        pinned = selection.get("baseline_package")
        baseline_record = baseline(database, state["project_id"], lease.job, state["created_at"],
                                   package_id=pinned, daily=daily) if pinned else None
        previous_items = {} if baseline_record is None else dict(database.execute(
            """SELECT c.source_key,i.content_sha256 FROM source_snapshot_item i
               JOIN source_config c ON c.id=i.source_config_id AND c.project_id=? WHERE i.source_snapshot_id=?""",
            (state["project_id"], baseline_record["source_snapshot_id"]),
        ).fetchall())
        current_policy = database.execute(
            "SELECT checkpoint_json FROM task WHERE job_id=? AND task_key='build-policy'", (lease.job,),
        ).fetchone()
    partial = (not daily and selection.get("source_scope") == "partial") or bool(plan.get("unavailable")) or any(
        item.get("coverage", {}).get("unavailable", 0) for item in plan.get("oracle_inputs", {}).values()
    )
    report = dict(status="BASELINE_REQUIRED", partial=partial, source_changes=[],
                  previous_job=baseline_record["job_id"] if baseline_record else None)
    if baseline_record is None:
        return None, report
    try:
        manifest, base = candidate_catalog(root, project, baseline_record)
    except (OSError, ValueError, sqlite3.Error):
        report["status"] = "BASELINE_UNAVAILABLE"
        return None, report
    same_policy = (current_policy[0] if current_policy else None) == baseline_record["policy"]
    report["same_model_policy"] = same_policy
    report["status"] = "PARTIAL_INPUT" if partial else "CHANGED"
    if manifest["provenance"]["compiler_version"] != COMPILER:
        report["status"] = "COMPILER_CHANGED"
    elif not same_policy:
        report["status"] = "MODEL_POLICY_CHANGED"
    elif not partial and baseline_record["source_snapshot_id"] == state["source_snapshot_id"]:
        report["status"] = "NO_CHANGE"
    try:
        if report["status"] == "NO_CHANGE":
            return base, report
        for entry in records:
            before = previous_items.pop(entry["source_key"], None)
            after = entry["content_sha256"]
            if before == after:
                report["source_changes"].append(dict(state="UNCHANGED"))
                continue
            old = read_snapshot(root / "snapshots", before) if before else ()
            new = read_snapshot(root / "snapshots", after)
            diff = resource_changes(old, new, kind=entry["kind"], complete=not partial)
            report["source_changes"].append(dict(state="UPDATED" if before else "ADDED", **diff))
        report["unavailable_sources"] = len(plan.get("unavailable", ()))
        report["unobserved_sources"] = len(previous_items) if partial else 0
        report["removed_sources"] = 0 if partial else len(previous_items)
        if partial or report["status"] != "CHANGED":
            base.close()
            return None, report
        return base, report
    except Exception:
        base.close()
        raise


def describe_impact(previous, current, report):
    impact = graph_impact(previous, current)
    report.update(added=impact.added, updated=impact.updated, removed=impact.removed,
                  affected=len(impact.affected), unchanged=len(impact.unchanged))
    if not impact.bounded:
        report["status"] = "IMPACT_LIMIT"
    return impact


def reuse_reviewed_claims(previous, current, impact, snapshot, *, prompt):
    """Bir önceki incelemeyi yalnız aynı nesneler ve aynı kanıt içeriğiyle taşır."""
    proof_query = """SELECT v.id,v.locator_json,v.excerpt_sha256,v.visibility_scope,v.derivation_method,f.relative_path,
                            f.content_sha256,f.parser_id,f.parser_version,s.source_key
                     FROM evidence v JOIN source_file f ON f.id=v.source_file_id
                     JOIN source_snapshot_item s ON s.id=f.source_snapshot_item_id"""
    new_proofs = {}
    for identifier, *proof in current.execute(proof_query):
        key = tuple(proof)
        new_proofs[key] = None if key in new_proofs else identifier
    new_ref = {identifier: new_proofs.get(tuple(proof)) for identifier, *proof in previous.execute(proof_query)}
    candidates = previous.execute(
        """SELECT e.kind,e.display_name,e.visibility_scope,e.verification_status,e.properties_json,
                  c.title,c.body,c.context_prefix,c.content_hash,p.required_scopes_json,
                  (SELECT min(l.claim_kind) FROM entity_evidence l WHERE l.entity_id=e.id)
           FROM entity e JOIN chunk c ON c.entity_id=e.id JOIN visibility_policy p ON p.id=e.visibility_scope
           WHERE json_extract(e.properties_json,'$.analysis.review_decision')='SUPPORTED'
             AND json_extract(e.properties_json,'$.analysis.role')='analysis'
             AND json_extract(e.properties_json,'$.analysis.prompt_version')=?
           ORDER BY e.id,c.id""", (prompt,),
    )
    reused = 0
    for kind, display, scope, status, data, title, body, prefix, checksum, policy, claim_kind in candidates:
        metadata = parse_json(data)["analysis"]
        anchor, target = metadata["anchor_id"], metadata["target_id"]
        if anchor not in impact.unchanged or target is not None and target not in impact.unchanged:
            continue
        refs = metadata["evidence"]
        if not claim_kind or not refs or any(not new_ref.get(ref["id"]) for ref in refs):
            continue
        evidence = [ref | {"id": new_ref[ref["id"]]} for ref in refs]
        proofs = sorted({item["id"] for item in evidence})
        source_file, qualified = current.execute("SELECT source_file_id,qualified_name FROM entity WHERE id=?", (anchor,)).fetchone()
        record = identity("analysis-record-v1", anchor, kind, target, metadata["relation_kind"], body, scope, proofs)
        anchor_label = qualified[:120] + " · " if safe_analysis_text(qualified) else ""
        label = anchor_label + display[:100] + " · " + record[:24]
        embedded = metadata | {"snapshot": snapshot, "review_snapshot": metadata.get("review_snapshot", metadata["snapshot"]),
                               "evidence": evidence, "claim_id": identity(snapshot, record, metadata["claim_id"])}
        current.execute("INSERT OR IGNORE INTO visibility_policy VALUES (?,?)", (scope, policy))
        inserted = current.execute("INSERT OR IGNORE INTO entity VALUES (?,?,?,?,?,?,?,?,?)",
                                   (record, source_file, scope, kind, label, label, display,
                                    canonical({"analysis": embedded}), status)).rowcount
        if inserted:
            current.executemany("INSERT INTO entity_evidence VALUES (?,?,?)",
                                ((record, proof, claim_kind) for proof in proofs))
            chunk = current.execute(
                "INSERT INTO chunk(entity_id,visibility_scope,chunk_key,title,body,context_prefix,content_hash,"
                "verification_status) VALUES (?,?,?,?,?,?,?,?)",
                (record, scope, identity(record, "analysis"), title, body, prefix, checksum, status),
            ).lastrowid
            current.executemany("INSERT INTO chunk_evidence VALUES (?,?)", ((chunk, proof) for proof in proofs))
            reused += 1
    return reused
