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
from packages.knowledge import open_package
from packages.knowledge.current import CurrentPackage


def run(root, package, *, candidate_project=None):
    project = candidate_project or "gpu"
    identity_key = Ed25519PrivateKey.generate()
    issuer, audience = "https://fixture.invalid", "http://testserver/mcp"
    identity = RuntimeIdentity(issuer, audience, identity_key.public_key(), project, algorithm="EdDSA")
    access = jwt.encode(dict(sub="pilot", iss=issuer, aud=audience, exp=int(time.time()) + 60,
                             scope=f"project:{project} catalog:read catalog:source.read"), identity_key, algorithm="EdDSA")
    expected_table, expected_excerpt = "GPU.DEMO", "TABLE GPU.DEMO"
    if candidate_project:
        from contextlib import closing

        def current():
            return open_package(root / "packages" / package, project)

        _, db = current()
        with closing(db):
            expected_table = db.execute("SELECT e.qualified_name FROM entity e JOIN relation r ON r.from_entity_id=e.id "
                                        "WHERE e.kind='table' AND r.kind='contains' AND e.qualified_name NOT LIKE '%\"%' "
                                        "GROUP BY e.qualified_name HAVING count(DISTINCT e.id)=1 "
                                        "ORDER BY min(e.id) LIMIT 1").fetchone()[0]
            expected_excerpt = "TABLE " + expected_table
    else:
        receipt_key = load_pem_public_key((root / "receipt.pem").read_bytes())
        current = CurrentPackage(root / "runtime", project, "local-app", "local-test", receipt_key)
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
        assert status["data"]["serving_status"] == ("degraded" if candidate_project else "ready")
        search = call("search_catalog", {"query": expected_table, "kinds": ["table"]})
        entity = search["data"]["items"][0]["entity_id"]
        result = call("get_entity", {"entity_id": entity})
        assert result["data"]["entity"]["qualified_name"] == expected_table
        evidence = result["data"]["entity"]["evidence_ids"]
        assert call("get_evidence", {"evidence_ids": evidence})["evidence"][0]["excerpt"] == expected_excerpt
        graph = call("get_relations", {"entity_id": entity})
        assert graph["data"]["relations"][0]["kind"] == "contains"


if __name__ == "__main__":
    run(Path(sys.argv[1]), sys.argv[2], candidate_project=sys.argv[3] if len(sys.argv) > 3 else None)
