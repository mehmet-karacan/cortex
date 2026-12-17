"""Yalnız belirleyici dosya ayrıştırma çıktısını yeniden kullanır."""
import json
import os
from dataclasses import asdict
from pathlib import Path
from tempfile import NamedTemporaryFile

from apps.management.registry import now, transaction
from packages.compiler.build import COMPILER, POLICY, REDACTION
from packages.compiler.ingest import digest
from packages.compiler.model import Analysis, Entity, Proof, Reference, canonical, identity
from packages.compiler.source_code import WEB_SUFFIXES
from packages.contracts import parse_json


PREVIOUS_PARSER_COMPILER = "cortex-structural-v8"
SOURCE_CODE_COMPILER = "cortex-structural-v13"
CHANGED_PARSER_SUFFIXES = {".sql", ".ddl", ".pks", ".pkb", ".java"} | WEB_SUFFIXES
JAVA_CONDITION_CACHE_REVISION = "java-condition-context-v1"
JAVA_IMPORT_CACHE_REVISION = "java-type-import-v1"
ORACLE_LIVE_CACHE_REVISION = "oracle-full-metadata-v5"
ORACLE_TRIGGER_CACHE_REVISION = "oracle-trigger-declare-v1"


class ParserCache:
    def __init__(self, database, directory: Path, project_id, dependencies_fingerprint, *,
                 java_condition_evidence=True, java_import_evidence=True):
        self.database = database
        self.directory = directory
        self.project_id = project_id
        self.dependencies_fingerprint = dependencies_fingerprint
        self.java_condition_evidence = java_condition_evidence
        self.java_import_evidence = java_import_evidence
        self.used = set()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def _load(data):
        def entity(item):
            return Entity(**(item | {"proof": Proof(**item["proof"]),
                                     "context_proofs": tuple(Proof(**row) for row in item.get("context_proofs", ())),
                                     "source_proofs": tuple((path, Proof(**row)) for path, row in item.get("source_proofs", ()))}))

        def reference(item):
            return Reference(**(item | {"proof": Proof(**item["proof"]),
                                         "origin": tuple(item["origin"]), "target": tuple(item["target"])}))
        return Analysis(parser=data["parser"], entities=[entity(item) for item in data["entities"]],
                        relations=[reference(item) for item in data["relations"]], gaps=data["gaps"],
                        technical_metadata=data.get("technical_metadata", False))

    def analyze(self, source, file, analyze_file, *, source_dependency=None):
        if file.text is None:
            return analyze_file(file, source.kind)
        # Diğer adaptörlerin 02B cache kimliği aynı kalır.
        suffix = Path(file.path).suffix.lower()
        compiler = SOURCE_CODE_COMPILER if suffix in CHANGED_PARSER_SUFFIXES else PREVIOUS_PARSER_COMPILER
        if not source.oracle_metadata and source.kind in {"ddl_export", "git"}:
            if suffix in {".sql", ".ddl", ".pks", ".pkb"} or (suffix == ".json" and Path(file.path).name != "dependencies.json"):
                compiler = COMPILER
        if suffix == ".java" and self.java_condition_evidence:
            compiler = f"{compiler}/{JAVA_CONDITION_CACHE_REVISION}"
        if suffix == ".java" and self.java_import_evidence:
            compiler = f"{compiler}/{JAVA_IMPORT_CACHE_REVISION}"
        dependency = identity(compiler, POLICY, REDACTION, self.dependencies_fingerprint,
                              source.kind, source.component, source.key, sorted(source.scopes))
        if suffix in WEB_SUFFIXES:
            dependency = identity(dependency, "web-static-query-path-v2", "next-app-route-handler-v2")
        if suffix in {".jsx", ".tsx"}:
            dependency = identity(dependency, "jsx-text-ampersand-v1")
        if Path(file.path).name == "dependencies.json":
            dependency = identity(dependency, "oracle-type-dependency-v1")
        if source_dependency is not None:
            dependency = identity(dependency, source_dependency)
        if suffix in {".sql", ".ddl", ".pks", ".pkb"}:
            dependency = identity(dependency, ORACLE_TRIGGER_CACHE_REVISION)
        if source.kind == "odi_export":
            dependency = identity(dependency, "odi-11g-structural-lineage-v6")
        if source.oracle_metadata:
            dependency = identity(dependency, source.oracle_metadata["adapter"], ORACLE_LIVE_CACHE_REVISION, file.status)
        key = identity(self.project_id, dependency, file.path, file.sha256, digest(file.text.encode()))
        self.used.add(key)
        with transaction(self.database) as database:
            record = database.execute(
                "SELECT * FROM artifact_cache WHERE cache_key=? AND project_id=? AND dependency_fingerprint=? "
                "AND policy_version=? AND safe_output_ref=? AND (expires_at IS NULL OR expires_at>?)",
                (key, self.project_id, dependency, POLICY, key + ".json", now()),
            ).fetchone()
        target = self.directory / (key + ".json")
        if record and target.is_file() and not target.is_symlink() and target.stat().st_size <= 32*1024*1024:
            try:
                encoded = target.read_bytes()
                if digest(encoded) == record["output_sha256"]:
                    result = self._load(parse_json(encoded))
                    self.hits += 1
                    return result
            except (TypeError, KeyError, ValueError, OSError):
                pass
        self.misses += 1
        result = analyze_file(file, source.kind)
        encoded = canonical(asdict(result)).encode()
        if len(encoded) > 32*1024*1024 or not (result.entities or result.relations):
            return result
        self.directory.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=self.directory, delete=False) as file_handle:
            staging = Path(file_handle.name)
            try:
                file_handle.write(encoded)
                file_handle.flush()
                os.fsync(file_handle.fileno())
                file_handle.close()
                os.replace(staging, target)
            finally:
                file_handle.close()
                staging.unlink(missing_ok=True)
        with transaction(self.database) as database:
            database.execute(
                "INSERT INTO artifact_cache VALUES (?,?,?,?,?,?,?,NULL) "
                "ON CONFLICT(cache_key) DO UPDATE SET output_sha256=excluded.output_sha256,created_at=excluded.created_at",
                (key, self.project_id, dependency, POLICY, target.name, digest(encoded), now()),
            )
        return result

    def invalidate_missing(self):
        with transaction(self.database) as database:
            stale = database.execute(
                "SELECT cache_key,safe_output_ref FROM artifact_cache WHERE project_id=? AND policy_version=? "
                "AND cache_key NOT IN (SELECT value FROM json_each(?))", (self.project_id, POLICY, json.dumps(sorted(self.used))),
            ).fetchall()
            database.executemany("DELETE FROM artifact_cache WHERE cache_key=?", [(row[0],) for row in stale])
        for key, reference in stale:
            if reference == key + ".json" and len(key) == 64 and all(character in "0123456789abcdef" for character in key):
                (self.directory / reference).unlink(missing_ok=True)
