"""Dondurulmuş kaynak envanterinden kanıta bağlı analiz işlerini çıkarır."""

import re
from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import PurePosixPath

from packages.compiler.ingest import SIGNATURE, digest, file_status
from packages.compiler.model import canonical, identity
from packages.contracts import parse_json


VERSION = "evidence-plan-v1"
BATCH_BYTES = 3600
CONTEXT_BYTES = 4400
EXCERPT_BYTES = 1050
MAX_BATCH_LINKS = 4
STRUCTURAL_ONLY = {"technology_manifest"}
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
PYTHON_TOKENS = re.compile(
    r"(?P<comment>#[^\r\n]*)|(?P<multiline>'''[\s\S]*?(?:'''|\Z)|\"\"\"[\s\S]*?(?:\"\"\"|\Z))|" + STRINGS
)
PYTHON_REGION = re.compile(r"\s*(?:async\s+def|def|class)\s+\w+")
PERSONAL_VALUE = re.compile(
    r"(?i)(?:\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b|"
    r"\b\d{2,4}[-. ]\d{2,4}[-. ]\d{2,4}(?:[-. ]\d{2,4})?\b|\b\d{10,}\b)"
)


@dataclass(frozen=True)
class _File:
    source: str
    path: str
    checksum: str
    scopes: frozenset
    allowed: bool


@dataclass(frozen=True)
class _Entity:
    file: _File
    kind: str
    label: str
    scopes: frozenset


def _bytes(value):
    return len(canonical(value).encode("utf-8"))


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
        "units": 0, "batches": 0, "relations": 0, "planned_relations": 0,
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
        files[identifier] = _File(key, path, checksum, policies[scope], permitted and not ingest_status)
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


def _objects(database, reports, files, policies, allowed, proofs, rejected):
    definitions = defaultdict(list)
    for entity, evidence in database.execute(
        "SELECT DISTINCT entity_id,evidence_id FROM entity_evidence ORDER BY entity_id,evidence_id"
    ):
        definitions[entity].append(evidence)
    all_entities, planned = {}, {}
    for identifier, file_id, scope, kind, label, state in database.execute(
        "SELECT id,source_file_id,visibility_scope,kind,display_name,verification_status FROM entity ORDER BY id"
    ):
        item = files[file_id]
        scopes = item.scopes | policies[scope]
        report = reports[item.source]
        report["objects"] += 1
        report["objects_by_kind"][kind] += 1
        entity = all_entities[identifier] = _Entity(item, kind, label, scopes)
        if item.allowed and scopes <= allowed and not SIGNATURE.search(kind):
            report["model_objects_by_kind"][kind] += 1
        linked = definitions.get(identifier, ())
        valid = [proof for proof in linked if proof in proofs and proofs[proof][0]["source_hash"] == item.checksum
                 and proofs[proof][0]["path"] == item.path and proofs[proof][0]["source"] == item.source]
        if not item.allowed or not scopes <= allowed:
            reason = "SCOPE_OR_INGEST_EXCLUDED"
        elif kind in STRUCTURAL_ONLY:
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


def _relations(database, reports, policies, allowed, proofs, entities, planned):
    support = defaultdict(list)
    for relation, evidence in database.execute(
        "SELECT relation_id,evidence_id FROM relation_evidence ORDER BY relation_id,evidence_id"
    ):
        support[relation].append(evidence)
    edges, parents = defaultdict(list), defaultdict(set)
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
            anchor = origin if origin in planned else target
            edges[anchor].append((dict(origin=origin, target=target, kind=kind, state=state,
                                       scopes=sorted(scopes)), valid))
            report["planned_relations"] += 1
            if len(valid) < len(support[identifier]):
                report["exclusions"]["RELATION_EVIDENCE_PARTIAL"] += 1
            if first.file == second.file and origin in planned and target in planned:
                if kind in CONTAINMENT and state == "VERIFIED":
                    parents[target].add(origin)
                elif kind == "routes_to" and first.kind == "endpoint" and state == "VERIFIED":
                    parents[origin].add(target)
            continue
        report["exclusions"][reason] += 1
    return edges, parents


def _groups(planned, parents):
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
            if len(options) != 1:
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


def _label(entity):
    value = entity.kind if SIGNATURE.search(entity.label) else "".join(character for character in entity.label
                                                                      if character.isprintable())
    return value.encode("utf-8")[:100].decode("utf-8", errors="ignore")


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


def _empty_batch(source, component):
    return dict(id="0" * 64, component=component, source=source, units=[], evidence={}, links=[], context_scopes=[])


def _assign_atom(batch, unit, atom, scopes):
    entity, evidence, record, link = atom
    if evidence in batch["evidence"] and batch["evidence"][evidence] != record:
        return None
    unit = unit | {"entities": sorted(set(unit["entities"]) | {entity}),
                   "evidence_ids": sorted(set(unit["evidence_ids"]) | {evidence})}
    units = batch["units"]
    units = [*units[:-1], unit] if units and units[-1]["id"] == unit["id"] else [*units, unit]
    links = batch["links"]
    if link is not None:
        entry = link | {"evidence_ids": [evidence]}
        match = next((candidate for candidate in links if all(candidate[key] == value for key, value in link.items())), None)
        if match:
            links = [candidate if candidate is not match else
                     match | {"evidence_ids": sorted(set(match["evidence_ids"]) | {evidence})} for candidate in links]
        else:
            links = [*links, entry]
    inherited = set(batch["context_scopes"]) | scopes | set(record["scopes"])
    if link is not None:
        inherited.update(link["scopes"])
    candidate = batch | {"units": units, "evidence": batch["evidence"] | {evidence: record}, "links": links,
                         "context_scopes": sorted(inherited)}
    return candidate if len(links) <= MAX_BATCH_LINKS and _bytes(candidate) <= BATCH_BYTES else None


def _batches(snapshot, reports, planned, groups, edges, proofs):
    def emit(value):
        reports[value["source"]]["batches"] += 1
        return value | {"id": identity(VERSION, snapshot, value)}

    batch, module = None, None
    for root in sorted(groups, key=lambda key: (planned[key][0].file.source, planned[key][0].file.path, key)):
        entity, _ = planned[root]
        source = entity.file.source
        location = source, entity.file.path.rpartition("/")[0]
        if module != location:
            if batch and batch["units"]:
                yield emit(batch)
            batch, module = _empty_batch(source, reports[source]["component"]), location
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
                candidate = _assign_atom(batch, unit, atom, scopes)
                if candidate is None:
                    if batch["units"]:
                        yield emit(batch)
                    if unit["entities"]:
                        part += 1
                        reports[source]["units"] += 1
                        unit = unit | {"id": identity(group, part), "part": part, "entities": [], "evidence_ids": []}
                    batch = _empty_batch(source, reports[source]["component"])
                    candidate = _assign_atom(batch, unit, atom, scopes)
                    if candidate is None:
                        raise ValueError("ANALYSIS_ATOMIC_CONTEXT_LIMIT")
                batch, unit = candidate, candidate["units"][-1]
        reports[source]["units"] += 1
    if batch and batch["units"]:
        yield emit(batch)


def build_plan(database, snapshot, expected_sources, allowed_scopes, *, sources=()):
    """Beklenen kaynaklar küme veya açık eksiklik durumu içeren bir haritadır."""
    project, persisted_snapshot = database.execute(
        "SELECT project_id,snapshot_id FROM package_metadata WHERE singleton=1"
    ).fetchone() or (None, None)
    if not project or snapshot != persisted_snapshot:
        raise ValueError("ANALYSIS_SNAPSHOT_MISMATCH")
    allowed = frozenset(allowed_scopes)
    reports, files, policies = _inventory(database, expected_sources, allowed, sources)
    proofs, rejected = _evidence(database, files, policies, allowed)
    entities, planned = _objects(database, reports, files, policies, allowed, proofs, rejected)
    edges, parents = _relations(database, reports, policies, allowed, proofs, entities, planned)
    groups = _groups(planned, parents)
    batches = list(_batches(snapshot, reports, planned, groups, edges, proofs))
    summaries = [reports[key] for key in sorted(reports)]
    exclusions, ingest_exclusions = Counter(), Counter()
    for report in summaries:
        exclusions.update(report["exclusions"])
        ingest_exclusions.update(report["ingest_exclusions"])
        if report["selected"] and not report["batches"]:
            report["status"] = "BLOCKED"
            report["reason"] = "NO_ELIGIBLE_OBJECTS" if report["files"] else "SOURCE_NOT_PROVIDED"
    totals = {key: sum(report[key] for report in summaries) for key in
              ("objects", "planned_objects", "units", "batches", "relations", "planned_relations")}
    totals.update(sources=len(summaries), selected_sources=sum(source["selected"] for source in summaries),
                  logical_units=len(groups), exclusions=dict(exclusions), ingest_exclusions=dict(ingest_exclusions))
    identifier = identity(VERSION, project, snapshot, sorted(allowed), summaries, [batch["id"] for batch in batches])
    return dict(id=identifier, project=project, snapshot=snapshot, sources=summaries, totals=totals, batches=batches)


def _mask_token(match):
    # Konum doğrulamasında özgün satır numaraları kullanılır.
    marker = "" if match.lastgroup == "comment" else '"[metin]"'
    return marker + "\n" * match[0].count("\n")


class SourceContext:
    """İstek anında doğrulanan sınırlı kod bağlamı. Plan ve checkpoint içeriğine eklenmez."""

    def __init__(self, sources):
        self.files = {(source.key, item.path): item for source in sources for item in source.files
                      if item.status == "ACCEPTED" and item.text is not None
                      and PurePosixPath(item.path).suffix.lower() in CODE_SUFFIXES}
        self.lines = {}

    def _source_lines(self, proof):
        key = proof["source"], proof["path"]
        item = self.files.get(key)
        if item is None:
            return (), "SOURCE_CODE_UNAVAILABLE"
        if item.sha256 != proof["source_hash"]:
            return (), "SOURCE_HASH_MISMATCH"
        cached = self.lines.get(key)
        if cached is not None:
            return cached
        suffix = PurePosixPath(item.path).suffix.lower()
        body = item.text.encode("utf-8")
        if item.sha256 not in {digest(body), digest(b"\xef\xbb\xbf" + body)}:
            result = (), "SOURCE_HASH_MISMATCH"
        elif SIGNATURE.search(item.text) or (suffix in SQL_SUFFIXES and re.search(r"(?i)\bN?Q'", item.text)):
            result = (), "SOURCE_REDACTED"
        else:
            tokens = (SQL_TOKENS if suffix in SQL_SUFFIXES else
                      PYTHON_TOKENS if suffix == ".py" else CODE_TOKENS)
            masked = tokens.sub(_mask_token, item.text)
            result = tuple(PERSONAL_VALUE.sub("[değer]", line) for line in masked.splitlines()), None
        if len(self.lines) >= 16:
            self.lines.pop(next(iter(self.lines)))
        self.lines[key] = result
        return result

    def _window(self, proof):
        start = _int(proof["locator"].get("line_start"))
        end = _int(proof["locator"].get("line_end"))
        if not start:
            return {}, "LINE_LOCATOR_UNAVAILABLE"
        lines, issue = self._source_lines(proof)
        if issue:
            return {}, issue
        if not 1 <= start <= len(lines):
            return {}, "LINE_LOCATOR_UNAVAILABLE"
        line = lines[start - 1]
        truncated = False
        if not end and PurePosixPath(proof["path"]).suffix.lower() == ".py" and PYTHON_REGION.match(line):
            indent = len(line) - len(line.lstrip())
            for end, candidate in enumerate(lines[start:start + 8], start):
                if candidate.strip() and len(candidate) - len(candidate.lstrip()) <= indent:
                    break
            else:
                end = min(start + 8, len(lines))
                truncated = end < len(lines)
        last = min(len(lines), max(end, start), start + 8)
        while last >= start:
            code = "\n".join(lines[start - 1:last]).strip()
            if code and _bytes(code) <= 480 and not SIGNATURE.search(code):
                snippet = dict(code=code, code_line_start=start, code_line_end=last)
                return snippet | {"code_status": "SOURCE_CODE_PARTIAL"} if truncated or last < end else snippet, None
            last -= 1
        return {}, "SOURCE_CODE_LIMIT"

    def for_batch(self, batch):
        request = batch | {"evidence": dict(batch["evidence"])}
        for identifier, proof in sorted(batch["evidence"].items(), key=lambda entry: (
            not bool(entry[1]["locator"].get("sql_start")), _evidence_order((entry[1], None)), entry[0]
        )):
            snippet, issue = self._window(proof)
            if issue:
                request["evidence"][identifier] = proof | {"code_status": issue}
                if _bytes(request) > CONTEXT_BYTES:
                    request["evidence"][identifier] = proof
            else:
                request["evidence"][identifier] = proof | snippet
                if _bytes(request) > CONTEXT_BYTES:
                    request["evidence"][identifier] = proof | {"code_status": "CONTEXT_LIMIT"}
                    if _bytes(request) > CONTEXT_BYTES:
                        request["evidence"][identifier] = proof
        return request
