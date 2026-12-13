import json
from contextlib import closing

from packages.compiler.model import identity
from packages.knowledge.vectors import CONTEXT_PREPROCESSING, pack_vector


BUILD_BATCH_SIZE = 5


class EmbeddingDeferred(Exception):
    """The approved build budget does not cover the complete vector index."""


def _batches(chunks, batch_size, byte_limit, item_limit, *, truncate=True):
    batch, size = [], 0
    for identifier, title, body in chunks:
        entry = f"{title}\n{body}"
        if byte_limit is not None and truncate:
            entry = entry.encode()[:item_limit].decode(errors="ignore")
        if len(entry.encode()) > item_limit:
            raise ValueError("EMBEDDING_INPUT_BUDGET")
        cost = len(json.dumps(entry, ensure_ascii=False).encode()) + 2
        if not truncate and byte_limit is not None and cost > byte_limit:
            raise ValueError("EMBEDDING_TRANSPORT_BUDGET")
        if batch and (len(batch) >= batch_size or byte_limit is not None and size + cost > byte_limit):
            yield batch
            batch, size = [], 0
        batch.append((identifier, entry))
        size += cost
    if batch:
        yield batch


def index_vectors(database, profile, encode_batch, *, batch_size=16, byte_limit=None, on_plan=None):
    identifier = identity(profile.fingerprint, profile.dimensions, profile.preprocessing, profile.tokenizer)
    database.execute("INSERT INTO vector_model VALUES (?,?,?,?, 'float32-le','cosine',1,?,?)",
                     (identifier, "Embedding-IT", profile.fingerprint, profile.dimensions,
                      profile.tokenizer, profile.max_tokens))
    contextual = profile.preprocessing == CONTEXT_PREPROCESSING
    if contextual:
        select_chunks = """SELECT json_group_array(id), context_prefix || char(10) || title, body
                           FROM chunk
                           WHERE length(CAST(context_prefix || char(10) || title || char(10) || body AS BLOB)) <= 1024
                           GROUP BY context_prefix,title,body ORDER BY min(id)"""
    else:
        select_chunks = "SELECT id,title,body FROM chunk ORDER BY id"
    if on_plan is not None:
        with closing(database.execute(select_chunks)) as chunks:
            scheduled = sum(1 for _ in _batches(chunks, batch_size, byte_limit, profile.max_tokens, truncate=not contextual))
        on_plan(scheduled)
    with closing(database.execute(select_chunks)) as chunks:
        for rows in _batches(chunks, batch_size, byte_limit, profile.max_tokens, truncate=not contextual):
            inputs = [entry for _, entry in rows]
            observed_fingerprint, embeddings = encode_batch(inputs)
            if observed_fingerprint != profile.fingerprint or len(embeddings) != len(rows):
                raise ValueError("EMBEDDING_IDENTITY_MISMATCH")
            for (keys, _), values in zip(rows, embeddings):
                vector = pack_vector(values, profile.dimensions)
                chunk_ids = json.loads(keys) if contextual else [keys]
                database.executemany("INSERT INTO chunk_vector VALUES (?,?,?,?)",
                                     ((key, identifier, profile.dimensions, vector) for key in chunk_ids))
    return dict(enabled=True, provider="internal_litellm", model_id="Embedding-IT",
                model_revision=profile.fingerprint, dimensions=profile.dimensions, normalization="l2",
                preprocessing_version=profile.preprocessing)
