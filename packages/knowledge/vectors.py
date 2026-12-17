"""Aynı vektör uzayına bağlı normalize float32-le değerler."""
import json
import base64
import hashlib
import hmac
import binascii
import math
import re
import struct
import time
from heapq import nsmallest
from dataclasses import dataclass

from packages.knowledge.catalog import ACL, oracle_key


LEGACY_PREPROCESSING = "proof-title-body-utf8-v1"
CONTEXT_PREPROCESSING = "evidence-context-title-body-utf8-v1"
EMBEDDING_ALIAS = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,125}")
MAX_SCAN_VECTORS = 100_000
MAX_SCAN_COMPONENTS = 100_000_000
MAX_SCAN_CPU_SECONDS = 5
MAX_SCAN_WALL_SECONDS = 7


def check_embedding_deployment(observed, expected_sha256):
    if (not isinstance(observed, str) or not observed or len(observed) > 256
        or any(not 33 <= ord(char) <= 126 for char in observed)
        or not hmac.compare_digest(hashlib.sha256(observed.encode("ascii")).hexdigest(), expected_sha256)):
        raise ValueError("EMBEDDING_DEPLOYMENT_MISMATCH")


@dataclass(frozen=True)
class EmbeddingProfile:
    fingerprint: str
    dimensions: int
    preprocessing: str
    tokenizer: str
    max_tokens: int
    alias: str = "Embedding-IT"

    def __post_init__(self):
        if not self.fingerprint or not 1 <= self.dimensions <= 8192 or not self.preprocessing or not self.tokenizer:
            raise ValueError("EMBEDDING_PROFILE_INVALID")
        if not 1 <= self.max_tokens <= 8192 or not EMBEDDING_ALIAS.fullmatch(self.alias):
            raise ValueError("EMBEDDING_PROFILE_INVALID")


def normalized(values, dimensions):
    if len(values) != dimensions or not all(type(value) in {int, float} and math.isfinite(value) for value in values):
        raise ValueError("VECTOR_DIMENSION_OR_VALUE")
    norm = math.hypot(*values)
    if not norm or not math.isfinite(norm):
        raise ValueError("VECTOR_NORM_INVALID")
    return tuple(value / norm for value in values)


def pack_vector(values, dimensions):
    return struct.pack(f"<{dimensions}f", *normalized(values, dimensions))


def unpack_vector(blob, dimensions):
    if len(blob) != dimensions * 4:
        raise ValueError("VECTOR_DIMENSION_OR_VALUE")
    values = struct.unpack(f"<{dimensions}f", blob)
    if not math.isclose(math.hypot(*values), 1.0, abs_tol=1e-5):
        raise ValueError("VECTOR_NORM_INVALID")
    return values


def decode_embedding(value, dimensions):
    if isinstance(value, str):
        if len(value) != 4 * ((dimensions * 4 + 2) // 3):
            raise ValueError("VECTOR_DIMENSION_OR_VALUE")
        try:
            value = struct.unpack(f"<{dimensions}f", base64.b64decode(value, validate=True))
        except (struct.error, binascii.Error, ValueError):
            raise ValueError("VECTOR_DIMENSION_OR_VALUE") from None
    return normalized(value, dimensions)


def hybrid_search(catalog, profile, encode_query, query, kinds, components, limit, offset=0, *, on_fallback=None):
    def fallback(code):
        if on_fallback is not None:
            on_fallback(code)
        return None

    if not 1 <= limit <= 30 or not 0 <= offset <= 300:
        raise ValueError("SEARCH_LIMIT_INVALID")
    embedding = catalog.manifest["provenance"]["model_profile"]["embedding"]
    if (
        not embedding["enabled"] or embedding["model_revision"] != profile.fingerprint
        or embedding["model_id"] != profile.alias
        or embedding["dimensions"] != profile.dimensions
        or embedding["preprocessing_version"] != profile.preprocessing
    ):
        return fallback("HYBRID_PROFILE_MISMATCH")
    try:
        observed_fingerprint, numbers = encode_query(query)
        if observed_fingerprint != profile.fingerprint:
            return fallback("HYBRID_PROFILE_MISMATCH")
        vector = normalized(numbers, profile.dimensions)
    except (ValueError, TypeError, OverflowError, OSError, TimeoutError):
        return fallback("HYBRID_QUERY_FAILED")
    # Aday dizinin tamamı eşik içinde taranır. Daha pahalı boyutlar için bileşen sınırı geçerlidir.
    count_limit = min(MAX_SCAN_VECTORS, MAX_SCAN_COMPONENTS // profile.dimensions)
    # Keep a CPU budget for scoring and a wall-clock budget that also covers SQLite reads.
    cpu_deadline = time.thread_time() + MAX_SCAN_CPU_SECONDS
    wall_deadline = time.monotonic() + MAX_SCAN_WALL_SECONDS
    sql = f"""
        SELECT e.id,v.vector
        FROM chunk_vector v JOIN vector_model m ON v.vector_model_id=m.id
        JOIN chunk c ON c.id=v.chunk_id JOIN entity e ON e.id=c.entity_id
        JOIN source_file f ON e.source_file_id=f.id JOIN source_snapshot_item s ON f.source_snapshot_item_id=s.id
        WHERE m.deployment_fingerprint=:fingerprint AND m.dimensions=:dimensions
        AND m.model_alias=:alias AND v.dimensions=m.dimensions
        AND e.visibility_scope IN {ACL} AND c.visibility_scope IN {ACL} AND f.visibility_scope IN {ACL}
        AND (:kinds IS NULL OR e.kind IN (SELECT value FROM json_each(:kinds)))
        AND (:components IS NULL OR s.component_id IN (SELECT value FROM json_each(:components)))
        LIMIT :cap
    """
    rows = catalog.database.execute(sql, catalog.parameters | dict(
        fingerprint=profile.fingerprint, dimensions=profile.dimensions, alias=profile.alias, cap=count_limit+1,
        kinds=json.dumps(kinds) if kinds else None, components=json.dumps(components) if components else None,
    ))
    similarity = {}
    try:
        for index, row in enumerate(rows):
            if index >= count_limit or time.thread_time() > cpu_deadline or time.monotonic() > wall_deadline:
                return fallback("HYBRID_SCAN_LIMIT")
            stored = unpack_vector(row["vector"], profile.dimensions)
            score = math.sumprod(stored, vector)
            identifier = row["id"]
            similarity[identifier] = max(score, similarity.get(identifier, -1))
    except ValueError:
        return fallback("HYBRID_VECTOR_INVALID")
    finally:
        rows.close()
    if not similarity:
        return fallback("HYBRID_NO_VISIBLE_VECTORS")
    depth = 331
    lexical = catalog.search_candidates(query, kinds, components, depth)
    contextual = profile.preprocessing == CONTEXT_PREPROCESSING
    if contextual and not lexical:
        lexical = catalog.search_candidates(query, kinds, components, depth, relaxed=True)
    semantic = nsmallest(depth, similarity, key=lambda key: (-similarity[key], key))
    scores = dict.fromkeys(semantic, 0.0)
    literal = oracle_key(query)
    exact = set()
    for rank, row in enumerate(lexical, start=1):
        key = row["id"]
        if row["id"] == query or row["lookup_key"] == query or row["display_name"] == query or (
            row["kind"] in {"table","column","view","routine"} and row["lookup_key"] == literal
        ):
            exact.add(key)
        scores[key] = 1 / (60 + rank)
    for rank, key in enumerate(semantic, start=1):
        scores[key] += 1 / (60 + rank)
    if contextual and not exact:
        for rank, row in enumerate(catalog.related_candidates(query, kinds, components), start=1):
            key = row["id"]
            scores[key] = scores.get(key, 0.0) + 1 / (60 + rank)
    combined = sorted(scores, key=lambda key: (key not in exact, -scores[key], key))
    return [catalog.entity(key) for key in combined[offset:offset+limit]], len(combined) > offset+limit
