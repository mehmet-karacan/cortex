-- Cortex: yönetim verisi, şema sözleşmesi v1.
-- Ürün DB'sine uygulanmaz. Paketle birlikte runtime'a gönderilmez.
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 5000;
PRAGMA user_version = 1;

CREATE TABLE project (
    id TEXT PRIMARY KEY,
    code TEXT NOT NULL UNIQUE,
    display_name TEXT NOT NULL,
    resource_version INTEGER NOT NULL DEFAULT 1 CHECK (resource_version > 0),
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    updated_at TEXT NOT NULL
) STRICT;

CREATE TABLE connection_profile (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES project(id),
    label TEXT NOT NULL,
    server_profile TEXT NOT NULL,
    authentication TEXT NOT NULL CHECK (authentication IN ('user_password','user_token','repository_token','project_token')),
    username TEXT,
    secret_ref TEXT NOT NULL,
    last_test_status TEXT NOT NULL DEFAULT 'NOT_RUN' CHECK (last_test_status IN ('NOT_RUN','PASS','FAIL')),
    resource_version INTEGER NOT NULL DEFAULT 1 CHECK (resource_version > 0),
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    updated_at TEXT NOT NULL
) STRICT;

CREATE TABLE import_receipt (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES project(id),
    kind TEXT NOT NULL CHECK (kind IN ('odi_export','ddl_export','document')),
    relative_path TEXT NOT NULL,
    content_sha256 TEXT NOT NULL CHECK (length(content_sha256) = 64),
    bytes INTEGER NOT NULL CHECK (bytes >= 0),
    status TEXT NOT NULL CHECK (status IN ('QUARANTINED','VALIDATED','REJECTED')),
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    updated_at TEXT NOT NULL
) STRICT;

CREATE TABLE source_config (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES project(id),
    source_key TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('git','odi_export','ddl_export','document')),
    component_id TEXT NOT NULL DEFAULT 'core',
    connection_profile_id TEXT REFERENCES connection_profile(id),
    input_handle TEXT REFERENCES import_receipt(id),
    repository_ref TEXT,
    default_branch TEXT,
    subpath TEXT NOT NULL DEFAULT '.',
    credential_ref TEXT,
    config_json TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(config_json)),
    auto_build INTEGER NOT NULL DEFAULT 0 CHECK (auto_build IN (0,1)),
    required_for_publish INTEGER NOT NULL DEFAULT 1 CHECK (required_for_publish IN (0,1)),
    resource_version INTEGER NOT NULL DEFAULT 1 CHECK (resource_version > 0),
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(project_id, source_key)
) STRICT;

CREATE TABLE source_snapshot (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES project(id),
    manifest_sha256 TEXT NOT NULL CHECK (length(manifest_sha256) = 64),
    config_sha256 TEXT NOT NULL CHECK (length(config_sha256) = 64),
    production_status TEXT NOT NULL CHECK (production_status IN ('unverified','current_deployment_verified')),
    application_release_id TEXT,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL
) STRICT;

CREATE TABLE source_snapshot_item (
    id TEXT PRIMARY KEY,
    source_snapshot_id TEXT NOT NULL REFERENCES source_snapshot(id),
    source_config_id TEXT NOT NULL REFERENCES source_config(id),
    revision TEXT NOT NULL,
    content_sha256 TEXT NOT NULL CHECK (length(content_sha256) = 64),
    component_id TEXT NOT NULL,
    deployment_marker TEXT,
    UNIQUE(source_snapshot_id, source_config_id)
) STRICT;

CREATE TABLE job (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES project(id),
    source_snapshot_id TEXT REFERENCES source_snapshot(id),
    idempotency_key TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL CHECK (status IN ('QUEUED','RUNNING','CANCELLING','CANCELLED','SUCCEEDED','FAILED','INTERRUPTED')),
    stage TEXT NOT NULL,
    completed_units INTEGER NOT NULL DEFAULT 0 CHECK (completed_units >= 0),
    total_units INTEGER CHECK (total_units >= completed_units),
    lease_owner TEXT,
    lease_token INTEGER NOT NULL DEFAULT 0 CHECK (lease_token >= 0),
    lease_expires_at TEXT,
    heartbeat_at TEXT,
    cancel_requested_at TEXT,
    error_code TEXT,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    updated_at TEXT NOT NULL
) STRICT;
CREATE INDEX idx_job_queue ON job(status, created_at);

CREATE TABLE task (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES job(id),
    task_key TEXT NOT NULL,
    kind TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('PENDING','RUNNING','SUCCEEDED','FAILED','CANCELLED','SKIPPED')),
    input_fingerprint TEXT NOT NULL,
    output_ref TEXT,
    attempt_count INTEGER NOT NULL DEFAULT 0 CHECK (attempt_count >= 0),
    checkpoint_json TEXT CHECK (checkpoint_json IS NULL OR json_valid(checkpoint_json)),
    started_at TEXT,
    finished_at TEXT,
    UNIQUE(job_id, task_key)
) STRICT;

CREATE TABLE job_event (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES job(id),
    event_key TEXT NOT NULL UNIQUE,
    task_id TEXT REFERENCES task(id),
    event_type TEXT NOT NULL,
    message_code TEXT NOT NULL,
    safe_params_json TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(safe_params_json)),
    emitted_at TEXT NOT NULL
) STRICT;
CREATE INDEX idx_job_event_replay ON job_event(job_id, id);

CREATE TABLE model_price_snapshot (
    id TEXT PRIMARY KEY,
    model_alias TEXT NOT NULL,
    currency TEXT NOT NULL CHECK (currency = 'USD'),
    input_nano_usd_per_token INTEGER NOT NULL CHECK (input_nano_usd_per_token >= 0),
    output_nano_usd_per_token INTEGER NOT NULL CHECK (output_nano_usd_per_token >= 0),
    cache_nano_usd_per_token INTEGER CHECK (cache_nano_usd_per_token >= 0),
    source TEXT NOT NULL,
    captured_at TEXT NOT NULL
) STRICT;

CREATE TABLE model_call (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES task(id),
    price_snapshot_id TEXT REFERENCES model_price_snapshot(id),
    retry_of TEXT REFERENCES model_call(id),
    attempt_no INTEGER NOT NULL CHECK (attempt_no > 0),
    model_alias TEXT NOT NULL,
    deployment_fingerprint TEXT NOT NULL,
    provider_request_id TEXT,
    operation TEXT NOT NULL CHECK (operation IN ('completion','embedding')),
    status TEXT NOT NULL CHECK (status IN ('STARTED','SUCCEEDED','FAILED','CANCELLED','OUTCOME_UNKNOWN')),
    input_tokens INTEGER CHECK (input_tokens >= 0),
    output_tokens INTEGER CHECK (output_tokens >= 0),
    cached_input_tokens INTEGER CHECK (cached_input_tokens >= 0),
    reasoning_tokens INTEGER CHECK (reasoning_tokens >= 0),
    usage_status TEXT NOT NULL CHECK (usage_status IN ('MEASURED','ESTIMATED','PARTIAL','MISSING','INCONSISTENT')),
    usage_adapter_version TEXT NOT NULL,
    cost_nano_usd INTEGER CHECK (cost_nano_usd >= 0),
    cost_status TEXT NOT NULL CHECK (cost_status IN ('CALCULATED','ESTIMATED','UNKNOWN')),
    duration_ms INTEGER CHECK (duration_ms >= 0),
    error_code TEXT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    UNIQUE(task_id, attempt_no),
    CHECK (cached_input_tokens IS NULL OR input_tokens IS NULL OR cached_input_tokens <= input_tokens),
    CHECK (reasoning_tokens IS NULL OR output_tokens IS NULL OR reasoning_tokens <= output_tokens),
    CHECK (cost_status != 'UNKNOWN' OR cost_nano_usd IS NULL)
) STRICT;

CREATE TABLE artifact_cache (
    cache_key TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES project(id),
    dependency_fingerprint TEXT NOT NULL,
    policy_version TEXT NOT NULL,
    safe_output_ref TEXT NOT NULL,
    output_sha256 TEXT NOT NULL CHECK (length(output_sha256) = 64),
    created_at TEXT NOT NULL,
    expires_at TEXT
) STRICT;

CREATE TABLE build_artifact (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL UNIQUE REFERENCES job(id),
    project_id TEXT NOT NULL REFERENCES project(id),
    source_snapshot_id TEXT NOT NULL REFERENCES source_snapshot(id),
    package_id TEXT NOT NULL UNIQUE,
    manifest_sha256 TEXT NOT NULL CHECK (length(manifest_sha256) = 64),
    relative_path TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('BUILT','VALIDATED','REJECTED','APPROVED')),
    validation_report_ref TEXT,
    approved_by TEXT,
    approved_at TEXT,
    created_at TEXT NOT NULL
) STRICT;

CREATE TABLE deployment_record (
    id TEXT PRIMARY KEY,
    build_artifact_id TEXT NOT NULL REFERENCES build_artifact(id),
    project_id TEXT NOT NULL REFERENCES project(id),
    environment_key TEXT NOT NULL,
    application_release_id TEXT NOT NULL,
    runtime_receipt_sha256 TEXT,
    status TEXT NOT NULL CHECK (status IN ('REQUESTED','ACTIVATED','FAILED','RETIRED')),
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_by TEXT NOT NULL,
    updated_at TEXT NOT NULL
) STRICT;
CREATE UNIQUE INDEX idx_one_active_deployment
ON deployment_record(project_id, environment_key) WHERE status = 'ACTIVATED';

CREATE TABLE audit_event (
    id TEXT PRIMARY KEY,
    actor_ref TEXT NOT NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT NOT NULL,
    outcome TEXT NOT NULL,
    safe_details_json TEXT NOT NULL DEFAULT '{}' CHECK (json_valid(safe_details_json)),
    occurred_at TEXT NOT NULL
) STRICT;

-- Şemada plaintext secret alanı yoktur. credential_ref bir secret deposu anahtarıdır.
-- Keyfi JSON alanları serbest sır depolama yeri değildir; uygulama allowlist şeması zorunludur.
-- İlişkili project_id uyumu ve durum geçişleri servis transaction'ında ayrıca doğrulanır.
