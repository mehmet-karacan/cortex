import base64
import hashlib
import hmac
import json
import sqlite3
import time
from contextlib import closing
from uuid import uuid4

from jsonschema import Draft202012Validator

from packages.contracts import FORMATS, parse_json, read_contract
from packages.knowledge.catalog import Catalog


REGISTRY = {tool["name"]: tool for tool in read_contract("mcp-araclari.json")["tools"]}
OUTPUT = {name: Draft202012Validator(tool["outputSchema"], format_checker=FORMATS) for name, tool in REGISTRY.items()}
INPUT = {name: Draft202012Validator(tool["inputSchema"]) for name, tool in REGISTRY.items()}


def encode_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


class ToolFault(Exception):
    def __init__(self, code):
        self.code = code


def entity_item(catalog, row):
    identifier = row["id"]
    return {
        "entity_id": identifier, "kind": row["kind"], "qualified_name": row["qualified_name"][:256],
        "display_name": row["display_name"][:256], "verification_status": row["verification_status"],
        "evidence_ids": [link[0] for link in catalog.entity_evidence(identifier, 30)],
    }


def proof_item(row, max_chars):
    locator = json.loads(row["locator_json"])
    if "line_start" in locator:
        location = dict(kind="line", start_line=locator["line_start"], end_line=locator.get("line_end", locator["line_start"]))
    elif "pdf_page" in locator:
        location = dict(kind="page", page=locator["pdf_page"], section=None)
    elif "json_pointer" in locator:
        location = dict(kind="json_pointer", pointer=locator["json_pointer"])
    else:
        location = dict(kind="xml_path", selector=encode_json({k: v for k, v in locator.items() if k != "path"}).decode())
    excerpt = row["excerpt"][:max_chars]
    return dict(evidence_id=row["id"], source_file_id=row["source_file_id"],
                source_snapshot_item_id=row["source_snapshot_item_id"], source_key=row["source_key"],
                revision=row["revision"], relative_path=row["relative_path"], locator=location,
                excerpt=excerpt, excerpt_sha256=row["excerpt_sha256"],
                excerpt_truncated=len(excerpt) != len(row["excerpt"]), redaction_version=row["redaction_version"],
                trust="source_data", returned_excerpt_sha256=hashlib.sha256(excerpt.encode()).hexdigest())


class Tools:
    def __init__(self, package, cursor_key, hybrid=None):
        if len(cursor_key) < 32:
            raise ValueError("CURSOR_KEY_TOO_SHORT")
        self.package = package
        self.cursor_key = cursor_key
        self.hybrid = hybrid

    def _cursor(self, binding, offset, mode):
        data = base64.urlsafe_b64encode(encode_json([binding, offset, int(time.time()) + 300, mode]))
        signature = hmac.digest(self.cursor_key, data, "sha256").hex()
        return f"{data.decode()}.{signature}"

    def _offset(self, cursor, binding):
        if not cursor:
            return 0, None
        try:
            data, signature = cursor.split(".")
            expected = hmac.digest(self.cursor_key, data.encode(), "sha256").hex()
            if not hmac.compare_digest(expected, signature):
                raise ValueError
            saved, offset, expiration, mode = parse_json(base64.urlsafe_b64decode(data))
            if saved != binding or not 0 < offset <= 300 or mode not in {None, "lexical", "hybrid"}:
                raise ValueError
            if expiration < time.time():
                raise ToolFault("CURSOR_EXPIRED")
            return offset, mode
        except (ValueError, TypeError):
            raise ToolFault("CURSOR_INVALID") from None

    def execute(self, name, arguments, subject, scopes):
        if not INPUT[name].is_valid(arguments):
            raise ValueError("INVALID_TOOL_INPUT")
        if not set(REGISTRY[name]["x-required-scopes"]).issubset(scopes):
            raise PermissionError("MCP_SCOPE_REQUIRED")
        manifest, db = self.package()
        with closing(db):
            catalog = Catalog(manifest, db, scopes)
            result = {
                "request_id": str(uuid4()), "package_id": manifest["package_id"], "project_id": manifest["project_id"],
                "data": None, "evidence": [], "coverage": {
                    "status": "unknown", "scope": "authorized_only", "included_source_count": 0,
                    "unresolved_count": 0, "production_status": manifest["source_snapshot"]["production_status"],
                    "limitations": [],
                }, "truncated": False, "next_cursor": None, "warnings": [], "error": None,
            }
            try:
                with catalog.time_limit(8 if name == "search_catalog" and self.hybrid else 4):
                    expected = arguments.get("expected_package_id")
                    if expected and expected != manifest["package_id"]:
                        raise ToolFault("PACKAGE_MISMATCH")
                    observed = catalog.visible_coverage()
                    result["coverage"].update(
                        status={"supported": "complete", "partial": "partial"}[observed["status"]]
                               if observed["included_source_count"] else "unknown",
                        included_source_count=observed["included_source_count"],
                        unresolved_count=observed["unresolved_count"] or 0, limitations=observed["limitations"][:20],
                    )
                    binding = hashlib.sha256(encode_json([name, result["package_id"], result["project_id"],
                        manifest["security"]["policy_version"], subject, sorted(scopes),
                        {k: v for k, v in arguments.items() if k != "cursor"}])).hexdigest()
                    offset, mode = self._offset(arguments.get("cursor"), binding)
                    count = self._call(name, catalog, result, arguments, scopes, offset, mode)
                    if count and result["truncated"] and offset + count <= 300:
                        result["next_cursor"] = self._cursor(binding, offset + count, result["data"].get("mode_used"))
                    if len(encode_json(result)) > 65536:
                        raise ToolFault("RESOURCE_LIMIT")
                    if not OUTPUT[name].is_valid(result):
                        raise ToolFault("INTERNAL_ERROR")
            except (ToolFault, sqlite3.Error) as fault:
                code = fault.code if isinstance(fault, ToolFault) else (
                    "RESOURCE_LIMIT" if fault.sqlite_errorcode == sqlite3.SQLITE_INTERRUPT else "INTERNAL_ERROR"
                )
                result.update(data=None, evidence=[], truncated=False, next_cursor=None, warnings=[],
                              error=dict(code=code, message="Katalog işlemi tamamlanamadı.", retryable=code == "DEPENDENCY_UNAVAILABLE"))
            return result

    def _call(self, name, catalog, result, args, scopes, offset, cursor_mode):
        manifest = catalog.manifest
        if name == "get_catalog_status":
            embedded = manifest["provenance"]["model_profile"]["embedding"]
            result["data"] = dict(
                snapshot_id=manifest["source_snapshot"]["snapshot_id"], built_at=manifest["built_at"],
                knowledge_schema_version=1, runtime_contract_version="1.0.0",
                application_release_id=manifest["compatibility"]["application_release_id"],
                serving_status="ready" if "artifacts" not in manifest or manifest["compatibility"]["activation_allowed"] else "degraded",
                visible_counts=catalog.visible_counts(), component_ids=catalog.components(),
                embedding=dict(mode="optional" if embedded["enabled"] else "disabled",
                               available=bool(embedded["enabled"] and self.hybrid), model_id=embedded["model_id"],
                               model_revision=embedded["model_revision"], dimensions=embedded["dimensions"]),
            )
        elif name == "search_catalog":
            options = (args["query"], args.get("kinds"), args.get("component_ids"), args.get("limit", 10), offset)
            mode = "lexical"
            requested = args.get("search_mode", "auto")
            reasons = []
            if self.hybrid and requested != "lexical" and cursor_mode != "lexical":
                ranked = self.hybrid(catalog, *options, on_fallback=reasons.append)
            else:
                ranked = None
            if ranked is not None:
                rows, result["truncated"] = ranked
                mode = "hybrid"
            else:
                if requested == "hybrid" or cursor_mode == "hybrid":
                    raise ToolFault("DEPENDENCY_UNAVAILABLE")
                try:
                    search = catalog.search if requested == "lexical" else catalog.contextual_search
                    rows, result["truncated"] = search(*options)
                except ValueError:
                    raise ToolFault("RESOURCE_LIMIT") from None
                if requested == "auto" and self.hybrid and cursor_mode is None:
                    result["warnings"].append(dict(code=reasons[0] if reasons else "HYBRID_UNAVAILABLE",
                                                   message="Sözcüksel arama kullanıldı."))
            result["data"] = dict(items=[entity_item(catalog, row) | {"summary": None} for row in rows], mode_used=mode)
            return len(rows)
        elif name == "get_entity":
            row = catalog.entity(args["entity_id"])
            if row is None:
                raise ToolFault("NOT_FOUND_OR_FORBIDDEN")
            item = entity_item(catalog, row)
            attributes = [{"name": key, "value": row[key]} for key in ("component_id", "language")]
            summary, summary_proofs = catalog.candidate_summary(row["id"])
            result["data"] = {"entity": item | dict(attributes=attributes,
                summary=("Aday model açıklaması. " + summary)[:2000] if summary else None, summary_evidence_ids=summary_proofs)}
            if "catalog:source.read" in scopes:
                identifiers = list(dict.fromkeys([*item["evidence_ids"], *summary_proofs]))
                result["evidence"] = [proof_item(proof, 2000) for proof in
                                      catalog.evidence(identifiers[:args.get("max_evidence", 4)])]
        elif name == "get_relations":
            graph = catalog.relations(args["entity_id"], args.get("direction", "outgoing"), args.get("depth", 1),
                                      args.get("verification_statuses", ["VERIFIED"]), args.get("relation_kinds"),
                                      args.get("limit", 30), offset)
            if graph is None:
                raise ToolFault("NOT_FOUND_OR_FORBIDDEN")
            nodes, edges, reached, cutoff = graph
            relations = [dict(relation_id=row["id"], from_entity_id=row["from_entity_id"],
                              to_entity_id=row["to_entity_id"], kind=row["kind"],
                              verification_status=row["verification_status"], derivation_method=row["derivation_method"],
                              evidence_ids=[link[0] for link in catalog.relation_evidence(row["id"])]) for row in edges]
            result["data"] = dict(nodes=[entity_item(catalog, row) for row in nodes], relations=relations,
                                  depth_reached=reached, frontier_truncated=cutoff)
            result["truncated"] = cutoff
            return len(edges)
        else:
            proofs = [proof_item(row, args.get("max_chars_per_item", 2000)) for row in catalog.evidence(args["evidence_ids"])]
            if not proofs:
                raise ToolFault("NOT_FOUND_OR_FORBIDDEN")
            result["evidence"] = proofs
            result["truncated"] = any(item["excerpt_truncated"] for item in proofs)
            result["data"] = dict(returned_evidence_ids=[proof["evidence_id"] for proof in proofs],
                                  returned_count=len(proofs))
        return 0
