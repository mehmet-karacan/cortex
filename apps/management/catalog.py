"""Yönetimin yetkili aday ve etkin paket görünümleri."""

import sqlite3
from contextlib import ExitStack, closing

from packages.knowledge import connect_readonly, file_digest, open_package
from packages.knowledge.standalone import validate_file
from packages.knowledge.catalog import Catalog
from packages.knowledge.current import IDENTIFIER
from packages.contracts import parse_json


def candidate_catalog(workspace, project, record):
    package = record["package_id"]
    if not IDENTIFIER.fullmatch(package):
        raise ValueError("PACKAGE_IDENTIFIER_INVALID")
    directory = workspace / "packages" / package
    manifest_file = directory / "manifest.json"
    if directory.is_symlink() or directory.is_junction() or manifest_file.is_symlink():
        raise ValueError("RELEASE_PATH_INVALID")
    if manifest_file.is_file():
        if file_digest(manifest_file) != record["manifest_sha256"]:
            raise ValueError("RELEASE_HASH_MISMATCH")
        manifest, database = open_package(directory, project)
    else:
        path = directory / "knowledge.sqlite"
        if path.is_symlink() or file_digest(path) != record["manifest_sha256"]:
            raise ValueError("PACKAGE_HASH_MISMATCH")
        manifest = validate_file(path, project, check_integrity=False)
        database = connect_readonly(path, manifest, project)
    if manifest["package_id"] != package:
        database.close()
        raise ValueError("PACKAGE_METADATA_MISMATCH")
    return manifest, database


def _relation_graph(catalog, entity, direction, depth, source_allowed, preferred):
    graph = catalog.relations(entity, direction, depth, ("VERIFIED", "CANDIDATE"), None, 25, preferred=preferred)
    if graph is None:
        return dict(items=[], nodes=[], partial=False)
    nodes, links, _depth, partial = graph
    visible = {row["id"]: dict(id=row["id"], label=row["qualified_name"], kind=row["kind"]) for row in nodes}
    items = []
    for row in links:
        identifier = row["id"]
        origin, target = visible[row["from_entity_id"]], visible[row["to_entity_id"]]
        proofs = [item[0] for item in catalog.relation_evidence(identifier, limit=8)] if source_allowed else []
        items.append(dict(id=identifier, origin=origin["label"], target=target["label"],
                          origin_id=origin["id"], target_id=target["id"], kind=row["kind"],
                          verification_status=row["verification_status"], evidence_ids=proofs))
    return dict(items=items, nodes=list(visible.values()), partial=partial)


def _source_proof(row, oracle_sources):
    locator = parse_json(row["locator_json"])
    kind = {"ddl_export": "DDL Export", "odi_export": "ODI Export", "document": "Belge",
            "git": "Git Kaynağı"}.get(row["kind"], "Kaynak Dosyası")
    if row["source_key"] in oracle_sources:
        kind = "Oracle DDL Tanımı" if locator.get("ddl_excerpt") is True else "Oracle Metadata"
    return dict(evidence_id=row["id"], relative_path=row["relative_path"], excerpt=row["excerpt"][:2000], kind=kind,
                pdf_page=locator.get("pdf_page"), line_start=locator.get("line_start"), line_end=locator.get("line_end"),
                json_pointer=locator.get("json_pointer"), xml_class=locator.get("xml_class"), xml_field=locator.get("field"))


def read_catalog(package, user, state, *, query=None, identifiers=None, component=None, kinds=None, summary=False,
                 entity=None, direction="both", depth=1, offset=0, preferred=None, include_readiness=True):
    with closing(package[1]):
        catalog = Catalog(*package, user.scopes)
        with catalog.time_limit(10 if summary else 4):
            overview = dict(data_status=state, updated_at=package[0]["built_at"])
            oracle_sources = {item["source_key"]: item["oracle_metadata"] for item in package[0]["source_snapshot"]["items"]
                              if "oracle_metadata" in item}
            labels = {item["component_id"]: oracle_sources[item["source_key"]]["source_name"]
                      for item in package[0]["source_snapshot"]["items"]
                      if item["source_key"] in oracle_sources and "source_name" in oracle_sources[item["source_key"]]}
            if summary:
                inventory = catalog.inventory()
                for source in inventory["sources"]:
                    if source["source_key"] in oracle_sources:
                        source["kind"] = "oracle_metadata"
                        source["component_label"] = labels.get(source["component_id"], "Oracle Metadata")
                        metadata = oracle_sources[source["source_key"]]
                        if source["inspected_count"] is not None and "catalog:source.read" in user.scopes and "coverage" in metadata:
                            source["oracle_coverage"] = metadata["coverage"]
                scoped_labels = {row["component_id"]: labels[row["component_id"]]
                                 for row in inventory["kinds"] if row["component_id"] in labels}
                if scoped_labels:
                    overview["component_labels"] = scoped_labels
                return overview | inventory | ({"readiness": catalog.inventory_readiness()} if include_readiness else {})
            if entity is not None:
                return _relation_graph(catalog, entity, direction, depth, "catalog:source.read" in user.scopes, preferred)
            if identifiers is not None:
                records = [_source_proof(row, oracle_sources) for row in catalog.evidence(identifiers)]
                return overview | dict(items=records, next_cursor=None, available=True)
            components = [component] if component else None
            if query:
                rows, partial = catalog.contextual_search(query, kinds, components, limit=30, offset=offset)
            else:
                page = catalog.browse(components, kinds, limit=offset + 31)[offset:]
                rows, partial = page[:30], len(page) > 30
            records = []
            for row in rows:
                summary, summary_proofs = catalog.candidate_summary(row["id"])
                evidence = [item[0] for item in catalog.entity_evidence(row["id"], 8)] if "catalog:source.read" in user.scopes else []
                proofs = list(dict.fromkeys([*evidence, *summary_proofs]))[:8] if "catalog:source.read" in user.scopes else []
                records.append(dict(entity_id=row["id"], display_name=row["display_name"], kind=row["kind"],
                                    component_id=row["component_id"], qualified_name=row["qualified_name"],
                                    verification_status=row["verification_status"], evidence_ids=proofs, candidate_summary=summary))
                if row["component_id"] in labels:
                    records[-1]["component_label"] = labels[row["component_id"]]
            return overview | dict(items=records, next_cursor=str(offset + 30) if partial and offset < 300 else None,
                                   available=True, partial=partial)


def package_difference(workspace, project, current, baseline, user):
    if baseline is None:
        return {"available": False}
    with ExitStack() as stack:
        def visible(record):
            manifest, context = candidate_catalog(workspace, project, record)
            database = stack.enter_context(closing(context))
            catalog = Catalog(manifest, database, user.scopes)
            stack.enter_context(catalog.time_limit(8))
            return stack.enter_context(closing(catalog.entity_versions()))

        old, new = visible(baseline), visible(current)
        before, after = next(old, None), next(new, None)
        counts = {"added": 0, "updated": 0, "removed": 0}
        while before is not None or after is not None:
            if after is None or before is not None and before[0] < after[0]:
                counts["removed"] += 1
                before = next(old, None)
            elif before is None or after[0] < before[0]:
                counts["added"] += 1
                after = next(new, None)
            else:
                counts["updated"] += int(tuple(before) != tuple(after))
                before, after = next(old, None), next(new, None)
        return {"available": True, "baseline_at": baseline["created_at"], **counts}


PACKAGE_ERRORS = (ValueError, OSError, sqlite3.Error)
