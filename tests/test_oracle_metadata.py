"""Aşama 04A: Oracle sürücüsü yerine kayıtlı, salt metadata oturumu."""
from contextlib import ExitStack, closing
from dataclasses import asdict, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import json
import os
import ssl
import unittest
from unittest.mock import patch

import httpx
import oracledb
from fastapi.testclient import TestClient

from apps.management import oracle_metadata as oracle
from apps.management.api import Principal, create_app
from apps.management.settings import resolve
from apps.management.models import LiteLLM
from apps.management.pipeline import worker_build
from apps.management.publication import require_publishable_coverage
from apps.management.queue import Queue
from apps.management.registry import transaction
from apps.management.source_checks import poll_sources
from apps.management.worker import run_once
from packages.compiler.ingest import inventory_hash
from packages.compiler.oracle import analyze_ddl
from packages.contracts import read_manifest
from packages.contracts.sqlite_schema import create_database
from packages.knowledge import open_package
from tests.test_t13 import ORIGIN, SCOPES, analysis_fixture_reply, fixture, upload_source


CONNECT = oracle._connect
READ_REGISTRY = oracle.target_registry
PASSWORD = "synthetic-oracle-test-only"
TARGET = oracle.Target("oracle-fixture", "gpu", "Oracle Test Hedefi", "oracle.example.test", 2484, "METADATA_TEST",
                       "FIXTURE", ("FIXTURE",), ("192.0.2.20",), "CN=oracle.example.test",
                       "env:CORTEX_ORACLE_TEST_FIXTURE_PASSWORD")
DDL = {
    ("TABLE", "Parent"): 'CREATE TABLE "FIXTURE"."Parent" (ID NUMBER PRIMARY KEY)',
    ("TABLE", "Child"): 'CREATE TABLE "FIXTURE"."Child" (ID NUMBER, CONSTRAINT "fk" FOREIGN KEY (ID) REFERENCES "FIXTURE"."Parent"(ID))',
    ("INDEX", "Test Index"): 'CREATE INDEX "FIXTURE"."Test Index" ON "FIXTURE"."Child"(ID)',
    ("SYNONYM", "Alias"): 'CREATE OR REPLACE SYNONYM "FIXTURE"."Alias" FOR "FIXTURE"."Child"',
    ("PACKAGE", "API"): 'CREATE OR REPLACE PACKAGE FIXTURE.API AS PROCEDURE DO_WORK; END API;',
    ("PACKAGE BODY", "API"): 'CREATE OR REPLACE PACKAGE BODY FIXTURE.API AS PROCEDURE DO_WORK IS BEGIN NULL; END; END API;',
}


class Lob:
    def __init__(self, text):
        self.text = text

    def size(self):
        return len(self.text)

    def read(self, offset, maximum):
        assert 1 <= maximum <= oracle.LOB_CHUNK
        return self.text[offset - 1:offset - 1 + maximum]


class OracleFixture:
    version = "19.23.0.0.0"

    def __init__(self, definitions=None):
        self.definitions = dict(DDL if definitions is None else definitions)
        self.extra_schemas = {}
        self.target = TARGET
        self.calls = []
        self.exited = 0
        self.connection_count = 0
        self.changed = False
        self.inconsistent = False
        self.denied = None
        self.fault = None
        self.inventory_count = 0

    def connect(self, target, password):
        assert target == self.target and password == PASSWORD
        self.connection_count += 1
        if self.fault:
            raise oracledb.DatabaseError(SimpleNamespace(full_code=self.fault))
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.exited += 1

    def cursor(self):
        return self

    def execute(self, sql, binds):
        self.calls.append((sql, binds))
        self.offset = 0
        if sql in {oracle.INVENTORY, oracle.SCHEMA_VISIBLE, oracle.GET_DDL, oracle.DEPENDENCIES, oracle.COMMENTS}:
            assert binds["owner"] in self.target.schemas
        definitions = self.extra_schemas.get(binds.get("owner"), self.definitions)
        if sql == oracle.INVENTORY:
            self.inventory_count += 1
            revision = "2026-12-13T12:00:01" if self.changed or self.inconsistent and self.inventory_count % 2 == 0 else "2026-12-13T12:00:00"
            self.rows = [(kind, name, index, "VALID", revision)
                         for index, (kind, name) in enumerate(definitions, 1)
                         if index > binds["after_id"] and binds["object_name"] in {None, name}][:oracle.PAGE_SIZE]
        elif sql == oracle.GET_DDL:
            reverse = {value: key for key, value in oracle.TYPES.items()}
            key = reverse[binds["kind"]], binds["object_name"]
            if key == self.denied:
                raise oracledb.DatabaseError(SimpleNamespace(full_code="ORA-31603"))
            self.rows = [(Lob(definitions[key]),)]
        elif sql == oracle.DEPENDENCIES:
            key = binds["kind"], binds["object_name"]
            self.rows = [("FIXTURE", "Child", "TABLE", 0)] if key == ("SYNONYM", "Alias") else []
        elif sql == oracle.COMMENTS:
            self.rows = [("ID", "Sentetik kolon açıklaması.")] if binds["object_name"] == "Parent" else []
        elif sql == oracle.SESSION_USER:
            assert not binds
            self.rows = [("FIXTURE",)]
        elif sql == oracle.SCHEMA_VISIBLE:
            self.rows = [(kind,) for kind in sorted({kind for kind, _ in definitions})]
        else:
            raise AssertionError("Oracle fixture yalnız sabit metadata sorgularını kabul eder")

    def fetchmany(self, size):
        rows = self.rows[self.offset:self.offset + size]
        self.offset += len(rows)
        return rows

    def patch(self):
        stack = ExitStack()
        stack.enter_context(patch.dict(os.environ, {TARGET.secret_ref[4:]: PASSWORD}))
        stack.enter_context(patch.object(oracle, "target_registry", side_effect=lambda: {self.target.key: self.target}))
        stack.enter_context(patch.object(oracle, "_connect", side_effect=self.connect))
        return stack


class OracleAcceptance(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.root = Path(root)
        self.db = self.root / "management.sqlite"
        create_database(self.db, "management")
        self.app, self.gpu, self.sky = fixture(self.db, self.root)
        self.client = self.enterContext(TestClient(self.app, base_url=ORIGIN, client=("127.0.0.1", 48000)))
        self.headers = {"origin": ORIGIN, "authorization": "Bearer local-test-both"}
        self.driver = OracleFixture()
        self.enterContext(self.driver.patch())

    def request(self, method, path, *, json=None, project=None, headers=None):
        return self.client.request(method, "/api/v1" + path, headers=self.headers | (headers or {}),
                                   params={"project_id": project or self.gpu}, json=json)

    def profile(self):
        response = self.request("POST", "/oracle/profiles", json={
            "label": "Onaylı deneme", "target_key": TARGET.key, "use_configured_secret": True,
        })
        self.assertEqual(response.status_code, 201, response.text)
        self.assertNotIn(PASSWORD, response.text)
        self.assertNotIn("secret_ref", response.text)
        return response.json()

    def source(self, profile, **scope):
        response = self.request("POST", "/sources/oracle", json={
            "display_name": "Oracle Yapısal Kaynak", "oracle_profile_id": profile["id"],
            "schemas": ["FIXTURE"], "check_minutes": 10,
        } | scope)
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["kind"], "oracle_metadata")
        self.assertEqual(response.json()["schemas"], scope.get("schemas", ["FIXTURE"]))
        return response.json()

    def build(self, *sources):
        with patch("apps.management.pipeline.new_policy", side_effect=AssertionError("Model politikası çağrıldı")), \
             patch("apps.management.pipeline.from_environment", side_effect=AssertionError("Model geçidi çağrıldı")):
            queued = self.request("POST", "/jobs", json={
                "project_id": self.gpu, "source_ids": [source["id"] for source in sources], "build_mode": "reuse_validated_cache",
            })
            self.assertEqual(queued.status_code, 202, queued.text)
            queue = Queue(self.db)
            def execute():
                return run_once(queue, "oracle-fixture", lambda lease, stop: worker_build(queue, self.root, lease, stop))
            if self.driver.inconsistent:
                with self.assertRaisesRegex(ValueError, "^ORACLE_METADATA_CHANGED$"):
                    execute()
            else:
                self.assertTrue(execute())
        job = self.request("GET", "/jobs/" + queued.json()["id"]).json()
        self.assertEqual(self.request("GET", "/jobs/" + job["id"] + "/model-calls").json()["items"], [])
        return job

    def test_immutable_oracle_snapshot_participates_in_both_model_modes(self):
        source = self.source(self.profile(), object_types=["TABLE"], object_name="Parent")
        request = dict(project_id=self.gpu, source_ids=[source["id"]], build_mode="full",
                       reuse_oracle_snapshot=True, structural_only=True)
        self.assertEqual(self.request("POST", "/jobs", json=request).status_code, 409)
        baseline = self.build(source)
        self.assertEqual(baseline["status"], "SUCCEEDED")
        java = upload_source(self.client, self.gpu, b"class Service { int count() { return 1; } }",
                             filename="Service.java", kind="document", component="backend")
        odi = upload_source(self.client, self.gpu, b'<SunopsisExport><Object class="com.sunopsis.dwg.dbobj.SnpPop">'
                            b'<Field name="IPop">1</Field><Field name="PopName">REPLAY_MAPPING</Field>'
                            b'</Object></SunopsisExport>', filename="mapping.xml", kind="odi_export", component="odi")
        calls = []

        def gateway(_profile):
            return LiteLLM(base="https://fixture.invalid", origin="https://fixture.invalid", key="synthetic",
                           transport=httpx.MockTransport(lambda req: analysis_fixture_reply(
                               req, on_call=lambda role, _alias, _args: calls.append(role))))

        queue = Queue(self.db)
        with (patch.dict(os.environ, {"CORTEX_BUILD_MODEL_REVISION": "oracle-replay-fixture"}),
              patch("apps.management.pipeline.from_environment", gateway),
              patch.object(oracle, "_connect", side_effect=AssertionError("Oracle yeniden çağrılmamalı"))):
            for embedding_only in (True, False):
                calls.clear()
                job = self.request("POST", "/jobs", json=request | {
                    "source_ids": [source["id"], java["id"], odi["id"]],
                    "structural_only": False, "embedding_only": embedding_only,
                })
                self.assertEqual(job.status_code, 202, job.text)
                self.assertTrue(run_once(queue, "replay-worker", lambda lease, stop: worker_build(queue, self.root, lease, stop)))
                result = self.request("GET", f"/jobs/{job.json()['id']}").json()
                self.assertEqual(result["status"], "SUCCEEDED", result)
                self.assertIn("vectorize", calls)
                self.assertEqual("analysis" in calls, not embedding_only)
                manifest = read_manifest(self.root / "packages" / result["package_id"] / "manifest.json")
                original = read_manifest(self.root / "packages" / baseline["package_id"] / "manifest.json")
                row = next(item for item in manifest["source_snapshot"]["items"] if "oracle_metadata" in item)
                self.assertEqual(row["content_sha256"], original["source_snapshot"]["items"][0]["content_sha256"])
                self.assertEqual(row["revision"], original["source_snapshot"]["items"][0]["revision"])
                self.assertEqual(row["oracle_metadata"]["frozen_at"],
                                 original["source_snapshot"]["items"][0]["oracle_metadata"]["frozen_at"])
                self.assertEqual(len(manifest["source_snapshot"]["items"]), 3)

            stored = self.root / "snapshots" / (original["source_snapshot"]["items"][0]["content_sha256"] + ".jsonl")
            stored.write_text("{}", encoding="utf-8")
            job = self.request("POST", "/jobs", json=request)
            self.assertEqual(job.status_code, 202)
            with self.assertRaisesRegex(ValueError, "ORACLE_SNAPSHOT_INTEGRITY_FAILED"):
                run_once(queue, "replay-corrupt", lambda lease, stop: worker_build(queue, self.root, lease, stop))

    def test_profile_and_worker_evidence_are_scoped_and_deterministic(self):
        profile = self.profile()
        scope = self.request("POST", f"/oracle/profiles/{profile['id']}/inspect").json()
        self.assertEqual((scope["status"], scope["version"], scope["schemas"]), ("PASS", "19.23.0.0.0", ["FIXTURE"]))
        self.assertEqual(self.request("POST", f"/oracle/profiles/{profile['id']}/inspect", project=self.sky).status_code, 403)
        self.assertEqual(self.request("GET", "/oracle/targets", project=self.sky).json(), {"items": []})
        source = self.source(profile)
        body = {"display_name": "Kesişen kapsam", "oracle_profile_id": profile["id"], "schemas": ["FIXTURE"]}
        for change, status in (({}, 409), ({"schemas": ["SYSTEM"]}, 422), ({"dsn": "other:1521/test"}, 422)):
            self.assertEqual(self.request("POST", "/sources/oracle", json=body | change).status_code, status)
        self.assertEqual(self.request("POST", "/oracle/profiles", json={"label": "Hedef", "target_key": "unknown",
                                                                        "use_configured_secret": True}).status_code, 422)
        for _ in range(2):
            job = self.build(source)
            self.assertEqual(job["status"], "SUCCEEDED", job)
        packages = self.request("GET", "/packages").json()["items"]
        manifests = [read_manifest(self.root / "packages" / row["package_id"] / "manifest.json") for row in packages]
        snapshots = [manifest["source_snapshot"] for manifest in manifests]
        self.assertEqual(len(snapshots), 2)
        self.assertEqual(snapshots[0], snapshots[1])
        self.assertEqual(snapshots[0]["items"][0]["oracle_metadata"]["environment"], "test")
        self.assertTrue(all(not m["compatibility"]["activation_allowed"] for m in manifests))
        _, database = open_package(self.root / "packages" / packages[0]["package_id"], "gpu")
        with closing(database) as conn:
            self.assertEqual(dict(conn.execute("SELECT kind,count(*) FROM entity GROUP BY kind"))["constraint"], 2)
            self.assertEqual(conn.execute("SELECT count(*) FROM relation WHERE kind='depends_on'").fetchone()[0], 3)
            self.assertEqual(conn.execute("SELECT count(*) FROM evidence WHERE excerpt LIKE 'CREATE TABLE %'").fetchone()[0], 2)
            package_paths = [path for path, in conn.execute("SELECT relative_path FROM source_file") if "/package" in path]
            self.assertTrue(any("/package/" in path for path in package_paths))
            self.assertTrue(any("/package_body/" in path for path in package_paths))
        self.assertEqual(self.driver.exited, 2 * self.driver.connection_count)
        with transaction(self.db) as conn:
            self.assertEqual(conn.execute("SELECT kind FROM source_config WHERE id=?", (source["id"],)).fetchone()[0], "ddl_export")
            self.assertIsNone(conn.execute("SELECT 1 FROM oracle_profile WHERE CAST(secret_ref AS TEXT)=?", (PASSWORD,)).fetchone())
        self.assertNotIn(PASSWORD.encode(), self.db.read_bytes())

    def test_inventory_poll_restart_timeout_cancel_and_previous_candidate(self):
        source = self.source(self.profile(), object_types=["TABLE"])
        route = f"/sources/{source['id']}/check"
        self.assertEqual(self.request("POST", route).json()["status"], "NOT_BUILT")
        job = self.build(source)
        self.assertEqual(job["status"], "SUCCEEDED", job)
        package = self.request("GET", "/packages").json()["items"][0]["package_id"]
        ddl_count = sum(sql == oracle.GET_DDL for sql, _ in self.driver.calls)
        self.assertEqual(self.request("POST", route).json()["status"], "UNKNOWN")
        self.driver.changed = True
        clock = lambda: datetime.now(UTC) + timedelta(hours=1)
        poll_sources(Queue(self.db), self.root, clock=clock)
        count = self.driver.connection_count
        poll_sources(Queue(self.db), self.root, clock=clock)
        self.assertEqual(count, self.driver.connection_count)
        self.assertEqual(self.request("GET", "/sources").json()["items"][0]["freshness"]["status"], "POSSIBLY_CHANGED")
        self.assertEqual(ddl_count, sum(sql == oracle.GET_DDL for sql, _ in self.driver.calls))
        self.driver.fault = "DPY-4024"
        self.assertEqual(self.request("POST", route).json()["status"], "ORACLE_TIMEOUT")
        self.driver.fault = "ORA-01031"
        self.assertEqual(self.request("POST", route).json()["status"], "ORACLE_METADATA_DENIED")
        self.driver.fault = None
        stopped = Event()
        stopped.set()
        previous = self.driver.connection_count
        with self.assertRaisesRegex(ValueError, "^ORACLE_CANCELLED$"):
            oracle.acquire(TARGET, PASSWORD, ("FIXTURE",), ("TABLE",), None, stopped)
        self.assertEqual(self.driver.connection_count, previous)
        self.driver.changed = False
        self.driver.inventory_count = 0
        self.driver.inconsistent = True
        failure = self.build(source)
        self.assertEqual((failure["status"], failure["error_code"]), ("FAILED", "ORACLE_METADATA_CHANGED"))
        self.driver.inconsistent = False
        self.driver.denied = ("TABLE", "Child")
        self.assertEqual(self.build(source)["status"], "SUCCEEDED")
        self.assertEqual(self.request("GET", "/catalog/overview").json()["source_scope"], "full")
        self.assertTrue((self.root / "packages" / package / "manifest.json").is_file())
        self.assertEqual(len(self.request("GET", "/jobs").json()["items"]), 3)

    def test_existing_file_migration_target_fence_and_bounded_unavailable_ddl(self):
        old = upload_source(self.client, self.gpu)
        with transaction(self.db) as conn:
            conn.execute("DROP TABLE oracle_profile")
            conn.execute("DELETE FROM management_migration WHERE version=6")
        fixture_app = create_app(self.db, self.root, lambda _: Principal("fixture", SCOPES, {"gpu"}), origin=ORIGIN)
        with TestClient(fixture_app) as client:
            self.assertEqual(client.get("/api/v1/sources", params={"project_id": self.gpu}, headers=self.headers)
                             .json()["items"][0]["id"], old["id"])
        with patch.object(oracle.socket, "getaddrinfo", return_value=[(0, 0, 0, "", ("198.51.100.6", 2484))]):
            with self.assertRaisesRegex(ValueError, "^ORACLE_TARGET_REJECTED$"):
                oracle._approved_address(TARGET)
        self.driver.definitions["TABLE", "Large"] = "x" * (oracle.MAX_DDL + 1)
        self.driver.definitions["PACKAGE BODY", "Hidden"] = "CREATE PACKAGE BODY FIXTURE.HIDDEN WRAPPED secret"
        _, files = oracle.acquire(TARGET, PASSWORD, ("FIXTURE",), ("TABLE", "PACKAGE BODY"), None)
        self.assertTrue({"ORACLE_DDL_LIMIT", "ORACLE_DDL_WRAPPED"} <= {item.status for item in files})
        _, repeated = oracle.acquire(TARGET, PASSWORD, ("FIXTURE",), ("TABLE", "PACKAGE BODY"), None)
        self.assertEqual(inventory_hash(files), inventory_hash(repeated))
        _, single = oracle.acquire(TARGET, PASSWORD, ("FIXTURE",), ("TABLE",), "Parent")
        self.assertEqual(sum(item.path.endswith("/ddl.sql") for item in single), 1)
        self.assertEqual(analyze_ddl(single[0].text, structural_metadata=True).entities[0].name, 'FIXTURE."Parent"')

    def test_full_schema_paging_worker_and_poll(self):
        self.driver.target = replace(TARGET, schemas=("FIXTURE", "SECOND"))
        self.driver.definitions = {
            ("TABLE", f"Object {index:04d}"): f'CREATE TABLE "FIXTURE"."Object {index:04d}" (ID NUMBER)'
            for index in range(901)
        } | {
            ("PACKAGE", "Edge"): 'CREATE PACKAGE FIXTURE."Edge" AS PROCEDURE P; END;',
            ("PACKAGE BODY", "Edge"): 'CREATE PACKAGE BODY FIXTURE."Edge" AS PROCEDURE P IS BEGIN NULL; END; END;',
            ("TYPE", "Excluded Type"): 'CREATE TYPE FIXTURE."Excluded Type" AS OBJECT (ID NUMBER);',
        }
        self.driver.extra_schemas["SECOND"] = {
            ("TABLE", f"Object {index:04d}"): f'CREATE TABLE "SECOND"."Object {index:04d}" (ID NUMBER)'
            for index in range(599)
        }
        source = self.source(self.profile(), schemas=["FIXTURE", "SECOND"])
        self.assertEqual(self.request("POST", f"/sources/{source['id']}/check").json()["status"], "NOT_BUILT")
        self.assertFalse(any(sql == oracle.GET_DDL for sql, _ in self.driver.calls))
        self.assertEqual(self.build(source)["status"], "SUCCEEDED")
        record = self.request("GET", "/packages").json()["items"][0]
        manifest, database = open_package(self.root / "packages" / record["package_id"], "gpu")
        with closing(database) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM entity WHERE kind='table'").fetchone()[0], 1500)
            self.assertEqual(conn.execute("SELECT count(*) FROM source_file WHERE relative_path LIKE '%/ddl.sql'").fetchone()[0], 1502)
        self.assertEqual(sum(sql == oracle.GET_DDL for sql, _ in self.driver.calls), 1502)
        self.assertEqual(manifest["source_snapshot"]["items"][0]["oracle_metadata"]["coverage"], {
            "discovered": 1503, "selected": 1502, "acquired": 1502, "unavailable": 0, "excluded": 1,
        })

    def test_large_clob_and_snapshot_parse_with_end_evidence(self):
        comment = "/*" + " Oracle metadata " * 130_000 + "*/"
        self.assertGreater(len(comment.encode()), 2_000_000)
        self.assertGreater(len(comment.encode()) * 25, 48 * 1024**2)
        self.driver.definitions = {
            ("TABLE", f"T{index}"): f'{comment}\nCREATE TABLE FIXTURE.T{index} (TAIL_COL NUMBER)'
            for index in range(25)
        }
        source = self.source(self.profile())
        self.assertEqual(self.build(source)["status"], "SUCCEEDED")
        record = self.request("GET", "/packages").json()["items"][0]
        _, database = open_package(self.root / "packages" / record["package_id"], "gpu")
        self.assertGreater(sum(path.stat().st_size for path in (self.root / "snapshots").glob("*.jsonl")), 48 * 1024**2)
        with closing(database) as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM entity WHERE kind='column'").fetchone()[0], 25)
            self.assertGreater(conn.execute("SELECT count(*) FROM evidence WHERE excerpt LIKE '%TAIL_COL%'").fetchone()[0], 0)

    def test_small_page_boundaries_optional_rows_and_retry(self):
        self.driver.definitions = {
            ("TABLE", name): f'CREATE TABLE "FIXTURE"."{name}" (ID NUMBER)' for name in ("İki", "iki", "One", "Two", "Three")
        }
        definitions = oracle._acquire_object

        def transient(cursor, guard, row, schemas, missing_body):
            if row[2] == "iki" and not faulted:
                faulted.append(True)
                raise oracledb.DatabaseError(SimpleNamespace(full_code="DPY-4011"))
            return definitions(cursor, guard, row, schemas, missing_body)

        faulted = []
        with patch.object(oracle, "PAGE_SIZE", 2), patch.object(oracle, "_acquire_object", side_effect=transient):
            _, files = oracle.acquire(TARGET, PASSWORD, TARGET.schemas, ("TABLE",), None)
        self.assertEqual(len(files), 5)
        self.assertEqual(len({file.path for file in files}), 5)
        self.assertEqual([binds["after_id"] for sql, binds in self.driver.calls if sql == oracle.INVENTORY], [0, 2, 4] * 2)
        self.assertEqual(sum(sql == oracle.GET_DDL for sql, _ in self.driver.calls), 5)
        self.assertEqual(faulted, [True])

    def test_interrupted_worker_resumes_with_fenced_checkpoints(self):
        source = self.source(self.profile())
        queued = self.request("POST", "/jobs", json={
            "project_id": self.gpu, "source_ids": [source["id"]], "build_mode": "reuse_validated_cache",
        })
        self.assertEqual(queued.status_code, 202)
        job = queued.json()["id"]
        clocks = [datetime.now(UTC)]
        queue = Queue(self.db, clock=lambda: clocks[0])
        original = oracle._acquire_object

        def interrupted(cursor, guard, row, schemas, missing_body):
            if row[3] == 3:
                raise InterruptedError()
            return original(cursor, guard, row, schemas, missing_body)

        first = queue.claim("worker-old", duration=1)
        with patch.object(oracle, "_acquire_object", side_effect=interrupted):
            with self.assertRaises(InterruptedError):
                worker_build(queue, self.root, first, Event())
        self.assertEqual(sum(sql == oracle.GET_DDL for sql, _ in self.driver.calls), 2)
        self.assertEqual(len(list((self.root / "oracle-acquisitions" / "objects").glob("*.json"))), 2)
        self.assertEqual(self.request("GET", "/packages").json()["items"], [])
        clocks[0] += timedelta(seconds=2)
        self.assertIsNone(queue.claim("worker-fence"))
        self.assertEqual(self.request("POST", f"/jobs/{job}/resume").status_code, 202)

        replacement = Queue(self.db, clock=lambda: clocks[0])
        second = replacement.claim("worker-new")
        with self.assertRaisesRegex(RuntimeError, "LEASE_LOST"):
            worker_build(queue, self.root, first, Event())
        worker_build(replacement, self.root, second, Event())
        replacement.finish(second, True)
        self.assertEqual(self.request("GET", f"/jobs/{job}").json()["status"], "SUCCEEDED")
        self.assertEqual(sum(sql == oracle.GET_DDL for sql, _ in self.driver.calls), len(DDL))
        self.assertEqual(self.request("GET", f"/jobs/{job}/model-calls").json()["items"], [])

    def test_one_timed_out_object_reports_partial_and_preserves_previous_package(self):
        source = self.source(self.profile())
        self.assertEqual(self.build(source)["status"], "SUCCEEDED")
        prior = self.request("GET", "/packages").json()["items"][0]["package_id"]
        original = oracle._acquire_object
        timeouts = []

        def slow(cursor, guard, row, schemas, missing_body):
            if row[2] == "Child":
                timeouts.append(cursor.call_timeout)
                raise oracledb.DatabaseError(SimpleNamespace(full_code="DPY-4024"))
            return original(cursor, guard, row, schemas, missing_body)

        with patch.object(oracle, "_acquire_object", side_effect=slow):
            self.assertEqual(self.build(source)["status"], "SUCCEEDED")
        self.assertEqual(timeouts, [8000, 16000, 24000])
        self.assertEqual(self.request("GET", "/catalog/overview").json()["source_scope"], "full")
        records = self.request("GET", "/packages").json()["items"]
        self.assertEqual(len(records), 2)
        pending = next(item for item in records if item["package_id"] != prior)
        self.assertIn("ORACLE_OBJECT_TIMEOUT", pending["blocking_issues"])
        self.assertTrue((self.root / "packages" / prior / "manifest.json").is_file())

    def test_cancel_during_acquisition_prevents_snapshot_and_candidate(self):
        source = self.source(self.profile())
        queued = self.request("POST", "/jobs", json={
            "project_id": self.gpu, "source_ids": [source["id"]], "build_mode": "reuse_validated_cache",
        })
        self.assertEqual(queued.status_code, 202)
        job = queued.json()["id"]
        queue = Queue(self.db)
        original = oracle._acquire_object

        def cancel(cursor, guard, row, schemas, missing_body):
            result = original(cursor, guard, row, schemas, missing_body)
            self.assertEqual(self.request("POST", f"/jobs/{job}/cancel").status_code, 202)
            return result

        with patch.object(oracle, "_acquire_object", side_effect=cancel):
            with self.assertRaisesRegex(ValueError, "ORACLE_CANCELLED"):
                run_once(queue, "oracle-cancel", lambda lease, stop: worker_build(queue, self.root, lease, stop))
        self.assertEqual(self.request("GET", f"/jobs/{job}").json()["status"], "CANCELLED")
        self.assertEqual(self.request("GET", "/packages").json()["items"], [])
        self.assertEqual(list((self.root / "snapshots").glob("*.jsonl")), [])

    def test_comment_redaction_keeps_code_and_source_lines(self):
        ddl = ("CREATE PACKAGE BODY FIXTURE.P AS\n"
               "-- review contact review@sample.invalid\n"
               "PROCEDURE P IS BEGIN NULL; /* note@sample.invalid\nsecond line */ END;\nEND;")
        file = oracle._definition("oracle-live/fixture/ddl.sql", ddl)
        self.assertEqual(file.status, "ORACLE_DDL_COMMENT_REDACTED")
        self.assertEqual(len(file.text), len(ddl))
        self.assertEqual(file.text.count("\n"), ddl.count("\n"))
        self.assertIn("PROCEDURE P IS BEGIN NULL;", file.text)
        self.assertNotIn("sample.invalid", file.text)
        self.assertNotIn("second line", file.text)

    def test_block_comment_marker_in_comment_text_does_not_open_nested_comment(self):
        ddl = "SELECT /* syntax example /* contact@sample.invalid */ 1 FROM DUAL"
        source = oracle._definition("oracle-live/fixture/ddl.sql", ddl)
        self.assertEqual(source.status, "ORACLE_DDL_COMMENT_REDACTED")
        self.assertNotIn("sample.invalid", source.text)
        self.assertIn("1 FROM DUAL", source.text)

    def test_comment_redaction_cannot_hide_protected_code_or_literals(self):
        specimens = (
            "SELECT * FROM APP.T@REMOTE",
            "SELECT * FROM APP.T@REMOTE -- review@sample.invalid",
            "BEGIN EXECUTE IMMEDIATE 'SELECT * FROM APP.T@REMOTE'; END;",
            "BEGIN EXECUTE IMMEDIATE q'[SELECT * FROM APP.T@REMOTE -- marker]'; END;",
            "BEGIN EXECUTE IMMEDIATE nq'!SELECT * FROM APP.T@REMOTE -- marker!'; END;",
            "BEGIN P('value'' -- text@sample.invalid'); END;",
            'SELECT "COLUMN--X@REMOTE" FROM APP.TABLE_NAME',
            "SELECT /*+ DRIVING_SITE(T@REMOTE) */ * FROM APP.TABLE_NAME",
            "SELECT 1 FROM DUAL --+ note@sample.invalid",
            "SELECT 1 FROM DUAL /* note@sample.invalid",
            "SELECT 1 FROM DUAL /* nested /* note@sample.invalid */ comment */",
            "SELECT 1 FROM DUAL -- identified by synthetic@sample.invalid",
            "SELECT 1 FROM DUAL -- password=synthetic@sample.invalid",
        )
        for ddl in specimens:
            with self.subTest(ddl=ddl):
                self.assertIsNone(oracle._definition("oracle-live/fixture/ddl.sql", ddl).text)

    def test_sql_text_comment_redaction_marks_protected_literal_as_partial(self):
        ddl = ("CREATE PACKAGE BODY FIXTURE.P AS\n"
               "PROCEDURE RUN IS BEGIN EXECUTE IMMEDIATE q'[\n"
               "UPDATE FIXTURE.T SET ID=1 /* note@sample.invalid */\n"
               "WHERE ID=0]'; END; END;")
        file = oracle._definition("oracle-live/fixture/ddl.sql", ddl)
        self.assertEqual(file.status, "ORACLE_DDL_SQL_LITERAL_COMMENT_REDACTED")
        self.assertEqual(len(file.text), len(ddl))
        self.assertEqual(file.text.count("\n"), ddl.count("\n"))
        self.assertIn("UPDATE FIXTURE.T SET ID=1", file.text)
        self.assertNotIn("sample.invalid", file.text)
        from packages.compiler.build import analyze
        self.assertIn(file.status, analyze(file, "ddl_export", structural_metadata=True).gaps)

    def test_sql_text_comment_redaction_masks_only_safe_nested_query_block_hints(self):
        ddl = ('BEGIN EXECUTE IMMEDIATE q\'[UPDATE /*+ FULL(@"UPD$1" "T"@"SEL$2") */ '
               'FIXTURE.T SET ID=1]\'; END;')
        file = oracle._definition("oracle-live/fixture/ddl.sql", ddl)
        self.assertEqual(file.status, "ORACLE_DDL_SQL_LITERAL_COMMENT_REDACTED")
        self.assertIn("FIXTURE.T SET ID=1", file.text)
        self.assertNotIn("@", file.text)
        for blocked in (
            ddl.replace("FULL(", "DRIVING_SITE("),
            ddl.replace('"T"@"SEL$2"', '"T"@REMOTE'),
            ddl.replace("FIXTURE.T SET", "FIXTURE.T@REMOTE SET"),
            'UPDATE /*+ FULL(@"SEL$1" T) */ FIXTURE.T SET ID=1',
        ):
            with self.subTest(blocked=blocked):
                self.assertIsNone(oracle._definition("oracle-live/fixture/ddl.sql", blocked).text)

    def test_sql_text_comment_redaction_keeps_live_at_sign_in_literal_blocked(self):
        templates = (
            "q'[SELECT * FROM FIXTURE.T@LINK /* note@sample.invalid */]'",
            "q'[SELECT * FROM FIXTURE.T@ LINK /* note@sample.invalid */]'",
            "q'[SELECT /*+ DRIVING_SITE(T@LINK) */ * FROM FIXTURE.T]'",
            "q'[SELECT '-- note@sample.invalid' FROM DUAL]'",
            "q'[NOT_SQL /* note@sample.invalid */]'",
        )
        for template in templates:
            with self.subTest(template=template):
                ddl = f"BEGIN EXECUTE IMMEDIATE {template}; END;"
                self.assertIsNone(oracle._definition("oracle-live/fixture/ddl.sql", ddl).text)

    def test_worker_persists_sanitized_comments_and_blocks_dynamic_references(self):
        contact = "review@sample.invalid"
        self.driver.definitions["PACKAGE BODY", "API"] = (
            f"CREATE PACKAGE BODY FIXTURE.API AS -- {contact}\n"
            "PROCEDURE DO_WORK IS BEGIN NULL; END; END API;"
        )
        remote = "FIXTURE.PARENT@SYNTHETIC_REMOTE"
        self.driver.definitions["PACKAGE BODY", "REMOTE_API"] = (
            "CREATE PACKAGE BODY FIXTURE.REMOTE_API AS PROCEDURE RUN IS BEGIN "
            f"EXECUTE IMMEDIATE q'[SELECT ID FROM {remote}]'; END; END REMOTE_API;"
        )
        source = self.source(self.profile())
        job = self.build(source)
        self.assertEqual(job["status"], "SUCCEEDED")
        result = self.request("GET", "/packages").json()["items"][0]
        self.assertIn("ORACLE_DDL_SENSITIVE_OR_REMOTE", result["blocking_issues"])
        snapshot, = (self.root / "snapshots").glob("*.jsonl")
        data = snapshot.read_bytes()
        self.assertNotIn(contact.encode(), data)
        self.assertNotIn(remote.encode(), data)
        self.assertIn(b"PROCEDURE DO_WORK IS BEGIN NULL", data)
        self.assertIn(b"ORACLE_DDL_COMMENT_REDACTED", data)
        for artifact in (self.root / "oracle-acquisitions" / "objects").glob("*.json"):
            data = artifact.read_bytes()
            self.assertNotIn(contact.encode(), data)
            self.assertNotIn(remote.encode(), data)

    def test_approved_scope_excludes_only_the_bound_package_body(self):
        target = self.driver.target
        with oracle.session(target, PASSWORD) as (cursor, guard, _):
            rows = oracle._rows(cursor, guard, oracle.INVENTORY, {
                "owner": target.schemas[0], "object_name": "API", "after_id": 0,
            }, oracle.PAGE_SIZE)
        entry = next((target.schemas[0], *row) for row in rows if row[0] == "PACKAGE BODY")
        self.driver.target = replace(target, approved_scope_exclusions=(oracle.package_body_scope_key(entry),))
        self.assertNotEqual(target.fingerprint, self.driver.target.fingerprint)
        self.assertNotIn("approved_scope_exclusions", self.driver.target.public())

        source = self.source(self.profile())
        job = self.build(source)
        self.assertEqual(job["status"], "SUCCEEDED")
        packages = self.request("GET", "/packages").json()["items"]
        manifest, database = open_package(self.root / "packages" / packages[0]["package_id"], "gpu")
        database.close()
        self.assertEqual(manifest["source_snapshot"]["items"][0]["oracle_metadata"]["coverage"]["approved_exclusions"], 1)
        calls = [binds for statement, binds in self.driver.calls if statement == oracle.GET_DDL]
        self.assertTrue(any(row["kind"] == "PACKAGE_SPEC" for row in calls))
        self.assertFalse(any(row["kind"] == "PACKAGE_BODY" for row in calls))
        self.assertNotIn("ORACLE_PACKAGE_BODY_NOT_VISIBLE", packages[0]["blocking_issues"])

        self.driver.changed = True
        _, files = oracle.acquire(self.driver.target, PASSWORD, target.schemas, ("PACKAGE", "PACKAGE BODY"), None)
        self.assertTrue(any("/package_body/" in definition.path for definition in files))

    def test_private_profile_rotation_and_tcps_connection_keywords(self):
        private = self.root / "profile"
        private.mkdir()
        with patch.dict(os.environ, {"LOCALAPPDATA": str(private)}):
            profile = self.profile()
            route = f"/oracle/profiles/{profile['id']}"
            body = {"label": profile["label"], "target_key": TARGET.key, "expected_version": profile["resource_version"]}
            self.assertEqual(self.request("PUT", route, json=body | {"expected_version": 9, "password": PASSWORD}).status_code, 409)
            saved = self.request("PUT", route, json=body | {"password": PASSWORD})
            self.assertEqual(saved.status_code, 200, saved.text)
            self.assertEqual(saved.json()["resource_version"], 2)
            self.assertNotIn(PASSWORD, saved.text)
            self.assertEqual(resolve("env:CORTEX_ORACLE_" + profile["id"].replace("-", "").upper() + "_PASSWORD"), PASSWORD)
            self.assertEqual(self.request("POST", route + "/inspect").json()["status"], "PASS")

        saved_connect = self.enterContext(patch.object(oracledb, "connect"))
        with patch.object(oracle, "_approved_address", return_value=TARGET.addresses[0]), \
             patch.object(oracle, "settings_values", return_value={"PI_ORACLE_CA_BUNDLE": None}):
            CONNECT(TARGET, PASSWORD)
        options = saved_connect.call_args.kwargs
        self.assertEqual((options["protocol"], options["host"], options["service_name"]),
                         ("tcps", TARGET.addresses[0], TARGET.service))
        self.assertEqual(options["ssl_server_cert_dn"], TARGET.cert_dn)
        self.assertTrue(options["ssl_server_dn_match"])
        self.assertEqual(options["ssl_context"].verify_mode, ssl.CERT_REQUIRED)
        self.assertNotIn("dsn", options)
        self.assertNotIn("mode", options)
        self.assertNotIn(PASSWORD.encode(), self.db.read_bytes())

    def test_operator_tcp_target_uses_bound_network_without_tls_options(self):
        configured = asdict(replace(TARGET, protocol="tcp", cert_dn=None))
        registry = self.root / "approved-targets.json"
        registry.write_text(json.dumps([configured]), encoding="utf-8")
        with patch.object(oracle, "settings_values", return_value={"PI_ORACLE_TARGETS_FILE": str(registry)}), \
             patch.object(oracle, "verify_private"):
            target = READ_REGISTRY()[TARGET.key]
            self.assertEqual(target.public()["protocol"], "tcp")
            self.assertNotEqual(target.fingerprint, TARGET.fingerprint)
            registry.write_text(json.dumps([configured | {"cert_dn": TARGET.cert_dn}]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "^ORACLE_TARGET_REGISTRY_INVALID$"):
                READ_REGISTRY()
            registry.write_text(json.dumps([configured]), encoding="utf-8")
            (registry.parent / ".git").write_text("gitdir: fixture", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "^ORACLE_TARGET_REGISTRY_INVALID$"):
                READ_REGISTRY()
        with patch.object(oracle, "_approved_address", return_value=TARGET.addresses[0]) as address, \
             patch.object(oracle, "settings_values", side_effect=AssertionError("TCP reads no TLS configuration")), \
             patch.object(oracledb, "connect") as connect:
            CONNECT(target, PASSWORD)
        address.assert_called_once_with(target)
        self.assertEqual(connect.call_args.kwargs, dict(
            user=TARGET.username, password=PASSWORD, host=TARGET.addresses[0],
            port=TARGET.port, service_name=TARGET.service, protocol="tcp", tcp_connect_timeout=8, retry_count=0,
        ))

    def test_untrusted_target_registry_and_separate_snapshot_evidence(self):
        private = self.root / "targets.json"
        configured = asdict(TARGET)
        private.write_text(json.dumps([configured | {"environment": "prod"}]), encoding="utf-8")
        with patch.object(oracle, "settings_values", return_value={"PI_ORACLE_TARGETS_FILE": str(private)}), \
             patch.object(oracle, "verify_private"):
            with self.assertRaisesRegex(ValueError, "^ORACLE_TARGET_REGISTRY_INVALID$"):
                READ_REGISTRY()

        old = upload_source(self.client, self.gpu, DDL["TABLE", "Parent"].encode(), filename="old.sql")
        live = self.source(self.profile(), object_types=["TABLE"], object_name="Parent")
        job = self.build(old, live)
        self.assertEqual(job["status"], "SUCCEEDED", job)
        record = self.request("GET", "/packages").json()["items"][0]
        self.assertIn("ORACLE_SNAPSHOT_SCOPE_OVERLAP", record["blocking_issues"])
        manifest, database = open_package(self.root / "packages" / record["package_id"], "gpu")
        with self.assertRaisesRegex(ValueError, "PACKAGE_COVERAGE_BLOCKED"):
            require_publishable_coverage(manifest)
        with closing(database) as conn:
            sources = conn.execute("SELECT DISTINCT s.component_id FROM entity e JOIN source_file f ON f.id=e.source_file_id "
                                   "JOIN source_snapshot_item s ON f.source_snapshot_item_id=s.id WHERE e.kind='table'").fetchall()
            self.assertEqual(len(sources), 2)
