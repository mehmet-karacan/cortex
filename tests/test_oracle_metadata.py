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

import oracledb
from fastapi.testclient import TestClient

from apps.management import oracle_metadata as oracle
from apps.management.api import Principal, create_app
from apps.management.settings import resolve
from apps.management.pipeline import worker_build
from apps.management.queue import Queue
from apps.management.registry import transaction
from apps.management.source_checks import poll_sources
from apps.management.worker import run_once
from packages.compiler.ingest import inventory_hash
from packages.compiler.oracle import analyze_ddl
from packages.contracts import read_manifest
from packages.contracts.sqlite_schema import create_database
from packages.knowledge import open_package
from tests.test_t13 import ORIGIN, SCOPES, fixture, upload_source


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
        assert offset == 1 and maximum == oracle.MAX_DDL + 1
        return self.text[:maximum]


class OracleFixture:
    version = "19.23.0.0.0"

    def __init__(self, definitions=None):
        self.definitions = dict(DDL if definitions is None else definitions)
        self.calls = []
        self.exited = 0
        self.connection_count = 0
        self.changed = False
        self.inconsistent = False
        self.denied = None
        self.fault = None
        self.inventory_count = 0

    def connect(self, target, password):
        assert target == TARGET and password == PASSWORD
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
        if sql in {oracle.INVENTORY, oracle.SCHEMA_VISIBLE, oracle.GET_DDL, oracle.DEPENDENCIES, oracle.COMMENTS}:
            assert binds["owner"] == "FIXTURE"
        if sql == oracle.INVENTORY:
            self.inventory_count += 1
            kinds = {value for key, value in binds.items() if key.startswith("kind")}
            revision = "2026-12-13T12:00:01" if self.changed or self.inconsistent and self.inventory_count % 2 == 0 else "2026-12-13T12:00:00"
            self.rows = [(kind, name, index, "VALID", revision)
                         for index, (kind, name) in enumerate(self.definitions, 1)
                         if kind in kinds and binds["object_name"] in {None, name}]
        elif sql == oracle.GET_DDL:
            reverse = {value: key for key, value in oracle.TYPES.items()}
            key = reverse[binds["kind"]], binds["object_name"]
            if key == self.denied:
                raise oracledb.DatabaseError(SimpleNamespace(full_code="ORA-31603"))
            self.rows = [(Lob(self.definitions[key]),)]
        elif sql == oracle.DEPENDENCIES:
            key = binds["kind"], binds["object_name"]
            self.rows = [("FIXTURE", "Child", "TABLE", 0)] if key == ("SYNONYM", "Alias") else []
        elif sql == oracle.COMMENTS:
            self.rows = [("ID", "Sentetik kolon açıklaması.")] if binds["object_name"] == "Parent" else []
        elif sql == oracle.SESSION_USER:
            assert not binds
            self.rows = [("FIXTURE",)]
        elif sql == oracle.SCHEMA_VISIBLE:
            self.rows = [(kind,) for kind in sorted({kind for kind, _ in self.definitions})]
        else:
            raise AssertionError("Oracle fixture yalnız sabit metadata sorgularını kabul eder")

    def fetchmany(self, size):
        return self.rows[:size]

    def patch(self):
        stack = ExitStack()
        stack.enter_context(patch.dict(os.environ, {TARGET.secret_ref[4:]: PASSWORD}))
        stack.enter_context(patch.object(oracle, "target_registry", return_value={TARGET.key: TARGET}))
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
        self.assertEqual(response.json()["schemas"], ["FIXTURE"])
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
        _, database = open_package(self.root / "packages" / record["package_id"], "gpu")
        with closing(database) as conn:
            sources = conn.execute("SELECT DISTINCT s.component_id FROM entity e JOIN source_file f ON f.id=e.source_file_id "
                                   "JOIN source_snapshot_item s ON f.source_snapshot_item_id=s.id WHERE e.kind='table'").fetchall()
            self.assertEqual(len(sources), 2)
