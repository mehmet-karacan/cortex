import importlib.util
import tempfile
import time
import unittest
from pathlib import Path

from packages.knowledge import open_package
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
