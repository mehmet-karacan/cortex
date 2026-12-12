"""İzole runtime ile sentetik yerel uçtan uca pilot."""
import sys
import time
from pathlib import Path

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from starlette.testclient import TestClient

from apps.runtime.server import RuntimeIdentity, http_app
from apps.runtime.tools import Tools
from packages.knowledge.current import CurrentPackage


def run(root, package):
    receipt_key = load_pem_public_key((root / "receipt.pem").read_bytes())
    identity_key = Ed25519PrivateKey.generate()
    issuer, audience = "https://fixture.invalid", "http://testserver/mcp"
    identity = RuntimeIdentity(issuer, audience, identity_key.public_key(), "gpu", algorithm="EdDSA")
    access = jwt.encode(dict(sub="pilot", iss=issuer, aud=audience, exp=int(time.time()) + 60,
                             scope="project:gpu catalog:read catalog:source.read"), identity_key, algorithm="EdDSA")
    current = CurrentPackage(root / "runtime", "gpu", "local-app", "local-test", receipt_key)
    app = http_app(Tools(current, b"temporary-pilot-cursor-key-only-32"), identity, ["testserver"], [])
    headers = {"accept": "application/json, text/event-stream", "authorization": "Bearer " + access,
               "mcp-protocol-version": "2025-11-25"}
    with TestClient(app, headers=headers) as client:
        def call(name, arguments):
            response = client.post("/mcp", json=dict(
                jsonrpc="2.0", id=1, method="tools/call",
                params=dict(name=name, arguments=arguments | {"expected_package_id": package}),
            ))
            assert response.status_code == 200
            data = response.json()["result"]["structuredContent"]
            assert data["error"] is None, data["error"]
            return data

        status = call("get_catalog_status", {})
        assert status["data"]["serving_status"] == "ready"
        search = call("search_catalog", {"query": "GPU.DEMO", "kinds": ["table"]})
        entity = search["data"]["items"][0]["entity_id"]
        result = call("get_entity", {"entity_id": entity})
        assert result["data"]["entity"]["qualified_name"] == "GPU.DEMO"
        evidence = result["data"]["entity"]["evidence_ids"]
        assert call("get_evidence", {"evidence_ids": evidence})["evidence"][0]["excerpt"] == "TABLE GPU.DEMO"
        graph = call("get_relations", {"entity_id": entity})
        assert graph["data"]["relations"][0]["kind"] == "contains"


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2])
