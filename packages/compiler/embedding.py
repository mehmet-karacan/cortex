from packages.compiler.model import identity
from packages.knowledge.vectors import pack_vector


BUILD_BATCH_SIZE = 5


def index_vectors(database, profile, encode_batch, *, batch_size=16, bound_proof=False):
    identifier = identity(profile.fingerprint, profile.dimensions, profile.preprocessing, profile.tokenizer)
    database.execute("INSERT INTO vector_model VALUES (?,?,?,?, 'float32-le','cosine',1,?,?)",
                     (identifier, "Embedding-IT", profile.fingerprint, profile.dimensions,
                      profile.tokenizer, profile.max_tokens))
    chunks = database.execute("SELECT id,title,body FROM chunk ORDER BY id")
    while rows := chunks.fetchmany(batch_size):
        inputs = [f"{title}\n{body}" for _, title, body in rows]
        if bound_proof:
            inputs = [entry.encode()[:profile.max_tokens].decode(errors="ignore") for entry in inputs]
        if any(len(entry.encode()) > profile.max_tokens for entry in inputs):
            raise ValueError("EMBEDDING_INPUT_BUDGET")
        observed_fingerprint, embeddings = encode_batch(inputs)
        if observed_fingerprint != profile.fingerprint or len(embeddings) != len(rows):
            raise ValueError("EMBEDDING_IDENTITY_MISMATCH")
        database.executemany(
            "INSERT INTO chunk_vector VALUES (?,?,?,?)",
            [(row[0], identifier, profile.dimensions, pack_vector(values, profile.dimensions))
             for row, values in zip(rows, embeddings)],
        )
    return dict(enabled=True, provider="internal_litellm", model_id="Embedding-IT",
                model_revision=profile.fingerprint, dimensions=profile.dimensions, normalization="l2",
                preprocessing_version=profile.preprocessing)
