"""Dondurulmuş kaynak envanterinden kanıta bağlı analiz işlerini çıkarır."""

import re
from bisect import bisect_right
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath
from threading import Lock

from packages.compiler.ingest import SIGNATURE, digest, file_status
from packages.compiler.model import canonical, identity
from packages.contracts import parse_json
from packages.knowledge.privacy import PERSONAL_VALUE


VERSION = "evidence-plan-v2"
BATCH_BYTES = 96 * 1024
CONTEXT_BYTES = 16 * 1024
EXCERPT_BYTES = 1050
MAX_BATCH_UNITS = 6
MIN_CODE_CONTEXT = 4608
MAX_CODE_LINES = 64
STRUCTURAL_ONLY = {"technology_manifest"}
ORACLE_DECLARATIONS = {"index", "sequence", "oracle_supplemental_log_group"}
ORACLE_METADATA = ORACLE_DECLARATIONS | {"table", "column", "constraint", "database", "schema", "synonym"}
ODI_METADATA = {
    "odi_agent", "odi_logical_agent", "odi_agent_binding", "odi_connection", "odi_context", "odi_logical_schema",
    "odi_physical_schema", "odi_schema_binding", "odi_model", "odi_datastore", "odi_physical_datastore",
    "odi_column", "odi_physical_column", "odi_step", "odi_task", "odi_procedure_step",
}
ORACLE_SCHEMA = re.compile(r'^("(?:[^"]|"")*"|[A-Za-z][A-Za-z0-9_$#]*)\.')
CONTAINMENT = {"contains", "declares"}
STRUCTURAL_PROOFS = {"PARSER", "REFERENCE", "MANUAL"}
CODE_SUFFIXES = {".java", ".js", ".jsx", ".ts", ".tsx", ".sql", ".ddl", ".pks", ".pkb", ".py"}
SQL_SUFFIXES = {".sql", ".ddl", ".pks", ".pkb"}
STRINGS = r"""(?P<string>"(?:[^"\\]|\\[\s\S])*?(?:"|\Z)|'(?:[^'\\]|\\[\s\S])*?(?:'|\Z))"""
CODE_TOKENS = re.compile(
    r"(?P<comment>/\*[\s\S]*?(?:\*/|\Z)|//[^\r\n]*)|"
    r"(?P<multiline>\x60(?:[^\x60\\]|\\[\s\S])*(?:\x60|\Z)|\"\"\"[\s\S]*?(?:\"\"\"|\Z))|" + STRINGS
)
SQL_TOKENS = re.compile(r"(?P<comment>/\*[\s\S]*?(?:\*/|\Z)|--[^\r\n]*)|" + STRINGS)
SQL_INTEGER_PREDICATE = re.compile(
    r'(?P<column>"[A-Za-z_][A-Za-z0-9_$#]{0,127}"|[A-Za-z_][A-Za-z0-9_$#]{0,127})'
    r'\s*(?P<operator><=|>=|<>|!=|=|>|<)\s*(?P<value>-?\d{1,8})(?![\w.])'
)
SQL_COLUMN_PART = r'(?:"[^"]+"|[A-Za-z_][A-Za-z0-9_$#]*)'
SQL_COLUMN_REFERENCE = rf'{SQL_COLUMN_PART}(?:\s*\.\s*{SQL_COLUMN_PART}){{0,2}}'
SIMPLE_COLUMN_JOIN = re.compile(rf'\s*{SQL_COLUMN_REFERENCE}\s*=\s*{SQL_COLUMN_REFERENCE}\s*')
PYTHON_TOKENS = re.compile(
    r"(?P<comment>#[^\r\n]*)|(?P<multiline>'''[\s\S]*?(?:'''|\Z)|\"\"\"[\s\S]*?(?:\"\"\"|\Z))|" + STRINGS
)
PYTHON_REGION = re.compile(r"\s*(?:async\s+def|def|class)\s+\w+")
ROUTE_SEGMENT = r"[A-Za-z_{][-A-Za-z0-9_{}]{0,23}"
ROUTE_LITERAL = re.compile(rf"/(?:{ROUTE_SEGMENT}(?:/{ROUTE_SEGMENT}){{0,7}}/?)?")
ROUTE_POSITION = re.compile(
    r"(?:\bfetch|\b(?:axios|app|router)\.(?:get|post|put|patch|delete)|@(?:[A-Za-z]+Mapping))"
    r"\s*\(\s*(?:value\s*=\s*)?$", re.I,
)
ROUTE_SENSITIVE = re.compile(r"(?i)(?:secret|passwd|password|bearer|token|api[_-]?key|credential|session)")
STATE_POSITION = re.compile(r"\b(?:\w+[_\.]?)?(?:status|state|stage|durum|active|enabled|valid|flag)\s*(?:==?=?|<>|!=|IN\s*\(|\.equals\()\s*$", re.I)
SAFE_STATES = {"A", "I", "Y", "N", "E", "H", "0", "1", "ACTIVE", "INACTIVE", "ENABLED", "DISABLED", "OPEN", "CLOSED",
               "PENDING", "APPROVED", "REJECTED", "VALID", "INVALID", "READY", "NEW", "COMPLETE", "CANCELLED", "TRUE", "FALSE"}


@dataclass(frozen=True)
class _File:
    source: str
    path: str
    checksum: str
    scopes: frozenset
    allowed: bool
    parser: str
    status: str


@dataclass(frozen=True)
class _Entity:
    file: _File
    kind: str
    label: str
    qualified_name: str
    scopes: frozenset


def _bytes(value):
    return len(canonical(value).encode("utf-8"))


def _wire_value(value):
    # Model girdisi gateway'e JSON mesajındaki bir metin olarak taşınır.
    return _bytes(canonical(value)) - 2


def _proof_cost(record):
    visible = {key: record[key] for key in ("path", "locator", "excerpt")}
    return 24 + _wire_value(visible)


def _fragments(excerpt):
    start = end = size = 0
    segment = []
    for character in excerpt:
        encoded = len(character.encode("utf-8"))
        cost = 2 if character in '\\\"\b\t\n\f\r' else 6 if ord(character) < 32 else encoded
        if size + cost > EXCERPT_BYTES:
            yield "".join(segment), start, end
            segment, start, size = [], end, 0
        segment.append(character)
        end += encoded
        size += cost
    if segment:
        yield "".join(segment), start, end


def _summary(key, state, reason, component=None, kind=None, content_hash=None):
    return {
        "key": key, "component": component, "kind": kind, "source_hash": content_hash,
        "selected": state == "PLANNED", "status": state, "reason": reason, "coverage": [],
        "files": Counter(), "ingest_exclusions": Counter(), "parsers": Counter(),
        "objects": 0, "planned_objects": 0, "objects_by_kind": Counter(), "exclusions": Counter(),
        "excluded_objects": [],
        "units": 0, "batches": 0, "relations": 0, "planned_relations": 0, "deterministic_relations": 0,
        "model_visible": False, "model_files": Counter(), "model_objects_by_kind": Counter(),
    }


def _inventory(database, expected_sources, allowed, input_sources):
    registered = {row[0]: _summary(row[0], "PLANNED", None, *row[1:]) for row in database.execute(
        "SELECT source_key,component_id,kind,content_sha256 FROM source_snapshot_item ORDER BY source_key"
    )}
    for key in expected_sources:
        if key not in registered:
            missing = isinstance(expected_sources, Mapping) and expected_sources[key] in {"NOT_PROVIDED", "BLOCKED"}
            registered[key] = (_summary(key, "BLOCKED", "SOURCE_NOT_PROVIDED") if missing else
                               _summary(key, "OUT_OF_SCOPE", "SOURCE_NOT_SELECTED"))
    frozen = {(source.key, item.path): item for source in input_sources for item in source.files}
    policies = {identifier: frozenset(parse_json(value)) for identifier, value in database.execute(
        "SELECT id,required_scopes_json FROM visibility_policy"
    )}
    files = {}
    for identifier, key, path, checksum, scope, parser, status in database.execute(
        "SELECT f.id,s.source_key,f.relative_path,f.content_sha256,f.visibility_scope,f.parser_id,f.parse_status "
        "FROM source_file f JOIN source_snapshot_item s ON s.id=f.source_snapshot_item_id ORDER BY f.id"
    ):
        report = registered[key]
        report["files"][status] += 1
        permitted = policies[scope] <= allowed
        raw = frozen.get((key, path))
        ingest_status = raw.status if raw and raw.sha256 == checksum and raw.status != "ACCEPTED" else file_status(path)
        if not permitted:
            report["ingest_exclusions"]["SCOPE_DISALLOWED"] += 1
        elif ingest_status:
            report["ingest_exclusions"][ingest_status] += 1
        elif status in {"FAILED", "UNSUPPORTED"}:
            report["ingest_exclusions"]["PARSE_FAILED" if status == "FAILED" else "ADAPTER_UNAVAILABLE"] += 1
        if permitted and not ingest_status:
            report["model_visible"] = True
            report["model_files"][status] += 1
            if parser != "none":
                report["parsers"][parser] += 1
        files[identifier] = _File(key, path, checksum, policies[scope], permitted and not ingest_status, parser, status)
    for key, scope, capability, status, inspected, unresolved, reason in database.execute(
        "SELECT s.source_key,c.visibility_scope,c.capability,c.status,c.inspected_count,c.unresolved_count,c.reason_code "
        "FROM coverage c JOIN source_snapshot_item s ON s.id=c.source_snapshot_item_id "
        "ORDER BY s.source_key,c.capability,c.id"
    ):
        if policies[scope] <= allowed:
            registered[key]["coverage"].append(dict(capability=capability, status=status, inspected=inspected,
                                                     unresolved=unresolved, reason=reason))
    return registered, files, policies


def _evidence(database, files, policies, allowed):
    available, rejected = {}, {}
    for identifier, file_id, scope, location, excerpt, checksum, method in database.execute(
        "SELECT id,source_file_id,visibility_scope,locator_json,excerpt,excerpt_sha256,derivation_method "
        "FROM evidence ORDER BY id"
    ):
        item = files[file_id]
        scopes = item.scopes | policies[scope]
        if not item.allowed or not scopes <= allowed:
            rejected[identifier] = "SCOPE_OR_INGEST_EXCLUDED"
            continue
        if not excerpt or SIGNATURE.search(excerpt) or SIGNATURE.search(location) or SIGNATURE.search(item.path):
            rejected[identifier] = "EVIDENCE_REDACTED"
            continue
        if digest(excerpt.encode("utf-8")) != checksum:
            rejected[identifier] = "EVIDENCE_DIGEST_MISMATCH"
            continue
        locator = parse_json(location)
        if method not in STRUCTURAL_PROOFS or locator.get("path") != item.path:
            rejected[identifier] = "EVIDENCE_LOCATOR_UNBOUND"
            continue
        record = dict(path=item.path, locator=locator, source=item.source, source_hash=item.checksum,
                      scopes=sorted(scopes))
        if _bytes(record) > 1250:
            rejected[identifier] = "CONTEXT_METADATA_LIMIT"
            continue
        available[identifier] = record, excerpt
    return available, rejected


def _objects(database, reports, files, policies, allowed, proofs, rejected, specialist_kinds, group_oracle, semantic_only,
             skip_resolved_joins):
    definitions = defaultdict(list)
    for entity, evidence in database.execute(
        "SELECT DISTINCT entity_id,evidence_id FROM entity_evidence ORDER BY entity_id,evidence_id"
    ):
        definitions[entity].append(evidence)
    conditions = set()
    if semantic_only:
        inputs = defaultdict(set)
        for target, column, evidence in database.execute(
            "SELECT r.to_entity_id,r.from_entity_id,e.evidence_id "
            "FROM relation r JOIN relation_evidence e ON e.relation_id=r.id "
            "WHERE r.kind='used_in_condition' AND r.verification_status='VERIFIED'"
        ):
            if evidence in proofs and proofs[evidence][0]["locator"].get("field") == "ITxtSql":
                inputs[target, proofs[evidence][1]].add(column)
        conditions = {target for (target, expression), columns in inputs.items() if not (
            skip_resolved_joins and len(columns) == 2 and SIMPLE_COLUMN_JOIN.fullmatch(expression)
        )}
    all_entities, planned = {}, {}
    for identifier, file_id, scope, kind, label, name, state in database.execute(
        "SELECT id,source_file_id,visibility_scope,kind,display_name,qualified_name,verification_status "
        "FROM entity ORDER BY id"
    ):
        item = files[file_id]
        scopes = item.scopes | policies[scope]
        report = reports[item.source]
        report["objects"] += 1
        report["objects_by_kind"][kind] += 1
        entity = all_entities[identifier] = _Entity(item, kind, label, name, scopes)
        if item.allowed and scopes <= allowed and not SIGNATURE.search(kind):
            report["model_objects_by_kind"][kind] += 1
        linked = definitions.get(identifier, ())
        valid = [proof for proof in linked if proof in proofs and proofs[proof][0]["source_hash"] == item.checksum
                 and proofs[proof][0]["path"] == item.path and proofs[proof][0]["source"] == item.source]
        # Parser bildirimleri ve XML başvuruları katalogda kalır. Uzman girdisi çalıştırılabilir mantığa odaklanır.
        structural = semantic_only and (
            (item.parser.startswith("oracle-") and kind in ORACLE_METADATA)
            or (item.parser.startswith("odi-") and (kind in ODI_METADATA or kind == "odi_clause" and identifier not in conditions))
            or (report["kind"] == "ddl_export" and kind == "document_section"
                and PurePosixPath(item.path).name.casefold() == "readme.md" and len(item.path.split("/")) > 2)
        )
        if not item.allowed or not scopes <= allowed:
            reason = "SCOPE_OR_INGEST_EXCLUDED"
        elif kind in STRUCTURAL_ONLY or (
            group_oracle and kind in ORACLE_DECLARATIONS and kind not in specialist_kinds
            and state == "VERIFIED" and item.parser.startswith("oracle-") and item.status == "PARSED" and valid
        ):
            reason = "STRUCTURAL_ONLY"
        elif structural and kind not in specialist_kinds and state == "VERIFIED" and valid:
            reason = "STRUCTURAL_ONLY"
        elif state == "UNRESOLVED":
            reason = "BINDING_UNRESOLVED"
        elif SIGNATURE.search(label) or SIGNATURE.search(kind):
            reason = "EVIDENCE_REDACTED"
        elif not valid:
            reason = next((rejected[proof] for proof in linked if proof in rejected), "DEFINITION_EVIDENCE_MISSING")
        else:
            report["planned_objects"] += 1
            planned[identifier] = entity, valid
            if len(valid) < len(linked):
                report["exclusions"]["DEFINITION_EVIDENCE_PARTIAL"] += 1
            continue
        report["exclusions"][reason] += 1
        if item.allowed and scopes <= allowed:
            report["excluded_objects"].append(dict(id=identifier, reason=reason))
    return all_entities, planned


def _relations(database, reports, policies, allowed, proofs, entities, planned, semantic_only):
    support = defaultdict(list)
    for relation, evidence in database.execute(
        "SELECT relation_id,evidence_id FROM relation_evidence ORDER BY relation_id,evidence_id"
    ):
        support[relation].append(evidence)
    edges, parents, deterministic = defaultdict(list), defaultdict(set), []
    for identifier, origin, target, scope, kind, state, method in database.execute(
        "SELECT id,from_entity_id,to_entity_id,visibility_scope,kind,verification_status,derivation_method "
        "FROM relation ORDER BY from_entity_id,to_entity_id,kind,id"
    ):
        first, second = entities[origin], entities[target]
        report = reports[first.file.source]
        report["relations"] += 1
        scopes = policies[scope] | first.scopes | second.scopes
        valid = [proof for proof in support.get(identifier, ()) if proof in proofs]
        if not first.file.allowed or not second.file.allowed or not scopes <= allowed:
            reason = "RELATION_SCOPE_DISALLOWED"
        elif state == "UNRESOLVED":
            reason = "RELATION_BINDING_UNRESOLVED"
        elif method not in STRUCTURAL_PROOFS or SIGNATURE.search(kind) or not valid:
            reason = "RELATION_EVIDENCE_UNAVAILABLE"
        elif origin not in planned and target not in planned:
            reason = "RELATION_NO_ANALYZABLE_ENDPOINT"
        else:
            if (kind in CONTAINMENT and method == "PARSER" and origin in planned and target in planned
                and first.file == second.file and state == "VERIFIED"):
                # Bu bağ üst-alt grup yapısında temsil edilir. Kanıtı yerel dizinde tutulur.
                report["deterministic_relations"] += 1
                deterministic.append(dict(id=identifier, origin=origin, target=target, kind=kind,
                                          evidence_ids=valid, scopes=sorted(scopes)))
            else:
                anchor = origin if origin in planned else target
                edges[anchor].append((dict(origin=origin, target=target, kind=kind, state=state,
                                           scopes=sorted(scopes)), valid))
            report["planned_relations"] += 1
            if len(valid) < len(support[identifier]):
                report["exclusions"]["RELATION_EVIDENCE_PARTIAL"] += 1
            if first.file == second.file and origin in planned and target in planned:
                if (kind in CONTAINMENT or semantic_only and kind == "uses_condition") and state == "VERIFIED":
                    parents[target].add(origin)
                elif kind == "routes_to" and first.kind == "endpoint" and state == "VERIFIED":
                    parents[origin].add(target)
            continue
        report["exclusions"][reason] += 1
    return edges, parents, deterministic


def _groups(planned, parents, specialist_kinds):
    roots, groups = {}, defaultdict(list)
    for identifier in sorted(planned):
        path, trail = [], set()
        node = identifier
        while node not in roots:
            if node in trail:
                node = min(path[path.index(node):])
                break
            path.append(node)
            trail.add(node)
            options = parents.get(node, ())
            if len(options) != 1 or planned[node][0].kind in specialist_kinds:
                break
            node = next(iter(options))
        root = roots.get(node, node)
        roots.update(dict.fromkeys(path, root))
        groups[root].append(identifier)
    return groups


def _evidence_order(pair):
    record, _ = pair
    locator = record["locator"]
    return (record["source"], record["path"], _int(locator.get("line_start")),
            _int(locator.get("sql_start")), canonical(locator))


def _int(value):
    return value if type(value) is int else 0


def _label(entity, *, qualified=False):
    raw = entity.qualified_name if qualified else entity.label
    value = entity.kind if SIGNATURE.search(raw) else "".join(char for char in raw if char.isprintable())
    return _safe_context(value).encode("utf-8")[:100].decode("utf-8", errors="ignore")


def _atoms(entity, definitions, relations, proofs):
    for proof in sorted(definitions, key=lambda item: (_evidence_order(proofs[item]), item)):
        record, excerpt = proofs[proof]
        for fragment, start, end in _fragments(excerpt):
            yield entity, proof, record | {"excerpt": fragment, "excerpt_byte_start": start, "excerpt_byte_end": end}, None
    for link, support in relations:
        for proof in sorted(support, key=lambda item: (_evidence_order(proofs[item]), item)):
            record, excerpt = proofs[proof]
            for fragment, start, end in _fragments(excerpt):
                yield entity, proof, record | {"excerpt": fragment, "excerpt_byte_start": start, "excerpt_byte_end": end}, link


def _empty_batch(source, component, module):
    return dict(id="0" * 64, component=component, source=source, module=module, units=[], evidence={}, links=[],
                entity_labels={}, context_scopes=[], estimated_context_bytes=196 + _wire_value([source, component]))


def _assign_atom(batch, unit, atom, scopes, labels, limit):
    entity, evidence, record, link = atom
    if evidence in batch["evidence"] and batch["evidence"][evidence] != record:
        return None
    units = batch["units"]
    continued = bool(units and units[-1]["id"] == unit["id"])
    if not continued and len(units) >= MAX_BATCH_UNITS:
        return None
    cost = batch["estimated_context_bytes"]
    if not continued:
        cost += 140 + _wire_value([unit["kind"], unit["label"]])
    if entity not in unit["entities"]:
        cost += 12
    if evidence not in unit["evidence_ids"]:
        cost += 12
    if evidence not in batch["evidence"]:
        cost += _proof_cost(record)
    unit = unit | {"entities": sorted(set(unit["entities"]) | {entity}),
                   "evidence_ids": sorted(set(unit["evidence_ids"]) | {evidence})}
    units = [*units[:-1], unit] if continued else [*units, unit]
    links = batch["links"]
    visible_nodes = {entity}
    if link is not None:
        visible_nodes.update((link["origin"], link["target"]))
        entry = link | {"evidence_ids": [evidence]}
        match = next((candidate for candidate in links if all(candidate[key] == value for key, value in link.items())), None)
        if match:
            links = [candidate if candidate is not match else
                     match | {"evidence_ids": sorted(set(match["evidence_ids"]) | {evidence})} for candidate in links]
            if evidence not in match["evidence_ids"]:
                cost += 12
        else:
            links = [*links, entry]
            cost += 128 + _wire_value([link["kind"], link["state"]])
    new_labels = {identifier: labels[identifier] for identifier in sorted(visible_nodes) if identifier not in batch["entity_labels"]}
    cost += sum(20 + _wire_value(name) for name in new_labels.values())
    if cost > limit:
        return None
    inherited = set(batch["context_scopes"]) | scopes | set(record["scopes"])
    if link is not None:
        inherited.update(link["scopes"])
    return batch | {"units": units, "evidence": batch["evidence"] | {evidence: record}, "links": links,
                    "entity_labels": batch["entity_labels"] | new_labels, "context_scopes": sorted(inherited),
                    "estimated_context_bytes": cost}


def _batches(snapshot, reports, planned, groups, edges, proofs, labels, limit, specialist_kinds, group_oracle):
    def emit(value):
        if _bytes(value) > BATCH_BYTES:
            raise ValueError("ANALYSIS_BATCH_STORAGE_LIMIT")
        reports[value["source"]]["batches"] += 1
        return value | {"id": identity(VERSION, snapshot, value)}

    def location(entity):
        module = entity.file.path.rpartition("/")[0]
        expert = entity.kind if entity.kind in specialist_kinds else ""
        if group_oracle and entity.file.parser.startswith("oracle-"):
            if schema := ORACLE_SCHEMA.match(entity.qualified_name):
                return entity.file.source, schema[1], expert, tuple(sorted(entity.scopes))
        return entity.file.source, module, expert, ()

    batch, module = None, None
    order = (lambda key: (location(planned[key][0]), planned[key][0].file.path, key)) if group_oracle else (
        lambda key: (planned[key][0].file.source, planned[key][0].file.path, key)
    )
    for root in sorted(groups, key=order):
        entity, _ = planned[root]
        source = entity.file.source
        scope_group = location(entity)
        if module != scope_group:
            if batch and batch["units"]:
                yield emit(batch)
            batch, module = _empty_batch(source, reports[source]["component"], scope_group[1]), scope_group
        members = sorted(groups[root], key=lambda key: (
            key != root, min(_evidence_order(proofs[item]) for item in planned[key][1]), key
        ))
        part = 1
        group = identity(VERSION, snapshot, root)
        unit = dict(id=identity(group, part), group_id=group, part=part, kind=entity.kind, label=_label(entity),
                    entities=[], evidence_ids=[], state="PENDING")
        for member in members:
            scopes = entity.scopes | planned[member][0].scopes
            for atom in _atoms(member, planned[member][1], edges.get(member, ()), proofs):
                candidate = _assign_atom(batch, unit, atom, scopes, labels, limit)
                if candidate is None:
                    if batch["units"]:
                        yield emit(batch)
                    if unit["entities"]:
                        part += 1
                        reports[source]["units"] += 1
                        unit = unit | {"id": identity(group, part), "part": part, "entities": [], "evidence_ids": []}
                    batch = _empty_batch(source, reports[source]["component"], scope_group[1])
                    candidate = _assign_atom(batch, unit, atom, scopes, labels, limit)
                    if candidate is None:
                        raise ValueError("ANALYSIS_ATOMIC_CONTEXT_LIMIT")
                batch, unit = candidate, candidate["units"][-1]
        reports[source]["units"] += 1
    if batch and batch["units"]:
        yield emit(batch)


def build_plan(database, snapshot, expected_sources, allowed_scopes, *, sources=(), context_limit=CONTEXT_BYTES,
               specialist_kinds=(), included=None, group_oracle=False, semantic_only=False, skip_resolved_joins=False):
    """Beklenen kaynaklar küme veya açık eksiklik durumu içeren bir haritadır."""
    project, persisted_snapshot = database.execute(
        "SELECT project_id,snapshot_id FROM package_metadata WHERE singleton=1"
    ).fetchone() or (None, None)
    if not project or snapshot != persisted_snapshot:
        raise ValueError("ANALYSIS_SNAPSHOT_MISMATCH")
    if not 4096 <= context_limit <= CONTEXT_BYTES:
        raise ValueError("ANALYSIS_CONTEXT_LIMIT_INVALID")
    allowed = frozenset(allowed_scopes)
    reports, files, policies = _inventory(database, expected_sources, allowed, sources)
    proofs, rejected = _evidence(database, files, policies, allowed)
    entities, planned = _objects(database, reports, files, policies, allowed, proofs, rejected, specialist_kinds, group_oracle,
                                 semantic_only, skip_resolved_joins)
    if included is not None:
        planned = {key: value for key, value in planned.items() if key in included}
        affected_sources = Counter(entity.file.source for entity, _ in planned.values())
        for key, report in reports.items():
            if report["planned_objects"] > 0 and not affected_sources[key]:
                report.update(status="OUT_OF_SCOPE", reason="INCREMENTAL_UNAFFECTED", model_visible=False)
            report["planned_objects"] = affected_sources[key]
    edges, parents, deterministic = _relations(database, reports, policies, allowed, proofs, entities, planned, semantic_only)
    groups = _groups(planned, parents, specialist_kinds)
    evidence_limit = context_limit - min(context_limit // 3, MIN_CODE_CONTEXT)
    labels = {identifier: _label(entity, qualified=True) for identifier, entity in entities.items() if entity.scopes <= allowed}
    batches = list(_batches(snapshot, reports, planned, groups, edges, proofs, labels, evidence_limit, specialist_kinds, group_oracle))
    summaries = [reports[key] for key in sorted(reports)]
    exclusions, ingest_exclusions = Counter(), Counter()
    for report in summaries:
        exclusions.update(report["exclusions"])
        ingest_exclusions.update(report["ingest_exclusions"])
        if report["selected"] and not report["batches"] and report["reason"] != "INCREMENTAL_UNAFFECTED":
            if group_oracle and report["objects"] and report["objects"] == report["exclusions"]["STRUCTURAL_ONLY"]:
                report.update(status="SUPPORTED", reason="STRUCTURAL_ONLY")
            else:
                report["status"] = "BLOCKED"
                report["reason"] = "NO_ELIGIBLE_OBJECTS" if report["files"] else "SOURCE_NOT_PROVIDED"
    totals = {key: sum(report[key] for report in summaries) for key in
              ("objects", "planned_objects", "units", "batches", "relations", "planned_relations")}
    totals.update(sources=len(summaries), selected_sources=sum(source["selected"] for source in summaries),
                  logical_units=len(groups), deterministic_objects=exclusions["STRUCTURAL_ONLY"],
                  deterministic_relations=len(deterministic), exclusions=dict(exclusions), ingest_exclusions=dict(ingest_exclusions))
    identifier = identity(VERSION, project, snapshot, sorted(allowed), context_limit, summaries,
                          [batch["id"] for batch in batches], deterministic)
    return dict(id=identifier, project=project, snapshot=snapshot, sources=summaries, totals=totals, batches=batches,
                context_limit=context_limit, deterministic_relations=deterministic)


def _mask_token(match):
    value = match[0]
    if match.lastgroup == "string" and len(value) >= 2 and value[0] == value[-1]:
        literal = value[1:-1]
        preceding = match.string[max(0, match.start() - 96):match.start()]
        if (literal in SAFE_STATES and STATE_POSITION.search(preceding) or ROUTE_POSITION.search(preceding)
            and ROUTE_LITERAL.fullmatch(literal) and not ROUTE_SENSITIVE.search(literal) and not SIGNATURE.search(literal)):
            return value
    # Konum doğrulamasında özgün satır numaraları kullanılır.
    marker = "" if match.lastgroup == "comment" else '"[metin]"'
    return marker + "\n" * match[0].count("\n")


def _safe_context(value):
    if isinstance(value, str):
        return PERSONAL_VALUE.sub("[değer]", value)
    if isinstance(value, list):
        return [_safe_context(item) for item in value]
    if isinstance(value, dict):
        return {key: _safe_context(item) for key, item in value.items()}
    return value


def _code_context_order(batch, preferred):
    evidence = batch["evidence"]

    def rank(key):
        proof = evidence[key]
        locator = proof["locator"]
        return (key not in preferred, "sql_start" not in locator, locator.get("clause") != "where",
                _evidence_order((proof, None)), key)

    chosen, windows = set(), set()
    ordered = sorted(evidence, key=rank)
    for key in ordered:
        if key in preferred:
            chosen.add(key)
            yield key
    for unit in batch["units"]:
        for key in sorted(unit["evidence_ids"], key=rank):
            if key in chosen:
                continue
            proof = evidence[key]
            window = proof["source"], proof["path"], proof["locator"].get("line_start"), proof["locator"].get("line_end")
            if window not in windows and window[2]:
                windows.add(window)
                chosen.add(key)
                yield key
                break
    yield from (key for key in ordered if key not in chosen)


class SourceContext:
    """İstek anında doğrulanan sınırlı kod bağlamı. Plan ve checkpoint içeriğine eklenmez."""

    def __init__(self, sources, *, context_limit=CONTEXT_BYTES):
        self.files = {(source.key, item.path): item for source in sources for item in source.files
                      if item.status == "ACCEPTED" and item.text is not None
                      and PurePosixPath(item.path).suffix.lower() in CODE_SUFFIXES}
        self.context_limit = context_limit
        self.lines = {}
        self.lines_lock = Lock()

    def _source_lines(self, proof):
        key = proof["source"], proof["path"]
        item = self.files.get(key)
        if item is None:
            return (), (), "SOURCE_CODE_UNAVAILABLE"
        if item.sha256 != proof["source_hash"]:
            return (), (), "SOURCE_HASH_MISMATCH"
        with self.lines_lock:
            cached = self.lines.get(key)
        if cached is not None:
            return cached
        suffix = PurePosixPath(item.path).suffix.lower()
        body = item.text.encode("utf-8")
        if item.sha256 not in {digest(body), digest(b"\xef\xbb\xbf" + body)}:
            result = (), (), "SOURCE_HASH_MISMATCH"
        elif SIGNATURE.search(item.text) or (suffix in SQL_SUFFIXES and re.search(r"(?i)\bN?Q'", item.text)):
            result = (), (), "SOURCE_REDACTED"
        else:
            tokens = (SQL_TOKENS if suffix in SQL_SUFFIXES else
                      PYTHON_TOKENS if suffix == ".py" else CODE_TOKENS)
            masked = tokens.sub(_mask_token, item.text)
            breaks = tuple(match.start() for match in re.finditer("\n", item.text))
            result = tuple(_safe_context(line) for line in masked.splitlines()), breaks, None
        with self.lines_lock:
            if key not in self.lines and len(self.lines) >= 16:
                self.lines.pop(next(iter(self.lines)))
            self.lines[key] = result
        return result

    def _window(self, proof, limit, *, exact_sql=False, exact_predicates=False):
        start = _int(proof["locator"].get("line_start"))
        end = _int(proof["locator"].get("line_end"))
        if not start:
            return {}, "LINE_LOCATOR_UNAVAILABLE"
        lines, breaks, issue = self._source_lines(proof)
        if issue:
            return {}, issue
        if not 1 <= start <= len(lines):
            return {}, "LINE_LOCATOR_UNAVAILABLE"
        locator = proof["locator"]
        if locator.get("context_kind") == "java_condition":
            return self._java_context_window(proof, limit, companion="consequence")
        if locator.get("context_kind") == "java_explicit_imports" and "use_start_byte" in locator:
            return self._java_context_window(proof, limit, companion="use")
        if exact_sql and (statement := self._sql_statement_window(proof, breaks, limit, exact_predicates=exact_predicates)):
            return statement, None
        line = lines[start - 1]
        truncated = False
        if end <= start and PurePosixPath(proof["path"]).suffix.lower() == ".py" and PYTHON_REGION.match(line):
            indent = len(line) - len(line.lstrip())
            for end, candidate in enumerate(lines[start:start + MAX_CODE_LINES], start):
                if candidate.strip() and len(candidate) - len(candidate.lstrip()) <= indent:
                    break
            else:
                end = min(start + MAX_CODE_LINES, len(lines))
                truncated = end < len(lines)
        last = min(len(lines), max(end, start), start + MAX_CODE_LINES - 1)
        code = "\n".join(lines[start - 1:last]).strip()
        first = start
        if _wire_value(code) > limit:
            locator = proof["locator"]
            offsets = [offset for key in ("column_reference", "source_column", "target_column", "source_table", "target_table")
                       if type(offset := locator.get(key)) is int]
            focus = min(last, max(start, 1 + bisect_right(breaks, offsets[0]))) if offsets else start
            first = max(start, focus - 2)
            last = first - 1
            cost = 0
            for fragment in lines[first - 1:min(len(lines), max(end, start), first + MAX_CODE_LINES - 1)]:
                additional = _wire_value(fragment) + 4
                if cost + additional > limit:
                    break
                cost += additional
                last += 1
            code = "\n".join(lines[first - 1:last]).strip()
        if code and _wire_value(code) <= limit and not SIGNATURE.search(code):
            snippet = dict(code=code, code_line_start=first, code_line_end=last)
            return snippet | {"code_status": "SOURCE_CODE_PARTIAL"} if truncated or last < end or first > start else snippet, None
        return {}, "SOURCE_CODE_LIMIT"

    def _java_context_window(self, proof, limit, *, companion):
        locator = proof["locator"]
        item = self.files[proof["source"], proof["path"]]
        raw = item.text.encode("utf-8")
        first, last = locator.get("start_byte"), locator.get("end_byte")
        start_line, end_line = locator.get("line_start"), locator.get("line_end")

        def line_at(offset):
            return 1 + raw.count(b"\n", 0, offset)

        if (type(first) is not int or type(last) is not int or not 0 <= first < last <= len(raw)
            or line_at(first) != start_line or line_at(last - 1) != end_line):
            return {}, "LINE_LOCATOR_UNAVAILABLE"

        def sanitized(start, end):
            snippet = raw[start:end].decode("utf-8")
            return _safe_context(CODE_TOKENS.sub(_mask_token, snippet)).strip()

        try:
            code = sanitized(first, last)
            context_start, context_end = locator.get(f"{companion}_start_byte"), locator.get(f"{companion}_end_byte")
            context_line, context_last = locator.get(f"{companion}_line_start"), locator.get(f"{companion}_line_end")
            partial = False
            if context_start is not None or context_end is not None:
                if (type(context_start) is not int or type(context_end) is not int
                    or not last <= context_start < context_end <= len(raw)
                    or line_at(context_start) != context_line or line_at(context_end - 1) != context_last):
                    return {}, "LINE_LOCATOR_UNAVAILABLE"
                additional = sanitized(context_start, context_end)
                if additional and _wire_value(code + "\n" + additional) <= limit:
                    code += "\n" + additional
                    end_line = context_last
                else:
                    partial = True
        except UnicodeDecodeError:
            return {}, "LINE_LOCATOR_UNAVAILABLE"
        if not code or _wire_value(code) > limit or SIGNATURE.search(code):
            return {}, "SOURCE_CODE_LIMIT"
        snippet = dict(code=code, code_line_start=start_line, code_line_end=end_line)
        return snippet | {"code_status": "SOURCE_CODE_PARTIAL"} if partial else snippet, None

    def _sql_statement_window(self, proof, breaks, limit, *, exact_predicates=False):
        if PurePosixPath(proof["path"]).suffix.lower() not in SQL_SUFFIXES:
            return None
        locator = proof["locator"]
        first, last = locator.get("sql_start"), locator.get("sql_end")
        if type(first) is not int or type(last) is not int:
            return None
        source = self.files[proof["source"], proof["path"]].text
        start_line, end_line = locator["line_start"], locator.get("line_end")
        if (not 0 <= first < last <= len(source) or 1 + bisect_right(breaks, first) != start_line
                or 1 + bisect_right(breaks, last - 1) != end_line):
            return None
        code = _safe_context(SQL_TOKENS.sub(_mask_token, source[first:last])).strip()
        if code and _wire_value(code) <= limit and not SIGNATURE.search(code):
            snippet = {"code": code, "code_line_start": start_line, "code_line_end": end_line}
            position = locator.get("column_reference")
            if (exact_predicates and locator.get("clause") == "where" and type(position) is int and first <= position < last
                and (match := SQL_INTEGER_PREDICATE.match(source, position, last))):
                predicate = match.groupdict()
                if not SIGNATURE.search(predicate["column"]) and _wire_value(snippet | {"predicate": predicate}) <= limit:
                    snippet["predicate"] = predicate
            return snippet
        return None

    def for_batch(self, batch, *, preferred_evidence=(), exact_sql=False, exact_predicates=False):
        request = batch | {"evidence": {key: proof | {field: _safe_context(proof[field]) for field in ("path", "locator", "excerpt")}
                                        for key, proof in batch["evidence"].items()}}
        estimated = batch.get("estimated_context_bytes")
        if estimated is None:
            estimated = sum(map(_proof_cost, batch["evidence"].values()))
        remaining = self.context_limit - estimated
        emitted = {}
        for identifier in _code_context_order(batch, set(preferred_evidence)):
            if remaining < 100:
                break
            proof = batch["evidence"][identifier]
            snippet, issue = self._window(proof, min(self.context_limit // 3, remaining - 100), exact_sql=exact_sql,
                                          exact_predicates=exact_predicates)
            addition = {"code_status": issue} if issue else snippet
            if snippet:
                key = proof["source"], proof["path"], snippet["code_line_start"], snippet["code_line_end"], snippet["code"]
                if key in emitted:
                    addition = {"code_from": emitted[key]}
                    if "predicate" in snippet:
                        addition["predicate"] = snippet["predicate"]
                else:
                    emitted[key] = identifier
            request["evidence"][identifier].update(addition)
            estimated_addition = addition | {"code_from": "E999"} if "code_from" in addition else addition
            remaining -= _wire_value(estimated_addition) + 4
        return request
