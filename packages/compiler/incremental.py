"""Değişmez kaynak ve paket kayıtlarını karşılaştırır."""
from collections import defaultdict, deque
from dataclasses import dataclass
from io import BytesIO
from pathlib import PurePosixPath
from xml.etree.ElementTree import ParseError

from defusedxml.common import DefusedXmlException
from packages.compiler import adapters, odi
from packages.compiler.model import identity


IMPACT_LIMIT = 2048
PROPAGATING = frozenset({
    "depends_on", "implements", "calls", "invokes", "routes_to", "reads_physical", "writes_physical",
    "reads", "writes", "transforms_to", "joins", "joins_column", "maps_to", "consumes_api", "used_in_condition",
})
PARENT = frozenset({"contains", "declares"})


def _file_value(file):
    return identity(file.sha256, file.status, file.text)


def _odi_inventory(files):
    result = {}
    for file in files:
        if file.text is None:
            raise ValueError("INCREMENTAL_ODI_INPUT_INCOMPLETE")
        profile, records, duplicates = odi._collect(BytesIO(file.text.encode()))
        if duplicates:
            raise ValueError("INCREMENTAL_ODI_IDENTITY_AMBIGUOUS")
        for key, fields in records.items():
            native = (file.path, profile, *key)
            result[native] = identity(fields)
    return result


def _document_inventory(files):
    result = {}
    for file in files:
        suffix = PurePosixPath(file.path).suffix.casefold()
        if suffix not in {".md", ".txt"} or file.text is None:
            continue
        lines = file.text.splitlines()
        sections = adapters.text_sections(file.text, file.path, suffix == ".md")
        for entity in sections.entities:
            place = entity.proof.locator
            result[entity.name] = identity(lines[place["line_start"] - 1:place["line_end"]])
    return result


def _item_changes(before, after, complete):
    keys = before.keys() & after.keys()
    changed = sum(before[key] != after[key] for key in keys)
    return dict(added=len(after.keys() - before.keys()), updated=changed,
                removed=len(before.keys() - after.keys()) if complete else 0, unchanged=len(keys) - changed)


def resource_changes(previous, current, *, kind, complete=True):
    before = {file.path: _file_value(file) for file in previous}
    after = {file.path: _file_value(file) for file in current}
    removed, added = before.keys() - after.keys(), after.keys() - before.keys()
    old_groups, new_groups = defaultdict(list), defaultdict(list)
    for path in removed:
        old_groups[before[path]].append(path)
    for path in added:
        new_groups[after[path]].append(path)
    moved = sum(len(old_groups[key]) == len(new_groups[key]) == 1
                for key in old_groups.keys() & new_groups.keys()) if complete else 0
    shared = before.keys() & after.keys()
    updated = sum(before[path] != after[path] for path in shared)
    result = dict(added=len(added) - moved, updated=updated, removed=len(removed) - moved if complete else 0,
                  renamed=moved, unchanged=len(shared) - updated, unknown=0 if complete else len(removed))
    if kind == "odi_export" and (added or removed or updated):
        try:
            native_before, native_after = _odi_inventory(previous), _odi_inventory(current)
        except (ValueError, ParseError, DefusedXmlException):
            result["native_status"] = "UNKNOWN"
        else:
            result["native_status"] = "VERIFIED" if complete else "PARTIAL"
            result["native"] = _item_changes(native_before, native_after, complete)
    elif kind in {"document", "git", "local_folder"} and (added or removed or updated):
        documents_before, documents_after = _document_inventory(previous), _document_inventory(current)
        if documents_before or documents_after:
            result["sections"] = _item_changes(documents_before, documents_after, complete)
    return result


def _entities(database):
    query = """SELECT e.id,e.kind,e.qualified_name,e.display_name,e.visibility_scope,e.properties_json,
                      e.verification_status,v.locator_json,v.excerpt_sha256,v.visibility_scope,f.content_sha256,s.kind
               FROM entity e JOIN source_file ef ON ef.id=e.source_file_id
               JOIN source_snapshot_item s ON s.id=ef.source_snapshot_item_id
               LEFT JOIN entity_evidence l ON l.entity_id=e.id
               LEFT JOIN evidence v ON v.id=l.evidence_id LEFT JOIN source_file f ON f.id=v.source_file_id
               WHERE json_type(e.properties_json,'$.analysis') IS NULL ORDER BY e.id,l.claim_kind,v.locator_json,v.excerpt_sha256"""
    rows = defaultdict(list)
    for identifier, *fields in database.execute(query):
        # ODI aynı XML'de birçok bağımsız nesne taşır. Diğer kaynaklarda değişen
        # dosya içeriği, kısmi kanıt penceresi aynı kalsa bile yeniden değerlendirilir.
        if fields[-1] == "odi_export":
            fields[-2] = None
        rows[identifier].append(fields)
    return {key: identity(entries) for key, entries in rows.items()}


def _edges(database):
    query = """SELECT r.from_entity_id,r.to_entity_id,r.kind,r.derivation_method,r.visibility_scope,
                      r.verification_status,v.locator_json,v.excerpt_sha256,v.visibility_scope
               FROM relation r LEFT JOIN relation_evidence l ON l.relation_id=r.id
               LEFT JOIN evidence v ON v.id=l.evidence_id
               ORDER BY r.from_entity_id,r.to_entity_id,r.kind,r.derivation_method,v.locator_json,v.excerpt_sha256"""
    by_edge = defaultdict(list)
    for origin, target, kind, method, *fields in database.execute(query):
        by_edge[origin, target, kind, method].append(fields)
    return {key: identity(entries) for key, entries in by_edge.items()}


@dataclass(frozen=True)
class Impact:
    affected: frozenset[str]
    unchanged: frozenset[str]
    added: int
    updated: int
    removed: int
    bounded: bool


def graph_impact(previous, current, *, limit=IMPACT_LIMIT):
    before, after = _entities(previous), _entities(current)
    old_edges, new_edges = _edges(previous), _edges(current)
    shared = before.keys() & after.keys()
    added, removed = after.keys() - before.keys(), before.keys() - after.keys()
    updated = {key for key in shared if before[key] != after[key]}
    seeds = added | removed | updated
    for edge in old_edges.keys() | new_edges.keys():
        if old_edges.get(edge) != new_edges.get(edge):
            seeds.update(edge[:2])
    dependents = defaultdict(set)
    for origin, target, kind, _ in old_edges.keys() | new_edges.keys():
        if kind in PROPAGATING:
            dependents[target].add(origin)
            if kind in {"writes", "writes_physical", "transforms_to", "maps_to"}:
                dependents[origin].add(target)
        elif kind in PARENT:
            dependents[target].add(origin)
            if origin in seeds:
                dependents[origin].add(target)
    reached = set(seeds)
    queue = deque(sorted(seeds))
    while queue and len(reached) <= limit:
        fresh = dependents[queue.popleft()] - reached
        reached.update(fresh)
        queue.extend(sorted(fresh))
    bounded = len(reached) <= limit
    affected = frozenset(reached & after.keys())
    return Impact(affected, frozenset(shared - reached), len(added), len(updated), len(removed), bounded)
