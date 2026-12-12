import os
from contextlib import closing
from pathlib import Path
from secrets import token_bytes

import uvicorn
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from apps.runtime.embedding_query import configured_hybrid
from apps.runtime.server import RuntimeIdentity, http_app
from apps.runtime.tools import Tools
from packages.knowledge.current import CurrentPackage


def serve(project, root, port):
    release = os.environ["CORTEX_EXPECTED_RELEASE"]
    environment = os.environ["CORTEX_ENVIRONMENT"]
    receipt_key = load_pem_public_key(Path(os.environ["CORTEX_RECEIPT_PUBLIC_KEY_FILE"]).read_bytes())
    identity_key = Path(os.environ["CORTEX_JWT_PUBLIC_KEY_FILE"]).read_bytes()
    issuer, audience = os.environ["CORTEX_JWT_ISSUER"], os.environ["CORTEX_JWT_AUDIENCE"]
    hosts = os.environ.get("CORTEX_ALLOWED_HOSTS", f"localhost:{port},127.0.0.1:{port}").split(",")
    origins = os.environ.get("CORTEX_ALLOWED_ORIGINS", "").split(",")
    current = CurrentPackage(root, project, release, environment, receipt_key)
    _manifest, database = current()
    with closing(database):
        pass
    try:
        hybrid = configured_hybrid()
    except (KeyError, ValueError, OSError):
        hybrid = None
        print("Sorgu embedding bağlantısı doğrulanamadı. Sözcüksel erişim hazır.", flush=True)
    service = Tools(current, token_bytes(32), hybrid=hybrid)
    identity = RuntimeIdentity(issuer, audience, identity_key, project)
    app = http_app(service, identity, hosts, [origin for origin in origins if origin])
    uvicorn.run(app, host="127.0.0.1", port=port, proxy_headers=False, access_log=False)
