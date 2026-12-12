"""Yönetimin yetkili aday ve etkin paket görünümleri."""

import sqlite3
from contextlib import closing

from packages.knowledge import file_digest, open_package
from packages.knowledge.catalog import Catalog
from packages.knowledge.current import IDENTIFIER


def candidate_catalog(workspace, project, record):
    package = record["package_id"]
    if not IDENTIFIER.fullmatch(package):
        raise ValueError("PACKAGE_IDENTIFIER_INVALID")
    directory = workspace / "packages" / package
    manifest_file = directory / "manifest.json"
    if directory.is_symlink() or directory.is_junction() or manifest_file.is_symlink():
        raise ValueError("RELEASE_PATH_INVALID")
    if file_digest(manifest_file) != record["manifest_sha256"]:
        raise ValueError("RELEASE_HASH_MISMATCH")
    manifest, database = open_package(directory, project)
    if manifest["package_id"] != package:
        database.close()
        raise ValueError("PACKAGE_METADATA_MISMATCH")
    return manifest, database


def read_catalog(package, user, state, *, query=None, identifiers=None, component=None, kind=None, summary=False,
                 entity=None):
    with closing(package[1]):
        catalog = Catalog(*package, user.scopes)
        with catalog.time_limit():
            overview = dict(data_status=state, updated_at=package[0]["built_at"])
            if summary:
                return overview | catalog.inventory()
            if entity is not None:
                graph = catalog.relations(entity, "both", 1, ("VERIFIED", "CANDIDATE"), None, 25)
                if graph is None:
                    return dict(items=[], partial=False)
                nodes, links, _depth, partial = graph
                names = {row["id"]: row["qualified_name"] for row in nodes if row is not None}
                return dict(items=[dict(id=row["id"], origin=names[row["from_entity_id"]],
                                        target=names[row["to_entity_id"]], kind=row["kind"],
                                        verification_status=row["verification_status"]) for row in links], partial=partial)
            if identifiers is not None:
                rows = catalog.evidence(identifiers)
                records = [dict(evidence_id=row["id"], relative_path=row["relative_path"], excerpt=row["excerpt"][:2000])
                           for row in rows]
            else:
                kinds = [kind] if kind else None
                components = [component] if component else None
                rows = catalog.search(query, kinds, components, limit=30)[0] if query else catalog.browse(components, kinds)
                records = []
                for row in rows:
                    summary, summary_proofs = catalog.candidate_summary(row["id"])
                    evidence = [item[0] for item in catalog.entity_evidence(row["id"], 8)]
                    records.append(dict(entity_id=row["id"], display_name=row["display_name"], kind=row["kind"],
                                        qualified_name=row["qualified_name"], verification_status=row["verification_status"],
                                        evidence_ids=list(dict.fromkeys([*evidence, *summary_proofs]))[:8], candidate_summary=summary))
            return overview | dict(items=records, next_cursor=None, available=True)


PACKAGE_ERRORS = (ValueError, OSError, sqlite3.Error)
