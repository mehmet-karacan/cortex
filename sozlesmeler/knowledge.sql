-- Cortex: taşınabilir bilgi paketi, şema sözleşmesi v1.
-- Uygulama veritabanına uygulanmaz. Boş bir yerel SQLite üzerinde çalışır.
-- Bu DDL ürün uygulaması değildir; doğrulama prototipi ve Codex girdisidir.
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = DELETE;
PRAGMA user_version = 1;

CREATE TABLE package_info (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    metadata TEXT NOT NULL CHECK(json_valid(metadata))
);

CREATE TABLE package_metadata (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    package_id TEXT NOT NULL UNIQUE,
    project_id TEXT NOT NULL,
    snapshot_id TEXT NOT NULL,
    schema_version INTEGER NOT NULL CHECK (schema_version = 1),
    built_at TEXT NOT NULL,
    compiler_version TEXT NOT NULL,
    policy_version TEXT NOT NULL,
    source_manifest_sha256 TEXT NOT NULL CHECK (length(source_manifest_sha256) = 64)
) STRICT;

CREATE TABLE visibility_policy (
    id TEXT PRIMARY KEY,
    required_scopes_json TEXT NOT NULL
        CHECK (json_valid(required_scopes_json)
           AND json_type(required_scopes_json) = 'array'
           AND json_array_length(required_scopes_json) > 0)
) STRICT;

CREATE TABLE source_snapshot_item (
    id TEXT PRIMARY KEY,
    source_key TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL CHECK (kind IN ('git','odi_export','ddl_export','document')),
    revision TEXT NOT NULL,
    content_sha256 TEXT NOT NULL CHECK (length(content_sha256) = 64),
    component_id TEXT NOT NULL,
    path_hint TEXT NOT NULL,
    deployment_marker TEXT
) STRICT;

CREATE TABLE source_file (
    id TEXT PRIMARY KEY,
    source_snapshot_item_id TEXT NOT NULL REFERENCES source_snapshot_item(id),
    visibility_scope TEXT NOT NULL REFERENCES visibility_policy(id),
    relative_path TEXT NOT NULL CHECK (length(relative_path) BETWEEN 1 AND 1024),
    content_sha256 TEXT NOT NULL CHECK (length(content_sha256) = 64),
    parser_id TEXT NOT NULL,
    parser_version TEXT NOT NULL,
    language TEXT NOT NULL,
    parse_status TEXT NOT NULL CHECK (parse_status IN ('PARSED','PARTIAL','UNSUPPORTED','FAILED')),
    UNIQUE(source_snapshot_item_id, relative_path)
) STRICT;

CREATE TABLE entity (
    id TEXT PRIMARY KEY,
    source_file_id TEXT NOT NULL REFERENCES source_file(id),
    visibility_scope TEXT NOT NULL REFERENCES visibility_policy(id),
    kind TEXT NOT NULL,
    qualified_name TEXT NOT NULL,
    lookup_key TEXT NOT NULL,
    display_name TEXT NOT NULL,
    properties_json TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(properties_json) AND json_type(properties_json) = 'object'),
    verification_status TEXT NOT NULL CHECK (verification_status IN ('VERIFIED','CANDIDATE','UNRESOLVED')),
    UNIQUE(source_file_id, kind, qualified_name)
) STRICT;
CREATE INDEX idx_entity_lookup ON entity(lookup_key, kind);
CREATE INDEX idx_entity_visibility ON entity(visibility_scope);

CREATE TABLE evidence (
    id TEXT PRIMARY KEY,
    source_file_id TEXT NOT NULL REFERENCES source_file(id),
    visibility_scope TEXT NOT NULL REFERENCES visibility_policy(id),
    locator_json TEXT NOT NULL CHECK (json_valid(locator_json) AND json_type(locator_json) = 'object'),
    excerpt TEXT NOT NULL CHECK (length(excerpt) <= 16000),
    excerpt_sha256 TEXT NOT NULL CHECK (length(excerpt_sha256) = 64),
    redaction_version TEXT NOT NULL,
    derivation_method TEXT NOT NULL CHECK (derivation_method IN ('PARSER','REFERENCE','MANUAL'))
) STRICT;

CREATE TABLE entity_evidence (
    entity_id TEXT NOT NULL REFERENCES entity(id) ON DELETE CASCADE,
    evidence_id TEXT NOT NULL REFERENCES evidence(id),
    claim_kind TEXT NOT NULL,
    PRIMARY KEY(entity_id, evidence_id, claim_kind)
) STRICT;

CREATE TABLE relation (
    id TEXT PRIMARY KEY,
    from_entity_id TEXT NOT NULL REFERENCES entity(id),
    to_entity_id TEXT NOT NULL REFERENCES entity(id),
    visibility_scope TEXT NOT NULL REFERENCES visibility_policy(id),
    kind TEXT NOT NULL,
    verification_status TEXT NOT NULL CHECK (verification_status IN ('VERIFIED','CANDIDATE','UNRESOLVED')),
    derivation_method TEXT NOT NULL CHECK (derivation_method IN ('PARSER','REFERENCE','LLM','MANUAL')),
    explanation TEXT NOT NULL DEFAULT '' CHECK (length(explanation) <= 4000),
    CHECK (NOT (verification_status = 'VERIFIED' AND derivation_method = 'LLM')),
    UNIQUE(from_entity_id, to_entity_id, kind, derivation_method)
) STRICT;
CREATE INDEX idx_relation_out ON relation(from_entity_id, kind, verification_status);
CREATE INDEX idx_relation_in ON relation(to_entity_id, kind, verification_status);

CREATE TABLE relation_evidence (
    relation_id TEXT NOT NULL REFERENCES relation(id) ON DELETE CASCADE,
    evidence_id TEXT NOT NULL REFERENCES evidence(id),
    PRIMARY KEY(relation_id, evidence_id)
) STRICT;

CREATE TABLE chunk (
    id INTEGER PRIMARY KEY,
    entity_id TEXT REFERENCES entity(id),
    visibility_scope TEXT NOT NULL REFERENCES visibility_policy(id),
    chunk_key TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    body TEXT NOT NULL CHECK (length(body) BETWEEN 1 AND 16000),
    context_prefix TEXT NOT NULL DEFAULT '' CHECK (length(context_prefix) <= 2000),
    content_hash TEXT NOT NULL CHECK (length(content_hash) = 64),
    verification_status TEXT NOT NULL CHECK (verification_status IN ('VERIFIED','CANDIDATE','UNRESOLVED'))
) STRICT;
CREATE INDEX idx_chunk_entity ON chunk(entity_id);
CREATE INDEX idx_chunk_visibility ON chunk(visibility_scope);

CREATE TABLE chunk_evidence (
    chunk_id INTEGER NOT NULL REFERENCES chunk(id) ON DELETE CASCADE,
    evidence_id TEXT NOT NULL REFERENCES evidence(id),
    PRIMARY KEY(chunk_id, evidence_id)
) STRICT;

CREATE TABLE chunk_context (
    chunk_id INTEGER PRIMARY KEY REFERENCES chunk(id) ON DELETE CASCADE,
    context_version TEXT NOT NULL,
    position INTEGER NOT NULL CHECK (position >= 0),
    source_start_utf8 INTEGER NOT NULL CHECK (source_start_utf8 >= 0),
    source_end_utf8 INTEGER NOT NULL CHECK (source_end_utf8 > source_start_utf8)
) STRICT;

-- Türetilebilir arama indeksi: metnin tek kopyası chunk tablosunda tutulur.
-- Build tamamlanınca rebuild + integrity-check(rank=1) çalışır. Runtime yazmaz.
CREATE VIRTUAL TABLE chunk_fts USING fts5(
    title, body, context_prefix,
    content='chunk', content_rowid='id',
    tokenize='unicode61 remove_diacritics 2'
);

CREATE TABLE vector_model (
    id TEXT PRIMARY KEY,
    model_alias TEXT NOT NULL,
    deployment_fingerprint TEXT NOT NULL,
    dimensions INTEGER NOT NULL CHECK (dimensions BETWEEN 1 AND 8192),
    dtype TEXT NOT NULL CHECK (dtype = 'float32-le'),
    metric TEXT NOT NULL CHECK (metric = 'cosine'),
    normalized INTEGER NOT NULL CHECK (normalized = 1),
    tokenizer_version TEXT NOT NULL,
    max_input_tokens INTEGER NOT NULL CHECK (max_input_tokens > 0)
) STRICT;

CREATE TABLE chunk_vector (
    chunk_id INTEGER NOT NULL REFERENCES chunk(id) ON DELETE CASCADE,
    vector_model_id TEXT NOT NULL REFERENCES vector_model(id),
    dimensions INTEGER NOT NULL CHECK (dimensions BETWEEN 1 AND 8192),
    vector BLOB NOT NULL,
    PRIMARY KEY(chunk_id, vector_model_id),
    CHECK (length(vector) = dimensions * 4)
) STRICT;
-- Sonluluk, L2 normu, tek model/boyut ve model parmak izi eşleşmesi yayın kapısıdır.
-- Bunlar DDL CHECK'in tek başına doğrulayamayacağı çapraz kayıt kurallarıdır.

CREATE TABLE coverage (
    id TEXT PRIMARY KEY,
    source_snapshot_item_id TEXT NOT NULL REFERENCES source_snapshot_item(id),
    visibility_scope TEXT NOT NULL REFERENCES visibility_policy(id),
    capability TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('SUPPORTED','PARTIAL','UNSUPPORTED','NOT_PROVIDED','FAILED')),
    inspected_count INTEGER CHECK (inspected_count >= 0),
    unresolved_count INTEGER CHECK (unresolved_count >= 0),
    reason_code TEXT,
    detail TEXT NOT NULL DEFAULT '' CHECK (length(detail) <= 2000)
) STRICT;

-- Runtime yalnız sabit, parametreli SELECT sorguları çalıştırır.
-- Üretim DB bağlantısı, migration SQL'i, geçmiş paket, credential veya çağrı logu içermez.
