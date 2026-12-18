import os
import json
import re
import sqlite3
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from packages.compiler import adapters, oracle, odi, source_code
from packages.compiler.embedding import EmbeddingDeferred, index_vectors
from packages.compiler.ingest import MANIFEST_NAMES, SIGNATURE, digest, inventory_hash, relative_path
from packages.compiler.model import Analysis, canonical, identity
from packages.compiler.retrieval_context import contextualize, validate_context
from packages.contracts import manifest_validator
from packages.contracts.sqlite_schema import create_database
from packages.knowledge import file_digest
from packages.knowledge.vectors import CONTEXT_PREPROCESSING


COMPILER = "cortex-structural-v24"
POLICY = "visibility-v1"
REDACTION = "redaction-v1"


@dataclass(frozen=True)
class Source:
    key: str
    kind: str
    component: str
    revision: str
    files: tuple
    scopes: tuple
    required: bool = True
    namespace: str | None = None
    oracle_metadata: dict | None = None


@dataclass
class SourceAnalysis:
    source: Source
    source_id: str
    manifest: dict
    entities: dict
    pending: list
    gaps: list


def analyze(file, kind, *, java_condition_evidence=True, java_import_evidence=True, structural_metadata=False,
            web_exports=None):
    suffix = Path(file.path).suffix.lower()
    filename = Path(file.path).name.casefold()
    if file.text is None:
        return Analysis("none", gaps=[file.status])
    if suffix in {".sql", ".ddl", ".pks", ".pkb"}:
        result = oracle.analyze_ddl(file.text, structural_metadata=structural_metadata,
                                    exported_ddl=kind in {"ddl_export", "git"} and not structural_metadata)
        if file.status == "ORACLE_OBJECT_INVALID":
            result.entities[:] = [replace(entity, state="CANDIDATE") for entity in result.entities]
            result.gaps.append(file.status)
        elif file.status == "ORACLE_DDL_SQL_LITERAL_COMMENT_REDACTED":
            result.gaps.append(file.status)
        return result
    if Path(file.path).name == "dependencies.json":
        return oracle.analyze_dependencies(file.text)
    if suffix == ".json" and kind in {"ddl_export", "git"}:
        if metadata := oracle.export_inventory(file.text):
            return metadata
    if suffix in {".java", ".ts", ".tsx", ".js", ".jsx"}:
        return source_code.analyze_source(file.text, file.path, java_condition_evidence=java_condition_evidence,
                                          java_import_evidence=java_import_evidence, web_exports=web_exports)
    if suffix == ".py":
        return adapters.python_source(file.text, file.path)
    if suffix in {".md", ".txt"}:
        return adapters.text_sections(file.text, file.path, suffix == ".md")
    if suffix == ".jrxml":
        return adapters.jrxml(file.text, file.path)
    if suffix in {".docx", ".pdf"}:
        return adapters.document_extract(file.text, file.path, pdf=suffix == ".pdf")
    if filename in MANIFEST_NAMES or filename in {"package.json", "pom.xml"} or suffix == ".csproj":
        return adapters.technology_manifest(file.text, file.path)
    if filename in {"openapi.json", "swagger.json"}:
        return adapters.openapi(file.text)
    if suffix == ".xml" and kind == "odi_export":
        return odi.analyze_odi(file.text, only_11g=True)
    return Analysis("none", gaps=["ADAPTER_UNAVAILABLE"])


def _scope(database, scopes):
    if not scopes:
        raise ValueError("EMPTY_SCOPE")
    required = sorted(set(scopes))
    label = identity("scopes", required)
    database.execute("INSERT OR IGNORE INTO visibility_policy VALUES (?,?)", (label, canonical(required)))
    return label


def _proof(database, source_file, path, proof, scopes, derivation):
    locator = canonical(proof.locator | {"path": path})
    excerpt = proof.excerpt
    if not excerpt or len(excerpt) > 16000 or SIGNATURE.search(excerpt) or SIGNATURE.search(locator):
        raise ValueError("EVIDENCE_REJECTED")
    excerpt_hash = digest(excerpt.encode())
    scope = _scope(database, scopes)
    evidence = identity(source_file, locator, excerpt_hash, scope, derivation)
    database.execute(
        "INSERT OR IGNORE INTO evidence VALUES (?,?,?,?,?,?,?,?)",
        (evidence, source_file, scope, locator, excerpt, excerpt_hash, REDACTION, derivation),
    )
    return evidence


def validate_content(database):
    if database.execute("PRAGMA quick_check").fetchall() != [("ok",)] or database.execute(
        "PRAGMA foreign_key_check"
    ).fetchone():
        raise ValueError("CONTENT_INTEGRITY_FAILED")
    for owner, junction, key in (
        ("entity", "entity_evidence", "entity_id"),
        ("relation", "relation_evidence", "relation_id"),
        ("chunk", "chunk_evidence", "chunk_id"),
    ):
        if database.execute(
            f"SELECT 1 FROM {owner} o WHERE o.verification_status='VERIFIED' "
            f"AND NOT EXISTS(SELECT 1 FROM {junction} l WHERE l.{key}=o.id) LIMIT 1"
        ).fetchone():
            raise ValueError("EVIDENCE_REQUIRED")
    # Kaynak, kanıt, kenar uçları ve chunk kapsamları kapsayıcı olmalıdır.
    for child, parent, join in (
        ("entity", "source_file", "c.source_file_id=p.id"),
        ("evidence", "source_file", "c.source_file_id=p.id"),
        ("relation", "entity", "c.from_entity_id=p.id OR c.to_entity_id=p.id"),
        ("chunk", "entity", "c.entity_id=p.id"),
        ("coverage", "source_file", "c.source_snapshot_item_id=p.source_snapshot_item_id"),
    ):
        if database.execute(
            f"SELECT 1 FROM {child} c JOIN {parent} p ON ({join}) "
            "JOIN visibility_policy cv ON cv.id=c.visibility_scope "
            "JOIN visibility_policy pv ON pv.id=p.visibility_scope "
            "WHERE EXISTS(SELECT value FROM json_each(pv.required_scopes_json) "
            "EXCEPT SELECT value FROM json_each(cv.required_scopes_json)) LIMIT 1"
        ).fetchone():
            raise ValueError("SCOPE_NOT_INHERITED")
    for owner, junction, key in (
        ("entity", "entity_evidence", "entity_id"), ("relation", "relation_evidence", "relation_id"),
        ("chunk", "chunk_evidence", "chunk_id"),
    ):
        if database.execute(
            f"SELECT 1 FROM {junction} l JOIN {owner} o ON l.{key}=o.id JOIN evidence e ON e.id=l.evidence_id "
            "JOIN visibility_policy ov ON ov.id=o.visibility_scope JOIN visibility_policy ev ON ev.id=e.visibility_scope "
            "WHERE EXISTS(SELECT value FROM json_each(ev.required_scopes_json) "
            "EXCEPT SELECT value FROM json_each(ov.required_scopes_json)) LIMIT 1"
        ).fetchone():
            raise ValueError("SCOPE_NOT_INHERITED")
    for excerpt, checksum in database.execute("SELECT excerpt,excerpt_sha256 FROM evidence"):
        if SIGNATURE.search(excerpt) or digest(excerpt.encode()) != checksum:
            raise ValueError("EVIDENCE_REJECTED")


def _compile_source(database, project, source, analyze_file, cache):
    index = defaultdict(list)
    pending, gaps, external_proofs = [], [], []
    source_files = {}
    scope = _scope(database, source.scopes)
    item = identity(project, source.key)
    checksum = inventory_hash(source.files)
    snapshot_item = dict(
        source_key=source.key, kind=source.kind, revision=source.revision, content_sha256=checksum,
        component_id=source.component, deployment_marker=None,
    )
    if source.oracle_metadata:
        snapshot_item["oracle_metadata"] = source.oracle_metadata
        analyze_file = partial(analyze_file, structural_metadata=True)
    web_analyze, web_dependency = analyze_file, None
    if analyze_file is analyze or isinstance(analyze_file, partial) and analyze_file.func is analyze:
        if exports := source_code.web_path_exports(source.files):
            web_analyze = partial(analyze_file, web_exports=exports)
            web_dependency = identity(exports)
    database.execute("INSERT INTO source_snapshot_item VALUES (?,?,?,?,?,?,?,NULL)",
                     (item, source.key, source.kind, source.revision, checksum, source.component, "."))
    for file in sorted(source.files, key=lambda file: file.path):
        path = relative_path(file.path)
        file_id = identity(item, source.revision, file.sha256, path)
        web = Path(path).suffix.lower() in source_code.WEB_SUFFIXES
        parser = web_analyze if web else analyze_file
        result = (cache.analyze(source, file, parser, source_dependency=web_dependency if web else None)
                  if cache else parser(file, source.kind))
        gaps.extend(result.gaps)
        file_status = ("PARTIAL" if result.gaps else "PARSED") if (
            result.entities or result.relations or result.technical_metadata
        ) else "UNSUPPORTED"
        database.execute(
            "INSERT INTO source_file VALUES (?,?,?,?,?,?,?,?,?)",
            (file_id, item, scope, path, file.sha256, result.parser, "1", Path(path).suffix.lstrip("."), file_status),
        )
        source_files[path] = (file_id, file.sha256)
        pending.extend((file_id, path, ref) for ref in result.relations)
        ddl_lines = ()
        if source.oracle_metadata and path.endswith("/ddl.sql") and file.text:
            # Yapısal kanıta SQL yorumlarını veya string literal içeren kaynak parçalarını ekleme.
            if not any(marker in file.text for marker in ("'", "--", "/*")):
                ddl_lines = file.text.splitlines()
        for record in sorted(result.entities, key=lambda entry: entry.key):
            record_id = identity(project, source.component, source.key, result.parser, *record.key, path)
            if database.execute("SELECT 1 FROM entity WHERE id=?", (record_id,)).fetchone():
                raise ValueError("DUPLICATE_ENTITY")
            evidence = _proof(database, file_id, path, record.proof, source.scopes, "PARSER")
            index[record.key].append(record_id)
            index[("*", record.name)].append(record_id)
            if result.parser == "tree-sitter-java-v1" and record.kind == "backend_class":
                index[("java_class", record.name)].append(record_id)
            if result.parser.startswith("oracle-"):
                for key in _oracle_symbols(record):
                    index[key].append(record_id)
            if record.kind == "endpoint" and result.parser != "openapi-json-v1":
                verb, route = (record.properties.get(key) for key in ("http_method", "route"))
                if verb and route:
                    scope_key = "local_http_endpoint" if record.properties.get("route_origin") == "next_app" else "http_endpoint"
                    pattern = record.properties.get("route_match", route) if scope_key == "local_http_endpoint" else route
                    index[(scope_key, f"{verb} {pattern}")].append(record_id)
            database.execute(
                "INSERT INTO entity VALUES (?,?,?,?,?,?,?,?,?)",
                (record_id, file_id, scope, record.kind, record.name, record.name, record.display,
                 canonical(record.properties), record.state),
            )
            database.execute("INSERT INTO entity_evidence VALUES (?,?,'definition')", (record_id, evidence))
            for origin, context in record.source_proofs:
                external_proofs.append((record_id, origin, context))
            contexts = record.context_proofs
            if ddl_lines:
                excerpt = oracle.definition_excerpt(ddl_lines, record.proof)
                if excerpt is not None:
                    contexts = (*contexts, excerpt)
            for context in contexts:
                context_id = _proof(database, file_id, path, context, source.scopes, "PARSER")
                database.execute("INSERT OR IGNORE INTO entity_evidence VALUES (?,?,'context')", (record_id, context_id))
            chunk = database.execute(
                "INSERT INTO chunk (entity_id,visibility_scope,chunk_key,title,body,content_hash,verification_status) "
                "VALUES (?,?,?,?,?,?,?)",
                (record_id, scope, identity(record_id, "definition"), record.display, record.proof.excerpt,
                 digest(record.proof.excerpt.encode()), record.state),
            ).lastrowid
            database.execute("INSERT INTO chunk_evidence VALUES (?,?)", (chunk, evidence))
    for record, path, context in external_proofs:
        file_id, checksum = source_files[path]
        if context.locator.get("content_sha256") != checksum:
            raise ValueError("SOURCE_PROOF_MISMATCH")
        context_id = _proof(database, file_id, path, context, source.scopes, "PARSER")
        database.execute("INSERT OR IGNORE INTO entity_evidence VALUES (?,?,'context')", (record, context_id))
    return SourceAnalysis(source, item, snapshot_item, index, pending, gaps)


def _oracle_symbols(record):
    if record.kind in {"table", "view"}:
        yield "oracle_object", record.name
    elif record.kind == "column":
        yield "oracle_column", record.name
    properties = record.properties
    part = properties.get("declaration_part")
    native = properties.get("native_name")
    if native and "lexical_depth" not in properties and properties.get("schema_qualified"):
        yield oracle.dependency_key(properties["routine_kind"], native)
    if record.kind == "package" and part == "spec" and properties.get("schema_qualified"):
        yield "oracle_package_spec", native
    if record.kind == "routine" and native and properties.get("schema_qualified"):
        if part == "spec" and properties.get("lexical_depth") == 1:
            yield oracle.routine_spec_key(properties)
            yield "oracle_callable", native
        elif part is None and "lexical_depth" not in properties:
            yield "oracle_callable", native


def _resolve_project(database, analyses):
    symbols = defaultdict(list)
    endpoints = defaultdict(list)
    java_classes = defaultdict(list)
    for analysis in analyses:
        source = analysis.source
        for key, entries in analysis.entities.items():
            bindings = [(record, source) for record in entries]
            if key[0] == "http_endpoint":
                endpoints[key].extend(bindings)
            elif key[0] == "java_class":
                java_classes[key[1]].extend(bindings)
            if source.namespace:
                symbols[source.namespace, key].extend(bindings)
    for analysis in analyses:
        _resolve_source(database, analysis, symbols, endpoints, java_classes)


def _resolve_source(database, analysis, symbols, endpoints, java_classes):
    source = analysis.source
    for file_id, path, link in analysis.pending:
        origins = [(record, source) for record in analysis.entities.get(link.origin, ())]
        targets = [(record, source) for record in analysis.entities.get(link.target, ())]
        oracle_target = link.target[0]
        oracle_reference = link.kind != "depends_on" and oracle_target.startswith("oracle_") and link.method == "REFERENCE"
        if link.kind == "imports_type":
            targets = java_classes.get(link.target[1], ())
            if len(targets) != 1:
                # Third-party types and duplicate in-project declarations do not establish a project edge.
                continue
        elif link.kind == "consumes_api":
            local = analysis.entities.get(("local_http_endpoint", link.target[1]), ())
            if local or link.target[1].endswith(source_code.ENCODED_SEGMENT):
                targets = [(record, source) for record in local]
            else:
                targets = endpoints.get(link.target, ())
        elif oracle_reference and source.namespace:
            targets = symbols.get((source.namespace, link.target), ())
            if link.origin[0] == "oracle_column":
                origins = symbols.get((source.namespace, link.origin), ())
        elif link.kind in {"depends_on", "reads", "writes"} and source.namespace and link.method == "REFERENCE":
            origins = symbols.get((source.namespace, link.origin), ())
            targets = symbols.get((source.namespace, link.target), ())
        if len(origins) > 1 and (link.kind == "imports_type" or oracle_reference and link.origin[0] != "oracle_column"):
            origins = [(record, owner) for record, owner in origins if database.execute(
                "SELECT 1 FROM entity WHERE id=? AND source_file_id=?", (record, file_id)).fetchone()]
        if oracle_target == "oracle_routine_spec" and not targets:
            # Paket gövdesindeki özel alt programların spec bildirimi yoktur.
            continue
        if len(origins) != 1 or len(targets) != 1:
            analysis.gaps.append("REFERENCE_AMBIGUOUS" if max(len(origins), len(targets)) > 1 else "REFERENCE_UNRESOLVED")
            database.execute("UPDATE source_file SET parse_status='PARTIAL' WHERE id=?", (file_id,))
            continue
        (first, first_source), (second, second_source) = origins[0], targets[0]
        derived_scopes = (*source.scopes, *first_source.scopes, *second_source.scopes)
        scope = _scope(database, derived_scopes)
        verification = database.execute(
            "SELECT count(*) FROM entity WHERE id IN (?,?) AND verification_status!='VERIFIED'", (first, second)
        ).fetchone()[0]
        relation_key = (first, second, link.kind, link.method)
        existing = database.execute("SELECT id,visibility_scope FROM relation WHERE from_entity_id=? AND to_entity_id=? "
                                    "AND kind=? AND derivation_method=?", relation_key).fetchone()
        if existing and existing[1] != scope:
            # Bağımsız kanıtı bulunan ilişkiye farklı kapsamlı kanıt eklenmez.
            continue
        relation_id = existing[0] if existing else identity(*relation_key)
        evidence = _proof(database, file_id, path, link.proof, source.scopes, link.method)
        if link.kind == "imports_type":
            database.execute("INSERT OR IGNORE INTO entity_evidence VALUES (?,?,'context')", (first, evidence))
        database.execute(
            "INSERT OR IGNORE INTO relation VALUES (?,?,?,?,?,?,?,'')",
            (relation_id, first, second, scope, link.kind,
             "CANDIDATE" if verification or link.kind == "consumes_api" or oracle_reference and link.kind != "implements"
             else "VERIFIED", link.method),
        )
        database.execute("INSERT OR IGNORE INTO relation_evidence VALUES (?,?)", (relation_id, evidence))
        if link.kind == "consumes_api":
            database.execute(
                "INSERT OR IGNORE INTO relation_evidence SELECT ?,evidence_id FROM entity_evidence "
                "WHERE entity_id=? AND claim_kind='context'", (relation_id, first),
            )


def _coverage(database, analysis):
    source = analysis.source
    meaningful = [gap for gap in analysis.gaps if gap != "GENERATED_EXCLUDED"]
    has_results = analysis.entities or analysis.pending
    state = ("PARTIAL" if meaningful else "SUPPORTED") if has_results else ("UNSUPPORTED" if source.files else "NOT_PROVIDED")
    item = analysis.source_id
    counts = len(source.files)
    database.execute(
        "INSERT INTO coverage VALUES (?,?,?,?,?,?,?,?,'')",
        (identity(item, "source"), item, _scope(database, source.scopes), "structural", state, counts, len(meaningful),
         meaningful[0] if meaningful else None),
    )
    return meaningful, source.required and state != "SUPPORTED"


def _manifest(database, project, package, snapshot, sources, expected_sources, built_at, analyze_file, cache, on_stage,
              enrich=None, embedding=None, embedding_options=None, on_phase=None):
    analyses, limits, blocked = [], [], 0
    on_phase("parse", "RUNNING")
    on_stage("parse")
    for source in sorted(sources, key=lambda entry: entry.key):
        if project != "gpu" and source.component.casefold().startswith("partner"):
            raise ValueError("COMPONENT_PROJECT_MISMATCH")
        analyses.append(_compile_source(database, project, source, analyze_file, cache))
    on_stage("resolve")
    _resolve_project(database, analyses)
    from packages.compiler.cross_source import resolve_cross_source
    resolve_cross_source(database, sources)
    items = [analysis.manifest for analysis in analyses]
    oracle_kinds = {"table", "view", "sequence", "index", "synonym", "oracle_export_unit", "package",
                    "routine", "procedure", "function", "oracle_object", "oracle_package_spec", "oracle_callable"}
    oracle_scope_overlap = False
    if any(source.oracle_metadata for source in sources):
        live, other = set(), set()
        for analysis in analyses:
            names = live if analysis.source.oracle_metadata else other
            names.update(key for key in analysis.entities if key[0] in oracle_kinds)
        if live & other:
            oracle_scope_overlap = True
            limits.append("ORACLE_SNAPSHOT_SCOPE_OVERLAP")
            blocked += 1
    missing = set(expected_sources) - {source.key for source in sources}
    limits.extend(["SOURCE_NOT_PROVIDED"] * len(missing))
    blocked += len(missing)
    root_hash = digest(canonical(items).encode())
    database.execute(
        "INSERT INTO package_metadata VALUES (1,?,?,?,1,?,?,?,?)",
        (package, project, snapshot, built_at, COMPILER, POLICY, root_hash),
    )
    for analysis in analyses:
        gaps, blocking = _coverage(database, analysis)
        limits.extend(gaps)
        blocked += int(blocking)
    on_phase("parse", "PARTIAL" if limits else "SUCCEEDED")
    if oracle_scope_overlap:
        # Çakışan kaynakları yönetimde ayrı kanıtlarıyla incelemeye bırak.
        for phase in ("discovery", "analysis", "synthesis", "verification"):
            on_phase(phase, "SKIPPED")
        enrichment = {"analysis_incomplete": embedding is not None,
                      "embedding_scope_rejected": embedding is not None}
    else:
        enrichment = enrich(database) if enrich else {}
    if enrichment.get("analysis_incomplete"):
        limits.append("ANALYSIS_INCOMPLETE")
    policies = [
        {"id": scope, "requires_all": json.loads(value)}
        for scope, value in database.execute("SELECT id,required_scopes_json FROM visibility_policy ORDER BY id")
    ]
    on_stage("index")
    if embedding is None or embedding[0].preprocessing == CONTEXT_PREPROCESSING:
        contextualize(database)
    database.execute("INSERT INTO chunk_fts(chunk_fts) VALUES('rebuild')")
    vectors = None
    if embedding is None:
        on_phase("vectorize", "SKIPPED")
    elif enrichment.get("embedding_scope_rejected"):
        limits.append("EMBEDDING_SCOPE_REJECTED")
        on_phase("vectorize", "PARTIAL")
    else:
        on_phase("vectorize", "RUNNING")
        database.execute("SAVEPOINT vector_index")
        try:
            vectors = index_vectors(database, *embedding, **(embedding_options or {}))
        except EmbeddingDeferred:
            database.execute("ROLLBACK TO vector_index")
            limits.append("EMBEDDING_BUDGET_DEFERRED")
        database.execute("RELEASE vector_index")
        incomplete_vectors = vectors and database.execute(
            "SELECT 1 FROM chunk c WHERE NOT EXISTS (SELECT 1 FROM chunk_vector v WHERE v.chunk_id=c.id) LIMIT 1"
        ).fetchone() is not None
        if incomplete_vectors:
            limits.append("EMBEDDING_INDEX_PARTIAL")
        on_phase("vectorize", "SUCCEEDED" if vectors and not incomplete_vectors else "PARTIAL")
    on_phase("package", "RUNNING")
    on_stage("validate")
    database.execute("INSERT INTO chunk_fts(chunk_fts,rank) VALUES('integrity-check',1)")
    validate_content(database)
    validate_context(database)
    return {
        "format_version": "1.0.0", "package_id": package, "project_id": project, "built_at": built_at,
        "source_snapshot": {"snapshot_id": snapshot, "production_status": "unverified", "items": items},
        "compatibility": {"knowledge_schema_version": 1, "mcp_protocol_baseline": "2025-11-25",
                          "runtime_contract_version": "1.0.0", "activation_allowed": False,
                          "application_release_id": None},
        "coverage": {"policy_id": "required-sources-v1", "blocking_issue_count": blocked,
                     "unresolved_count": len(limits), "expected_source_keys": sorted(expected_sources),
                     "known_limitations": sorted(set(limits))},
        "security": {"policy_version": POLICY, "redaction_version": REDACTION, "visibility_policies": policies,
                     "attestation": {"mode": "unsigned", "key_id": None}},
        "provenance": {"compiler_version": COMPILER, "parser_set_version": "structural-v24",
                       "prompt_version": enrichment.get("prompt_version", "none"),
                       "source_manifest_sha256": root_hash, "model_profile": {
                           "embedding": vectors or {"enabled": False, "provider": None, "model_id": None, "model_revision": None,
                                         "dimensions": None, "normalization": None, "preprocessing_version": None},
                           "reasoning_model_id": enrichment.get("model_id"),
                           "reasoning_model_revision": enrichment.get("model_revision"),
                       }},
    }


def build_package(destination, project, snapshot, sources, *, expected_sources=None, analyze_file=analyze,
                  package_id=None, built_at=None, embedding=None, embedding_options=None, enrich=None, cache=None, on_stage=None,
                  sbom=None, on_phase=None, standalone=False):
    keys = {source.key for source in sources}
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,63}", project) or not keys or len(sources) != len(keys):
        raise ValueError("BUILD_INPUT_INVALID")
    expected = set(expected_sources) if expected_sources is not None else keys
    if not keys.issubset(expected):
        raise ValueError("UNDECLARED_SOURCE")
    if destination.exists():
        raise FileExistsError("PACKAGE_ALREADY_EXISTS")
    destination.parent.mkdir(parents=True, exist_ok=True)
    timestamp = built_at or datetime.now(UTC).isoformat()
    with TemporaryDirectory(dir=destination.parent, prefix=".stage-") as directory:
        stage = Path(directory) / "package"
        path = stage / "knowledge.sqlite"
        create_database(path, "knowledge")
        with closing(sqlite3.connect(path)) as database, database:
            database.execute("PRAGMA foreign_keys=ON")
            manifest = _manifest(database, project, package_id or str(uuid4()), snapshot, sources, expected,
                                 timestamp, analyze_file, cache, on_stage or (lambda _stage: None), enrich, embedding,
                                 embedding_options, on_phase or (lambda _phase, _state: None))
            metadata = canonical(manifest)
            if len(metadata.encode("utf-8")) > 1024 * 1024:
                raise ValueError("PACKAGE_METADATA_LIMIT")
            database.execute("INSERT INTO package_info VALUES (1,?)", (metadata,))
        manifest["artifacts"] = {"knowledge": dict(path=path.name, sha256=file_digest(path), bytes=path.stat().st_size),
                                 "sbom": None}
        if sbom:
            document = canonical(sbom).encode()
            (stage / "sbom.json").write_bytes(document)
            manifest["artifacts"]["sbom"] = dict(path="sbom.json", sha256=digest(document), bytes=len(document))
        if not manifest_validator().is_valid(manifest):
            raise ValueError("BUILT_MANIFEST_INVALID")
        if not standalone:
            (stage / "manifest.json").write_text(canonical(manifest), encoding="utf-8")
        os.rename(stage, destination)
    return manifest
