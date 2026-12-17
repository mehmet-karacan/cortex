"""Ağ erişimi ayrıca yapılandırılan salt embedding istemcisi."""

import json
import os
import re
import ssl
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPSHandler, HTTPRedirectHandler, ProxyHandler, Request, build_opener

from packages.contracts import parse_json
from packages.knowledge.privacy import PERSONAL_VALUE
from packages.knowledge.vectors import (
    CONTEXT_PREPROCESSING, EMBEDDING_ALIAS, LEGACY_PREPROCESSING, EmbeddingProfile, check_embedding_deployment,
    decode_embedding, hybrid_search,
)


class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_options):
        return None


def _origin(value, *, path_allowed=False):
    if not isinstance(value, str) or any(char.isspace() or ord(char) < 32 for char in value) or "\\" in value:
        raise ValueError("EMBEDDING_ORIGIN_INVALID")
    parts = urlsplit(value)
    if (parts.scheme != "https" or not parts.hostname or parts.username is not None or parts.password is not None
        or parts.query or parts.fragment or not path_allowed and parts.path not in {"", "/"}
        or not re.fullmatch(r"(?:/[a-zA-Z0-9_-]+)*/?", parts.path)):
        raise ValueError("EMBEDDING_ORIGIN_INVALID")
    return parts.hostname, parts.port or 443


def configured_hybrid():
    if os.getenv("CORTEX_RUNTIME_EMBEDDING_ENABLED") != "1":
        return None
    base = os.environ["CORTEX_RUNTIME_EMBEDDING_BASE_URL"]
    allowed = os.environ["CORTEX_RUNTIME_EMBEDDING_ALLOWED_ORIGIN"]
    key = os.environ["CORTEX_RUNTIME_EMBEDDING_API_KEY"]
    if _origin(base, path_allowed=True) != _origin(allowed) or not re.fullmatch(r"[!-~]{1,2048}", key):
        raise ValueError("EMBEDDING_CONNECTION_REJECTED")
    fingerprint = os.environ["CORTEX_RUNTIME_EMBEDDING_FINGERPRINT"]
    alias = os.getenv("CORTEX_RUNTIME_EMBEDDING_MODEL", "Embedding-IT")
    dimensions = int(os.getenv("CORTEX_RUNTIME_EMBEDDING_DIMENSIONS", "1024"))
    if not re.fullmatch(r"[0-9a-f]{64}", fingerprint) or not EMBEDDING_ALIAS.fullmatch(alias) or not 1 <= dimensions <= 8192:
        raise ValueError("EMBEDDING_PROFILE_INVALID")
    context = ssl.create_default_context(cafile=os.getenv("CORTEX_RUNTIME_EMBEDDING_CA_FILE"))
    opener = build_opener(ProxyHandler({}), HTTPSHandler(context=context), RejectRedirects())

    def encode(query):
        if not 1 <= len(query.encode()) <= 1024:
            raise ValueError("EMBEDDING_QUERY_LIMIT")
        request = Request(base.rstrip("/") + "/embeddings",
                          data=json.dumps({"model": alias, "input": [query]}, ensure_ascii=False).encode(),
                          headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                                   "Accept-Encoding": "identity"}, method="POST")
        try:
            with opener.open(request, timeout=2) as reply:
                if reply.status != 200 or reply.headers.get("Content-Encoding", "identity") != "identity":
                    raise ValueError("EMBEDDING_RESPONSE_REJECTED")
                check_embedding_deployment(reply.headers.get("x-litellm-model-id"), fingerprint)
                limit = max(65_536, dimensions * 32)
                data = reply.read(limit + 1)
        except HTTPError as error:
            error.close()
            raise ValueError("EMBEDDING_RESPONSE_REJECTED") from None
        if len(data) > limit:
            raise ValueError("EMBEDDING_RESPONSE_LIMIT")
        try:
            rows = parse_json(data)["data"]
            if len(rows) != 1 or rows[0]["index"] != 0:
                raise ValueError
            return fingerprint, decode_embedding(rows[0]["embedding"], dimensions)
        except (KeyError, TypeError, ValueError, RecursionError):
            raise ValueError("EMBEDDING_RESPONSE_REJECTED") from None

    def search(catalog, query, *options, on_fallback=None):
        if PERSONAL_VALUE.search(query):
            if on_fallback is not None:
                on_fallback("HYBRID_QUERY_POLICY_REJECTED")
            return None
        version = catalog.manifest["provenance"]["model_profile"]["embedding"]["preprocessing_version"]
        version = version if version in {LEGACY_PREPROCESSING, CONTEXT_PREPROCESSING} else LEGACY_PREPROCESSING
        profile = EmbeddingProfile(fingerprint, dimensions, version, "gateway", 1024, alias)
        return hybrid_search(catalog, profile, encode, query, *options, on_fallback=on_fallback)

    return search
