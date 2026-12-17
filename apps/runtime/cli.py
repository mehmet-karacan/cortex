from secrets import token_bytes

import uvicorn

from apps.runtime.embedding_query import configured_hybrid
from apps.runtime.server import local_http_app
from apps.runtime.tools import Tools
from packages.knowledge.standalone import StandalonePackage


def serve(project, path, port):
    try:
        hybrid = configured_hybrid()
    except (KeyError, ValueError, OSError):
        hybrid = None
        print("Sorgu embedding bağlantısı doğrulanamadı. Sözcüksel erişim hazır.", flush=True)
    with StandalonePackage(path, project) as current:
        service = Tools(current, token_bytes(32), hybrid=hybrid)
        uvicorn.run(local_http_app(service, port), host="127.0.0.1", port=port,
                    proxy_headers=False, access_log=False)
