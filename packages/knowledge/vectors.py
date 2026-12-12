"""Aynı vektör uzayına bağlı normalize float32-le değerler."""
import json
import math
import struct
import time
from dataclasses import dataclass

from packages.knowledge.catalog import ACL, oracle_key


@dataclass(frozen=True)
class EmbeddingProfile:
    fingerprint: str
    dimensions: int
    preprocessing: str
    tokenizer: str
    max_tokens: int

    def __post_init__(self):
        if not self.fingerprint or not 1 <= self.dimensions <= 8192 or not self.preprocessing or not self.tokenizer:
            raise ValueError("EMBEDDING_PROFILE_INVALID")
        if not 1 <= self.max_tokens <= 8192:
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


def hybrid_search(catalog, profile, encode_query, query, kinds, components, limit, offset=0):
    embedding = catalog.manifest["provenance"]["model_profile"]["embedding"]
    if (
        not embedding["enabled"] or embedding["model_revision"] != profile.fingerprint
        or embedding["dimensions"] != profile.dimensions
        or embedding["preprocessing_version"] != profile.preprocessing or offset
    ):
        return None
    count_limit = min(50000, 5_000_000 // profile.dimensions)
    deadline = time.monotonic() + 2
    try:
        observed_fingerprint, numbers = encode_query(query)
        if observed_fingerprint != profile.fingerprint:
            return None
        vector = normalized(numbers, profile.dimensions)
    except (ValueError, TypeError, OverflowError, OSError, TimeoutError):
        return None
    sql = f"""
        SELECT e.id,v.vector
        FROM chunk_vector v JOIN vector_model m ON v.vector_model_id=m.id
        JOIN chunk c ON c.id=v.chunk_id JOIN entity e ON e.id=c.entity_id
        JOIN source_file f ON e.source_file_id=f.id JOIN source_snapshot_item s ON f.source_snapshot_item_id=s.id
        WHERE m.deployment_fingerprint=:fingerprint AND m.dimensions=:dimensions
        AND m.model_alias='Embedding-IT' AND v.dimensions=m.dimensions
        AND e.visibility_scope IN {ACL} AND c.visibility_scope IN {ACL} AND f.visibility_scope IN {ACL}
        AND (:kinds IS NULL OR e.kind IN (SELECT value FROM json_each(:kinds)))
        AND (:components IS NULL OR s.component_id IN (SELECT value FROM json_each(:components)))
        ORDER BY c.id LIMIT :cap
    """
    rows = catalog.database.execute(sql, catalog.parameters | dict(
        fingerprint=profile.fingerprint, dimensions=profile.dimensions, cap=count_limit+1,
        kinds=json.dumps(kinds) if kinds else None, components=json.dumps(components) if components else None,
    ))
    similarity = {}
    for index, row in enumerate(rows):
        if index >= count_limit or time.monotonic() > deadline:
            return None
        stored = unpack_vector(row["vector"], profile.dimensions)
        score = math.fsum(a * b for a, b in zip(stored, vector))
        identifier = row["id"]
        similarity[identifier] = max(score, similarity.get(identifier, -1))
    if not similarity:
        return None
    lexical, overflow = catalog.search(query, kinds, components, 30)
    semantic = sorted(similarity, key=lambda key: (-similarity[key], key))[:60]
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
    combined = sorted(scores, key=lambda key: (key not in exact, -scores[key], key))
    return [catalog.entity(key) for key in combined[:limit]], overflow or len(combined) > limit
