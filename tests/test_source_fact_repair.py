import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from apps.management.source_fact_repair import resolve_source_facts
from packages.compiler.build import Source, build_package
from packages.compiler.ingest import SourceFile, digest


class SourceFactRepairTests(unittest.TestCase):
    def test_exact_sql_and_java_conditions_preserve_unresolved_targets(self):
        java = "package demo; class Service { boolean check(int value) { if (value >= 5) return false; return true; } }"
        table = "CREATE TABLE APP.ORDERS (ID NUMBER);"
        ddl = "CREATE OR REPLACE FORCE EDITIONABLE VIEW APP.ACTIVE_ROWS (ID) AS\nSELECT t.ID FROM APP.ORDERS t WHERE t.ID > 5;"
        sources = [Source("backend", "document", "backend", "fixture", (SourceFile("Service.java", digest(java.encode()), java, "ACCEPTED"),), ("catalog:read",)),
                   Source("ddl", "ddl_export", "db", "fixture", (SourceFile("table.sql", digest(table.encode()), table, "ACCEPTED"),
                          SourceFile("view.sql", digest(ddl.encode()), ddl, "ACCEPTED")), ("catalog:read",), namespace="fixture")]
        with TemporaryDirectory() as directory:
            package = Path(directory) / "package"
            build_package(package, "gpu", "fixture", sources)
            with closing(sqlite3.connect(package / "knowledge.sqlite")) as database:
                java_entity, condition = database.execute("SELECT l.entity_id,l.evidence_id FROM entity_evidence l JOIN evidence e ON e.id=l.evidence_id "
                    "WHERE json_extract(e.locator_json,'$.context_kind')='java_condition'").fetchone()
                view, sql = database.execute("SELECT r.from_entity_id,l.evidence_id FROM relation r JOIN relation_evidence l ON l.relation_id=r.id "
                    "JOIN evidence e ON e.id=l.evidence_id JOIN entity a ON a.id=r.from_entity_id "
                    "WHERE a.kind='view' AND json_extract(e.locator_json,'$.sql_start') IS NOT NULL LIMIT 1").fetchone()
                def unit(identifier, kind, entity, proof, reason="ANALYSIS_OUTPUT_SHAPE"):
                    return {"id": identifier,"kind": kind,"state": "OPEN","reason": reason,"entities": [entity],"evidence_ids": [proof]}
                index = {"batches": [{"component":"backend","units":[unit("java","backend_class",java_entity,condition),
                    unit("uncertain","backend_class",java_entity,condition,"UNRESOLVED_TARGET")]},
                    {"component":"db","units":[unit("sql","view",view,sql)]}]}
                completed, count, metadata = resolve_source_facts(database, index, sources)
                self.assertEqual(completed, {"java", "sql"})
                self.assertGreaterEqual(count, 3)
                self.assertEqual(metadata, 0)
                verified = database.execute("SELECT c.body FROM chunk c JOIN entity e ON e.id=c.entity_id WHERE e.kind='business_rule' "
                                            "AND e.verification_status='VERIFIED'").fetchall()
                self.assertTrue(any("value >= 5" in row[0] for row in verified))
                self.assertTrue(any("ID > 5" in row[0] for row in verified))
