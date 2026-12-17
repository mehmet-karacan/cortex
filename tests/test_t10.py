import importlib.util
import json
import sqlite3
import tempfile
import time
import unittest
from contextlib import closing
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from packages.knowledge import file_digest, open_package
from tests.fixture_package import create_fixture


@unittest.skipUnless(importlib.util.find_spec("fastmcp"), "İzole runtime bağımlılıkları gerekiyor.")
class McpTests(unittest.TestCase):
    def setUp(self):
        import jwt
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from starlette.testclient import TestClient

        from apps.runtime.server import RuntimeIdentity, http_app
        from apps.runtime.tools import Tools

        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        path = Path(scratch.name) / "package"
        create_fixture(path)
        self.package_path = path
        key = Ed25519PrivateKey.generate()
        claims = dict(sub="test-subject", iss="https://test-issuer.invalid", aud="http://testserver/mcp",
                      scope="catalog:read catalog:source.read project:gpu", exp=int(time.time()+120))
        self.token = lambda **updates: jwt.encode(claims | updates, key, algorithm="EdDSA")
        service = Tools(lambda: open_package(path, "gpu"), b"synthetic-key-for-wire-tests-only")
        identity = RuntimeIdentity(claims["iss"], claims["aud"], key.public_key(), "gpu", algorithm="EdDSA")
        client = TestClient(http_app(service, identity, ["testserver"], ["http://testserver"]))
        self.client = client.__enter__()
        self.addCleanup(client.__exit__, None, None, None)
        self.service = service

    def post(self, method, params=None, headers=None):
        fields = {"jsonrpc": "2.0", "id": 1, "method": method}
        if params is not None:
            fields["params"] = params
        base = {"accept": "application/json, text/event-stream", "mcp-protocol-version": "2025-11-25",
                "authorization": f"Bearer {self.token()}"}
        return self.client.post("/mcp", json=fields, headers=base | (headers or {}))

    def test_initialize_list_and_structured_call(self):
        initialized = self.post("initialize", {
            "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "local-test", "version": "1"}
        })
        self.assertEqual(initialized.json()["result"]["protocolVersion"], "2025-11-25")
        listing = self.post("tools/list").json()["result"]["tools"]
        self.assertEqual({tool["name"] for tool in listing},
                         {"get_catalog_status", "search_catalog", "get_entity", "get_relations", "get_evidence"})
        for name, arguments in [
            ("get_catalog_status", {}), ("search_catalog", {"query": "nightly"}),
            ("get_entity", {"entity_id": "missing"}), ("get_relations", {"entity_id": "missing"}),
            ("get_evidence", {"evidence_ids": ["missing"]}),
        ]:
            with self.subTest(name=name):
                output = self.post("tools/call", dict(name=name, arguments=arguments)).json()["result"]
                data = output["structuredContent"]
                self.assertEqual(data["project_id"], "gpu")
                if name in {"get_catalog_status", "search_catalog"}:
                    self.assertIsNone(data["error"])
                else:
                    self.assertEqual(data["error"]["code"], "NOT_FOUND_OR_FORBIDDEN")

    def test_auth_host_origin_scope_and_strict_input(self):
        self.assertEqual(self.post("tools/list", headers={"authorization": "Bearer invalid"}).status_code, 401)
        self.assertEqual(self.post("tools/list", headers={
            "authorization": f"Bearer {self.token(aud='https://wrong.invalid')}"
        }).status_code, 401)
        self.assertEqual(self.post("tools/list", headers={
            "authorization": f"Bearer {self.token(exp=10)}"
        }).status_code, 401)
        self.assertEqual(self.post("tools/list", headers={
            "authorization": f"Bearer {self.token(scope='catalog:read project:sky')}"
        }).status_code, 403)
        self.assertIn(self.post("tools/list", headers={"host": "wrong.invalid"}).status_code, {400, 403, 421})
        self.assertEqual(self.post("tools/list", headers={"origin": "https://wrong.invalid"}).status_code, 403)
        result = self.post("tools/call", dict(name="search_catalog", arguments={"query": "x", "sql": "select 1"})).json()
        self.assertTrue("error" in result or result["result"]["isError"])

    def test_expected_package_and_cursor_binding(self):
        scopes = {"catalog:read", "project:gpu"}
        result = self.service.execute("search_catalog", {"query": "x", "expected_package_id": "old"}, "test", scopes)
        self.assertEqual(result["error"]["code"], "PACKAGE_MISMATCH")
        result = self.service.execute("search_catalog", {"query": "x", "cursor": "fake"}, "test", scopes)
        self.assertEqual(result["error"]["code"], "CURSOR_INVALID")

    def test_role_fields_and_unregistered_tools_do_not_open_the_package(self):
        with patch.object(self.service, "package") as open_catalog:
            rejected = self.post("tools/call", {"name": "get_entity", "arguments": {
                "entity_id": "dummy", "role": "admin", "allowed_scopes": ["catalog:restricted"],
            }}).json()
            self.assertTrue("error" in rejected or rejected["result"]["isError"])
            for name in ("execute_sql", "run_shell", "fetch_url"):
                rejected = self.post("tools/call", {"name": name, "arguments": {}}).json()
                self.assertTrue("error" in rejected or rejected["result"]["isError"])
            open_catalog.assert_not_called()

    def test_runtime_embedding_requires_own_opt_in_and_rejects_wrong_origin(self):
        from apps.runtime.embedding_query import configured_hybrid

        with patch.dict("os.environ", {"LITELLM_API_KEY": "synthetic-management"}, clear=True):
            self.assertIsNone(configured_hybrid())
        with patch.dict("os.environ", {
            "CORTEX_RUNTIME_EMBEDDING_ENABLED": "1", "CORTEX_RUNTIME_EMBEDDING_API_KEY": "synthetic-embedding-only",
            "CORTEX_RUNTIME_EMBEDDING_BASE_URL": "https://wrong.example.test",
            "CORTEX_RUNTIME_EMBEDDING_ALLOWED_ORIGIN": "https://approved.example.test",
            "CORTEX_RUNTIME_EMBEDDING_FINGERPRINT": "a" * 64,
        }, clear=True):
            with self.assertRaisesRegex(ValueError, "EMBEDDING_CONNECTION_REJECTED"):
                configured_hybrid()

    def test_explicit_hybrid_requires_embedding_and_auto_uses_lexical_fallback(self):
        scopes = {"catalog:read", "project:gpu"}
        request = {"query": "nightly", "limit": 1}
        self.assertEqual(self.service.execute("search_catalog", request | {"search_mode": "hybrid"},
                                             "test", scopes)["error"]["code"], "DEPENDENCY_UNAVAILABLE")

        def offline(_catalog, *_options, on_fallback):
            on_fallback("HYBRID_QUERY_FAILED")
            return None

        self.service.hybrid = offline
        result = self.service.execute("search_catalog", request, "test", scopes)
        self.assertIsNone(result["error"])
        self.assertEqual(result["data"]["mode_used"], "lexical")
        self.assertEqual(result["warnings"][0]["code"], "HYBRID_QUERY_FAILED")

    def test_runtime_embedding_rejects_wrong_or_missing_deployment_before_reading_payload(self):
        from apps.runtime.embedding_query import configured_hybrid

        name = "deployment-a"
        fingerprint = sha256(name.encode()).hexdigest()
        settings = {
            "CORTEX_RUNTIME_EMBEDDING_ENABLED": "1", "CORTEX_RUNTIME_EMBEDDING_API_KEY": "synthetic",
            "CORTEX_RUNTIME_EMBEDDING_BASE_URL": "https://approved.example.test",
            "CORTEX_RUNTIME_EMBEDDING_ALLOWED_ORIGIN": "https://approved.example.test",
            "CORTEX_RUNTIME_EMBEDDING_FINGERPRINT": fingerprint,
        }
        catalog = SimpleNamespace(manifest={"provenance": {"model_profile": {
            "embedding": {"preprocessing_version": "proof-title-body-utf8-v1"}}}})
        with patch.dict("os.environ", settings, clear=True), \
                patch("apps.runtime.embedding_query.ssl.create_default_context"), \
                patch("apps.runtime.embedding_query.build_opener") as opener, \
                patch("apps.runtime.embedding_query.hybrid_search",
                      side_effect=lambda _catalog, _profile, encode, query, **_options: encode(query)):
            hybrid = configured_hybrid()
            for deployment in (name, "deployment-b", None):
                with self.subTest(deployment=deployment):
                    reply = MagicMock(status=200, headers={"x-litellm-model-id": deployment} if deployment else {})
                    reply.read.return_value = json.dumps({"data": [{"index": 0, "embedding": [1] * 1024}]}).encode()
                    opener.return_value.open.return_value.__enter__.return_value = reply
                    if deployment == name:
                        actual, vector = hybrid(catalog, "test")
                        self.assertEqual((actual, len(vector)), (fingerprint, 1024))
                    else:
                        with self.assertRaisesRegex(ValueError, "^EMBEDDING_DEPLOYMENT_MISMATCH$"):
                            hybrid(catalog, "test")
                        reply.read.assert_not_called()

    def test_embedding_uses_only_its_service_credential(self):
        from apps.runtime.embedding_query import configured_hybrid

        settings = {
            "CORTEX_RUNTIME_EMBEDDING_ENABLED": "1", "CORTEX_RUNTIME_EMBEDDING_API_KEY": "synthetic-model-key",
            "CORTEX_RUNTIME_EMBEDDING_BASE_URL": "https://approved.example.test",
            "CORTEX_RUNTIME_EMBEDDING_ALLOWED_ORIGIN": "https://approved.example.test",
            "CORTEX_RUNTIME_EMBEDDING_FINGERPRINT": "a" * 64,
        }

        def emulate_hybrid(_catalog, _profile, encode, query, *_options, on_fallback):
            try:
                encode(query)
            except TimeoutError:
                on_fallback("HYBRID_QUERY_FAILED")

        user_token = self.token()
        with (patch.dict("os.environ", settings, clear=True),
              patch("apps.runtime.embedding_query.ssl.create_default_context"),
              patch("apps.runtime.embedding_query.build_opener") as opener,
              patch("apps.runtime.embedding_query.hybrid_search", side_effect=emulate_hybrid)):
            opener.return_value.open.side_effect = TimeoutError
            self.service.hybrid = configured_hybrid()
            response = self.post("tools/call", {"name": "search_catalog", "arguments": {"query": "example"}},
                                 headers={"authorization": "Bearer " + user_token})
            self.assertEqual(response.json()["result"]["structuredContent"]["data"]["mode_used"], "lexical")
            request = opener.return_value.open.call_args.args[0]
            self.assertEqual(request.get_header("Authorization"), "Bearer synthetic-model-key")
            self.assertNotIn(user_token, request.data.decode())
            self.assertNotIn(user_token, str(request.header_items()))

    def test_personal_query_stays_local_and_plain_technical_query_can_use_hybrid(self):
        from apps.runtime.embedding_query import configured_hybrid

        settings = {
            "CORTEX_RUNTIME_EMBEDDING_ENABLED": "1", "CORTEX_RUNTIME_EMBEDDING_API_KEY": "synthetic",
            "CORTEX_RUNTIME_EMBEDDING_BASE_URL": "https://approved.example.test",
            "CORTEX_RUNTIME_EMBEDDING_ALLOWED_ORIGIN": "https://approved.example.test",
            "CORTEX_RUNTIME_EMBEDDING_FINGERPRINT": "a" * 64,
        }
        scopes = {"catalog:read", "project:gpu"}
        personal = {"query": "SENTETIK_PII_CANARY@example.invalid", "limit": 1}
        with (patch.dict("os.environ", settings, clear=True),
              patch("apps.runtime.embedding_query.ssl.create_default_context"),
              patch("apps.runtime.embedding_query.build_opener") as opener,
              patch("apps.runtime.embedding_query.hybrid_search", return_value=([], False)) as hybrid):
            self.service.hybrid = configured_hybrid()
            local = self.service.execute("search_catalog", personal, "test", scopes)
            self.assertEqual(local["data"]["mode_used"], "lexical")
            self.assertEqual(local["warnings"][0]["code"], "HYBRID_QUERY_POLICY_REJECTED")
            strict = self.service.execute("search_catalog", personal | {"search_mode": "hybrid"}, "test", scopes)
            self.assertEqual(strict["error"]["code"], "DEPENDENCY_UNAVAILABLE")
            hybrid.assert_not_called()
            opener.return_value.open.assert_not_called()
            technical = self.service.execute("search_catalog", {"query": "SQL OR ifadesi ne yapar"},
                                             "test", scopes)
            self.assertEqual(technical["data"]["mode_used"], "hybrid")
            hybrid.assert_called_once()

    def test_hybrid_cursor_keeps_mode_and_reports_failed_page(self):
        scopes = {"catalog:read", "project:gpu"}
        settings = {"query": "nightly", "limit": 1, "search_mode": "hybrid"}
        offsets = []
        manifest_path = self.package_path / "manifest.json"
        db_path = self.package_path / "knowledge.sqlite"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        policy = next(row["id"] for row in manifest["security"]["visibility_policies"]
                      if set(row["requires_all"]).issubset(scopes))
        source = manifest["source_snapshot"]["items"][0]["source_key"]
        with closing(sqlite3.connect(db_path)) as db, db:
            db.execute("INSERT INTO source_file VALUES (?,?,?,?,?,?,?,?,?)",
                       ("test-file", source, policy, "test.sql", "a"*64, "fixture", "1", "sql", "PARSED"))
            db.execute("INSERT INTO entity VALUES (?,?,?,?,?,?,?,?,?)",
                       ("test-entity", "test-file", policy, "table", "A.B", "A.B", "B", "{}", "VERIFIED"))
        manifest["artifacts"]["knowledge"].update(sha256=file_digest(db_path), bytes=db_path.stat().st_size)
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        def hybrid(catalog, query, kinds, components, limit, offset, on_fallback=None):
            offsets.append(offset)
            if offset:
                on_fallback("HYBRID_QUERY_FAILED")
                return None
            return catalog.browse(components, kinds, limit), True

        self.service.hybrid = hybrid
        first = self.service.execute("search_catalog", settings, "test", scopes)
        self.assertEqual(first["data"]["mode_used"], "hybrid")
        self.assertIsNotNone(first["next_cursor"])
        failed = self.service.execute("search_catalog", settings | {"cursor": first["next_cursor"]}, "test", scopes)
        self.assertEqual(failed["error"]["code"], "DEPENDENCY_UNAVAILABLE")
        self.assertEqual(offsets, [0, 1])
