import { text, useCortexStrings } from './i18n'
import { MetricCard, type Tone } from '@cortex/ui'
import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'
import {
  Activity, ArrowDownUp, BadgeCheck, Box, CalendarPlus, Cable, CircleAlert, Clock3,
  Columns3, Database, Eye, FileText, FolderGit2, GitBranch, Hash, KeyRound, ListOrdered,
  ListTree, Monitor, Pencil, Plus, RefreshCw, Search, Server, Settings2, Share2, Table2, Trash2, UserPlus, UserRoundPen, X, Zap,
} from 'lucide-react'

type Meaning = { labelKey: string; label: string; Icon: LucideIcon; tone: Tone; align?: 'center' | 'right' }

function meaning(labelKey: string, Icon: LucideIcon, tone: Tone = 'info', align?: Meaning['align']): Meaning {
  return { labelKey, get label() { return text(labelKey) }, Icon, tone, align }
}

export const fields: Record<string, Meaning> = {
  overview: meaning("nav.overview", Monitor), sources: meaning("nav.sources", FolderGit2),
  jobs: meaning("nav.jobs", ListTree, 'violet'), usage: meaning("nav.usage", Activity, 'teal'),
  packages: meaning("cortex.fields.packages", Box, 'violet'), catalog: meaning("cortex.fields.catalog", Search),
  sqlite_status: meaning("cortex.fields.sqlite_status", Database, 'teal', 'center'),
  settings: meaning("nav.settings", Settings2, 'soft'),
  project: meaning("common.project", Box, 'violet'),
  selected_project: meaning("cortex.fields.selected_project", BadgeCheck, 'success'),
  edit_project: meaning("cortex.fields.edit_project", Pencil),
  add_project: meaning("cortex.fields.add_project", Plus, 'success'),
  id: meaning("cortex.fields.id", Hash, 'info', 'center'), display_name: meaning("cortex.fields.display_name", FileText, 'soft'),
  source_key: meaning("cortex.fields.source_key", FolderGit2), component_id: meaning("cortex.fields.component_id", Box, 'violet'),
  objects: meaning("cortex.fields.objects", Box, 'violet'), batches: meaning("cortex.fields.batches", Box, 'violet'),
  source_name: meaning("cortex.fields.source_name", FolderGit2),
  source_detail: meaning("cortex.fields.source_detail", GitBranch, 'violet'),
  source_category: meaning("cortex.fields.source_category", FileText, 'soft'),
  acquisition: meaning("cortex.fields.acquisition", Cable),
  freshness_status: meaning("cortex.fields.freshness_status", RefreshCw, 'info', 'center'),
  checked_at: meaning("cortex.fields.checked_at", Clock3, 'info', 'center'),
  next_check_at: meaning("cortex.fields.next_check_at", CalendarPlus, 'info', 'center'),
  application: meaning("cortex.fields.application", Monitor), odi: meaning("cortex.fields.odi", ListTree, 'violet'),
  document: meaning("cortex.fields.document", FileText, 'soft'),
  source_scope_label: meaning("cortex.fields.source_scope_label", ListTree, 'violet'),
  oracle_metadata: meaning("cortex.fields.oracle_metadata", Database, 'teal'),
  local_folder: meaning("cortex.fields.local_folder", FolderGit2),
  actions: meaning("cortex.fields.actions", Settings2, 'soft', 'center'),
  scan: meaning("common.scan", Activity), last_scan_at: meaning("cortex.fields.last_scan_at", Clock3, 'info', 'center'),
  last_scan_status: meaning("cortex.fields.last_scan_status", Activity, 'info', 'center'),
  repository_ref: meaning("cortex.fields.repository_ref", FolderGit2), subpath: meaning("cortex.fields.subpath", FolderGit2),
  default_branch: meaning("cortex.fields.default_branch", GitBranch, 'violet'),
  last_observed_revision: meaning("cortex.fields.last_observed_revision", GitBranch, 'violet', 'center'),
  kind: meaning("cortex.fields.kind", FileText, 'soft'), status: meaning("cortex.fields.status", Activity, 'info', 'center'),
  stage: meaning("cortex.fields.stage", ListOrdered, 'success'), completed_units: meaning("cortex.fields.completed_units", Hash, 'info', 'right'),
  total_units: meaning("cortex.fields.total_units", Hash, 'info', 'right'), last_event_id: meaning("cortex.fields.last_event_id", ListOrdered, 'success', 'center'),
  source_snapshot_id: meaning("cortex.fields.source_snapshot_id", Box, 'violet', 'center'), error_code: meaning("cortex.fields.error_code", CircleAlert, 'danger'),
  model_alias: meaning("cortex.fields.model_alias", Activity, 'teal'), attempt_no: meaning("cortex.fields.attempt_no", ArrowDownUp, 'violet', 'right'),
  task_role: meaning("cortex.fields.task_role", ListTree, 'violet'),
  agents: meaning("nav.agents", ListTree, 'violet'),
  instructions: meaning("cortex.fields.instructions", FileText, 'soft'), instruction: meaning("cortex.fields.instruction", FileText, 'soft'),
  model_capability: meaning("cortex.fields.model_capability", Activity, 'teal'),
  model_dimensions: meaning("cortex.fields.model_dimensions", Hash, 'info', 'right'),
  model_revision: meaning("cortex.fields.model_revision", GitBranch, 'violet'),
  model_output_limit: meaning("cortex.fields.model_output_limit", Hash, 'info', 'right'),
  model_input_price: meaning("cortex.fields.model_input_price", Hash, 'info', 'right'),
  model_output_price: meaning("cortex.fields.model_output_price", Hash, 'info', 'right'),
  model_effort: meaning("cortex.fields.model_effort", Activity), model_efforts: meaning("cortex.fields.model_efforts", Activity),
  roles: meaning("cortex.fields.roles", ListTree, 'violet'),
  input_tokens: meaning("cortex.fields.input_tokens", Hash, 'info', 'right'), output_tokens: meaning("cortex.fields.output_tokens", Hash, 'info', 'right'),
  estimated_input_tokens: meaning("cortex.fields.estimated_input_tokens", Hash, 'info', 'right'),
  cached_input_tokens: meaning("cortex.fields.cached_input_tokens", Hash, 'info', 'right'),
  reasoning_tokens: meaning("cortex.fields.reasoning_tokens", Hash, 'info', 'right'),
  cost_nano_usd: meaning("cortex.fields.cost_nano_usd", Hash, 'info', 'right'), duration_ms: meaning("cortex.fields.duration_ms", Clock3, 'warning', 'right'),
  usage_status: meaning("cortex.fields.usage_status", Activity, 'teal', 'center'),
  cost_status: meaning("cortex.fields.cost_status", Activity, 'teal', 'center'),
  package_id: meaning("cortex.fields.package_id", Box, 'violet', 'center'),
  production_status: meaning("cortex.fields.production_status", BadgeCheck, 'success', 'center'),
  activation_allowed: meaning("cortex.fields.activation_allowed", KeyRound, 'warning', 'center'),
  application_release_id: meaning("cortex.fields.application_release_id", Box, 'violet', 'center'),
  blocking_issues: meaning("cortex.fields.blocking_issues", CircleAlert, 'warning'),
  qualified_name: meaning("cortex.fields.qualified_name", FileText, 'soft'), entity_id: meaning("cortex.fields.entity_id", Hash, 'info', 'center'),
  verification_status: meaning("cortex.fields.verification_status", BadgeCheck, 'success', 'center'),
  evidence_ids: meaning("cortex.fields.evidence_ids", FileText, 'soft'),
  label: meaning("cortex.fields.label", Cable), server_profile: meaning("cortex.fields.server_profile", Server),
  litellm: meaning("cortex.fields.litellm", Activity, 'teal'), bitbucket: meaning("cortex.fields.bitbucket", FolderGit2),
  project_settings: meaning("cortex.fields.project_settings", Settings2, 'soft'),
  authentication: meaning("cortex.fields.authentication", KeyRound, 'warning'),
  last_test_status: meaning("cortex.fields.last_test_status", Activity, 'info', 'center'),
  test_status: meaning("cortex.fields.test_status", Activity, 'info', 'center'),
  call_profile: meaning("profile.label", Settings2, 'soft', 'center'),
  declared_input_limit: meaning("cortex.fields.declared_input_limit", Hash, 'info', 'right'),
  verified_input_limit: meaning("cortex.fields.verified_input_limit", Hash, 'info', 'right'),
  enabled: meaning("cortex.fields.enabled", BadgeCheck, 'success', 'center'), blocked: meaning("cortex.fields.blocked", CircleAlert, 'warning', 'center'),
  management_configured: meaning("cortex.fields.management_configured", Settings2, 'soft', 'center'),
  query_configured: meaning("cortex.fields.query_configured", Settings2, 'soft', 'center'),
  operation: meaning("search.action", Activity), view: meaning("cortex.fields.view", Eye),
  created_by: meaning("cortex.fields.created_by", UserPlus, 'success'),
  created_at: meaning("cortex.fields.created_at", CalendarPlus, 'info', 'center'),
  updated_by: meaning("cortex.fields.updated_by", UserRoundPen, 'violet'),
  updated_at: meaning("cortex.fields.updated_at", Clock3, 'warning', 'center'),
  started_at: meaning("cortex.fields.started_at", Clock3, 'warning', 'center'),
  finished_at: meaning("cortex.fields.finished_at", Clock3, 'warning', 'center'),
  snapshot: meaning("cortex.fields.snapshot", FolderGit2), parse: meaning("cortex.fields.parse", FileText),
  discovery: meaning("cortex.fields.discovery", Search), analysis: meaning("cortex.fields.analysis", Activity, 'teal'),
  synthesis: meaning("cortex.fields.synthesis", Share2, 'pink'), verification: meaning("cortex.fields.verification_status", BadgeCheck, 'success'),
  database_view: meaning("cortex.fields.database_view", Table2), table: meaning("cortex.fields.table", Table2), column: meaning("cortex.fields.column", Columns3, 'teal'),
  routine: meaning("cortex.fields.routine", ListOrdered, 'violet'), package: meaning("cortex.fields.package", Box, 'violet'),
  endpoint: meaning("cortex.fields.endpoint", Cable), backend_class: meaning("cortex.fields.backend_class", Box, 'violet'),
  backend_method: meaning("cortex.fields.backend_method", ListOrdered, 'violet'), frontend_component: meaning("cortex.fields.frontend_component", Monitor),
  odi_column: meaning("cortex.fields.odi_column", Columns3, 'teal'), odi_step: meaning("cortex.fields.odi_step", ListOrdered),
  odi_clause: meaning("cortex.fields.odi_clause", FileText, 'warning'),
  odi_physical_column: meaning("cortex.fields.odi_physical_column", Columns3, 'teal'),
  document_section: meaning("cortex.fields.document_section", FileText, 'soft'),
  odi_task: meaning("cortex.fields.odi_task", ListTree, 'violet'), odi_datastore: meaning("cortex.fields.odi_datastore", Database, 'teal'),
  synonym: meaning("cortex.fields.synonym", Share2, 'pink'),
  constraint: meaning("cortex.fields.constraint", KeyRound, 'warning'), index: meaning("cortex.fields.index", ListTree, 'violet'),
  oracle_supplemental_log_group: meaning("cortex.fields.oracle_supplemental_log_group", ListTree, 'violet'),
  vectorize: meaning("cortex.fields.vectorize", ListTree, 'violet'),
  relation: meaning("cortex.fields.relation", Share2, 'pink'), sequence: meaning("cortex.fields.sequence", ListOrdered, 'success'),
  database: meaning("cortex.fields.database", Database, 'teal'), schema: meaning("cortex.fields.schema", GitBranch, 'violet'),
  connection: meaning("cortex.fields.label", Cable), server: meaning("cortex.fields.server", Server), trigger: meaning("cortex.fields.trigger", Zap, 'warning'),
  removed: meaning("cortex.fields.removed", Trash2, 'danger'), evidence: meaning("cortex.fields.evidence", FileText, 'soft'),
}

export const jobStages: Record<string, string> = {
  get snapshot() { return text("cortex.semantic.sourcePreparation") }, get parse() { return text("cortex.semantic.parsingAndEvidence") }, get index() { return text("cortex.semantic.textIndex") },
  get resolve() { return text("cortex.semantic.sourceRelationships") },
  get validate() { return text("cortex.semantic.packageVerification") }, get package() { return text("cortex.overview.knowledgePackage") }, get embedding() { return text("cortex.embeddingpreview.embeddingTest") },
  get discovery() { return text("cortex.fields.discovery") }, get analysis() { return text("cortex.semantic.expertReview") }, get synthesis() { return text("cortex.semantic.crossSourceSynthesis") }, get verification() { return text("cortex.instructionssettings.independentVerification") },
  get vectorize() { return text("cortex.semantic.embeddingIndex") },
}

export const sourceKinds: Record<string, string> = {
  get oracle_metadata() { return text("cortex.semantic.oracleMetadata") }, get ddl_export() { return text("cortex.semantic.ddlExport") }, get odi_export() { return text("cortex.semantic.odiExport") }, get document() { return text("cortex.fields.document") }, get git() { return text("cortex.fields.bitbucket") }, get local_folder() { return text("cortex.fields.local_folder") },
}

export const statuses: Record<string, Meaning> = {
  ORACLE_AUTH_REJECTED: meaning("cortex.status.ORACLE_AUTH_REJECTED", CircleAlert, 'danger'),
  ORACLE_METADATA_DENIED: meaning("cortex.status.ORACLE_METADATA_DENIED", KeyRound, 'danger'),
  ORACLE_TIMEOUT: meaning("cortex.status.ORACLE_TIMEOUT", Clock3, 'warning'),
  ORACLE_CONNECTION_FAILED: meaning("cortex.status.ORACLE_CONNECTION_FAILED", CircleAlert, 'danger'),
  ORACLE_NETWORK_ENCRYPTION_REQUIRED: meaning("cortex.status.ORACLE_NETWORK_ENCRYPTION_REQUIRED", KeyRound, 'warning'),
  ORACLE_SCOPE_EMPTY_OR_INACCESSIBLE: meaning("cortex.status.ORACLE_SCOPE_EMPTY_OR_INACCESSIBLE", CircleAlert, 'warning'),
  ORACLE_PROFILE_CHANGED: meaning("cortex.status.ORACLE_PROFILE_CHANGED", CircleAlert, 'warning'),
  ORACLE_METADATA_CHANGED: meaning("cortex.status.ORACLE_METADATA_CHANGED", CircleAlert, 'warning'),
  ORACLE_SNAPSHOT_SCOPE_OVERLAP: meaning("cortex.status.ORACLE_SNAPSHOT_SCOPE_OVERLAP", CircleAlert, 'warning'),
  POSSIBLY_CHANGED: meaning("cortex.status.POSSIBLY_CHANGED", CircleAlert, 'warning'),
  CHANGED: meaning("cortex.status.CHANGED", CircleAlert, 'warning'),
  UNCHANGED: meaning("cortex.status.UNCHANGED", BadgeCheck, 'success'),
  NOT_BUILT: meaning("cortex.status.NOT_BUILT", Clock3, 'soft'),
  CHECKING: meaning("cortex.status.CHECKING", RefreshCw),
  UNAVAILABLE: meaning("cortex.status.UNAVAILABLE", CircleAlert, 'danger'),
  REPORTED: meaning("cortex.status.REPORTED", Activity, 'soft'),
  LISTED: meaning("cortex.status.LISTED", Activity),
  METADATA: meaning("cortex.status.METADATA", BadgeCheck, 'success'),
  NOT_SCANNED: meaning("cortex.status.NOT_SCANNED", Clock3, 'soft'),
  PASS: meaning("cortex.status.PASS", BadgeCheck, 'success'), SUCCEEDED: meaning("cortex.status.SUCCEEDED", BadgeCheck, 'success'),
  VERIFIED: meaning("cortex.status.VERIFIED", BadgeCheck, 'success'), VALIDATED: meaning("cortex.status.VERIFIED", BadgeCheck, 'success'),
  APPROVED: meaning("cortex.status.APPROVED", BadgeCheck, 'success'), ACTIVATED: meaning("cortex.fields.enabled", BadgeCheck, 'success'),
  current_deployment_verified: meaning("cortex.status.current_deployment_verified", BadgeCheck, 'success'),
  RUNNING: meaning("cortex.status.RUNNING", Activity), QUEUED: meaning("cortex.status.QUEUED", Clock3),
  PENDING: meaning("cortex.status.PENDING", Clock3), PLANNED: meaning("cortex.status.PLANNED", Clock3),
  INACTIVE: meaning("cortex.status.INACTIVE", X, 'soft'), SKIPPED: meaning("cortex.status.SKIPPED", X, 'soft'), OUT_OF_SCOPE: meaning("cortex.status.OUT_OF_SCOPE", X, 'soft'),
  BLOCKED: meaning("cortex.fields.blocked", CircleAlert, 'warning'),
  CANCELLING: meaning("cortex.status.CANCELLING", Clock3, 'warning'), CANCELLED: meaning("cortex.status.CANCELLED", X, 'soft'),
  INTERRUPTED: meaning("cortex.status.INTERRUPTED", CircleAlert, 'warning'),
  OUTCOME_UNKNOWN: meaning("cortex.status.OUTCOME_UNKNOWN", CircleAlert, 'warning'),
  unverified: meaning("cortex.status.unverified", CircleAlert, 'warning'), NOT_RUN: meaning("cortex.status.NOT_RUN", X, 'soft'),
  CANDIDATE: meaning("cortex.status.CANDIDATE", CircleAlert, 'warning'), UNRESOLVED: meaning("cortex.status.UNRESOLVED", CircleAlert, 'warning'),
  FAIL: meaning("cortex.status.FAIL", CircleAlert, 'danger'), FAILED: meaning("cortex.status.FAIL", CircleAlert, 'danger'),
  REJECTED: meaning("cortex.status.REJECTED", CircleAlert, 'danger'),
  UNKNOWN: meaning("common.unknown", X, 'soft'), MISSING: meaning("cortex.status.MISSING", CircleAlert, 'warning'),
  PARTIAL: meaning("cortex.status.PARTIAL", CircleAlert, 'warning'), INCONSISTENT: meaning("cortex.status.INCONSISTENT", CircleAlert, 'danger'),
  SUPPORTED: meaning("cortex.status.SUPPORTED", BadgeCheck, 'success'), UNSUPPORTED: meaning("cortex.status.UNSUPPORTED", CircleAlert, 'warning'),
  NOT_PROVIDED: meaning("cortex.status.NOT_PROVIDED", CircleAlert, 'warning'),
  ESTIMATED: meaning("cortex.status.ESTIMATED", Activity), MEASURED: meaning("cortex.status.MEASURED", BadgeCheck, 'success'),
  CALCULATED: meaning("cortex.status.CALCULATED", BadgeCheck, 'success'),
  READY: meaning("cortex.status.READY", BadgeCheck, 'success'), SAVED: meaning("cortex.status.SAVED", BadgeCheck, 'success'),
  NO_CHANGES: meaning("cortex.status.NO_CHANGES", Activity), AVAILABLE: meaning("cortex.status.AVAILABLE", BadgeCheck, 'success'),
  MISSING_ADDRESS: meaning("cortex.status.MISSING_ADDRESS", CircleAlert, 'warning'),
  MISSING_CREDENTIAL: meaning("cortex.status.MISSING_CREDENTIAL", KeyRound, 'warning'),
  MISSING_USERNAME: meaning("cortex.status.MISSING_USERNAME", KeyRound, 'warning'),
  ORIGIN_REQUIRED: meaning("cortex.status.ORIGIN_REQUIRED", CircleAlert, 'warning'),
  ORIGIN_REJECTED: meaning("cortex.status.ORIGIN_REJECTED", CircleAlert, 'danger'),
  AUTH_REJECTED: meaning("cortex.status.AUTH_REJECTED", CircleAlert, 'danger'),
  AUTH_METHOD_INVALID: meaning("cortex.status.AUTH_METHOD_INVALID", CircleAlert, 'warning'),
  TLS_FAILED: meaning("cortex.status.TLS_FAILED", CircleAlert, 'danger'),
  NETWORK_FAILED: meaning("cortex.status.NETWORK_FAILED", CircleAlert, 'danger'),
  NOT_FOUND: meaning("cortex.status.NOT_FOUND", CircleAlert, 'danger'),
  NO_PROJECT_ACCESS: meaning("cortex.status.NO_PROJECT_ACCESS", CircleAlert, 'warning'),
  LOCAL_SETTINGS_UNAVAILABLE: meaning("cortex.status.LOCAL_SETTINGS_UNAVAILABLE", CircleAlert, 'warning'),
  PROCESS_OVERRIDE: meaning("cortex.status.PROCESS_OVERRIDE", KeyRound, 'warning'),
  POLICY_REQUIRED: meaning("cortex.status.POLICY_REQUIRED", CircleAlert, 'warning'),
  POLICY_INVALID: meaning("cortex.status.POLICY_INVALID", CircleAlert, 'danger'),
  ROLE_INVALID: meaning("cortex.status.ROLE_INVALID", CircleAlert, 'danger'),
  PROFILE_INVALID: meaning("cortex.status.PROFILE_INVALID", CircleAlert, 'danger'),
  INPUT_INVALID: meaning("cortex.status.INPUT_INVALID", CircleAlert, 'warning'),
  RESPONSE_REJECTED: meaning("cortex.status.RESPONSE_REJECTED", CircleAlert, 'danger'),
  MODEL_UNAVAILABLE: meaning("cortex.status.MODEL_UNAVAILABLE", CircleAlert, 'warning'),
  BUDGET_EXCEEDED: meaning("cortex.status.BUDGET_EXCEEDED", CircleAlert, 'warning'),
  BUDGET_CEILINGS_INVALID: meaning("cortex.status.BUDGET_CEILINGS_INVALID", CircleAlert, 'danger'),
  BUDGET_CEILING_EXCEEDED: meaning("cortex.status.BUDGET_CEILING_EXCEEDED", CircleAlert, 'warning'),
  RATE_LIMIT: meaning("cortex.status.RATE_LIMIT", CircleAlert, 'warning'),
  SERVICE_UNAVAILABLE: meaning("cortex.status.SERVICE_UNAVAILABLE", CircleAlert, 'danger'),
  LIST_UNAVAILABLE: meaning("cortex.status.LIST_UNAVAILABLE", CircleAlert, 'warning'),
}

export function Semantic({ field, label, status = false }: { field: string; label?: string; status?: boolean }) {
  const { t } = useCortexStrings()
  const meta = (status ? statuses : fields)[field] ?? meaning(field, FileText, 'soft')
  const Icon = meta.Icon
  return <span className="semantic" data-meaning={field}>
    <Icon aria-hidden="true" size={16} strokeWidth={1.8} style={{ color: 'var(--color-' + meta.tone + ')' }} />
    <span>{label ?? t(meta.labelKey)}</span>
  </span>
}

export function SemanticMetric({ field, label, status = false, value, detail, unavailable }: {
  field: string; label?: string; status?: boolean; value: number | string | null | undefined;
  detail?: ReactNode; unavailable?: string;
}) {
  const { t } = useCortexStrings()
  const meta = (status ? statuses : fields)[field] ?? meaning(field, FileText, 'soft')
  const Icon = meta.Icon
  return <MetricCard label={label ?? t(meta.labelKey)} value={value} detail={detail}
    icon={<Icon strokeWidth={1.8} />} tone={meta.tone} unavailable={unavailable} />
}
