import json
from contextlib import closing

from packages.compiler.ingest import digest
from packages.compiler.model import identity
from packages.knowledge.vectors import CONTEXT_PREPROCESSING, pack_vector, unpack_vector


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


def _model_id(profile):
    fields = [profile.fingerprint, profile.dimensions, profile.preprocessing, profile.tokenizer]
    if profile.alias != "Embedding-IT":
        fields.append(profile.alias)
    return identity(*fields)


class PreviousVectors:
    def __init__(self, database, profile):
        self.database, self.profile = database, profile
        model = database.execute(
            "SELECT id FROM vector_model WHERE id=? AND deployment_fingerprint=? AND dimensions=? AND max_input_tokens=? "
            "AND model_alias=?",
            (_model_id(profile), profile.fingerprint, profile.dimensions, profile.max_tokens, profile.alias),
        ).fetchone()
        self.model = model[0] if model else None
        self.keys = {}
        if self.model:
            for key, title, body, prefix, scope in database.execute(
                "SELECT c.id,c.title,c.body,c.context_prefix,c.visibility_scope FROM chunk c JOIN chunk_vector v ON v.chunk_id=c.id "
                "WHERE v.vector_model_id=? ORDER BY c.id", (self.model,),
            ):
                self.keys.setdefault(identity(scope, digest(f"{prefix}\n{title}\n{body}".encode())), key)
        self.reused = 0

    def get(self, entry, scope):
        key = self.keys.get(identity(scope, digest(entry.encode())))
        if key is None:
            return None
        row = self.database.execute("SELECT vector FROM chunk_vector WHERE chunk_id=? AND vector_model_id=?",
                                    (key, self.model)).fetchone()
        if row:
            unpack_vector(row[0], self.profile.dimensions)
            return row[0]
        return None


def index_vectors(database, profile, encode_batch, *, batch_size=16, byte_limit=None, on_plan=None, previous=None,
                  missing_only=False):
    identifier = _model_id(profile)
    if missing_only:
        stored = database.execute("SELECT id,model_alias,deployment_fingerprint,dimensions,tokenizer_version,max_input_tokens "
                                  "FROM vector_model").fetchall()
        if stored != [(identifier, profile.alias, profile.fingerprint, profile.dimensions, profile.tokenizer, profile.max_tokens)]:
            raise ValueError("EMBEDDING_IDENTITY_MISMATCH")
    else:
        database.execute("INSERT INTO vector_model VALUES (?,?,?,?, 'float32-le','cosine',1,?,?)",
                         (identifier, profile.alias, profile.fingerprint, profile.dimensions,
                          profile.tokenizer, profile.max_tokens))
    contextual = profile.preprocessing == CONTEXT_PREPROCESSING
    if contextual:
        missing = "AND NOT EXISTS(SELECT 1 FROM chunk_vector v WHERE v.chunk_id=chunk.id)" if missing_only else ""
        select_chunks = f"""SELECT json_group_array(id), context_prefix || char(10) || title, body,visibility_scope
                           FROM chunk
                           WHERE length(CAST(context_prefix || char(10) || title || char(10) || body AS BLOB)) <= 1024
                           {missing}
                           GROUP BY context_prefix,title,body,visibility_scope ORDER BY min(id)"""
    else:
        missing = "WHERE NOT EXISTS(SELECT 1 FROM chunk_vector v WHERE v.chunk_id=chunk.id)" if missing_only else ""
        select_chunks = f"SELECT id,title,body FROM chunk {missing} ORDER BY id"

    def remaining(chunks, *, reuse):
        for keys, title, body, *scope in chunks:
            vector = previous.get(f"{title}\n{body}", scope[0]) if contextual and previous else None
            if vector is None:
                yield keys, title, body
            elif reuse:
                chunk_ids = json.loads(keys)
                previous.reused += len(chunk_ids)
                database.executemany("INSERT INTO chunk_vector VALUES (?,?,?,?)",
                                     ((key, identifier, profile.dimensions, vector) for key in chunk_ids))

    if on_plan is not None:
        with closing(database.execute(select_chunks)) as chunks:
            scheduled = sum(1 for _ in _batches(remaining(chunks, reuse=False), batch_size, byte_limit,
                                                profile.max_tokens, truncate=not contextual))
        on_plan(scheduled)
    with closing(database.execute(select_chunks)) as chunks:
        for rows in _batches(remaining(chunks, reuse=True), batch_size, byte_limit, profile.max_tokens, truncate=not contextual):
            inputs = [entry for _, entry in rows]
            observed_fingerprint, embeddings = encode_batch(inputs)
            if observed_fingerprint != profile.fingerprint or len(embeddings) != len(rows):
                raise ValueError("EMBEDDING_IDENTITY_MISMATCH")
            for (keys, _), values in zip(rows, embeddings):
                vector = pack_vector(values, profile.dimensions)
                chunk_ids = json.loads(keys) if contextual else [keys]
                database.executemany("INSERT INTO chunk_vector VALUES (?,?,?,?)",
                                     ((key, identifier, profile.dimensions, vector) for key in chunk_ids))
    return dict(enabled=True, provider="internal_litellm", model_id=profile.alias,
                model_revision=profile.fingerprint, dimensions=profile.dimensions, normalization="l2",
                preprocessing_version=profile.preprocessing)
