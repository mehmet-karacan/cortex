import { text, numberFormatter, displayMessage } from './i18n'
import { Surface, MetricGrid, PanelGrid } from '@cortex/ui'
import { Alert, Button } from 'antd'
import { useEffect, useState } from 'react'
import { api, queryPath } from './api'
import { DataGrid, RecordFields, audit, formatDateTime, type Row } from './grid'
import { jobStages, Semantic, SemanticMetric } from './semantic'

type Counts = Record<string, number>
type Usage = { attempts: number; cost_count: number; measured_count: number; cost_nano_usd: number | null;
  input_tokens: number | null; output_tokens: number | null; cached_input_tokens: number | null;
  reasoning_tokens: number | null; duration_ms: number | null; failed_attempts: number; retry_count: number; capped_cost_count: number }
type RoleUsage = Usage & { task_role: string; model_alias: string }
type BudgetPlan = { roles: Record<string, { attempts: number; model_alias: string; estimated_input_tokens: number;
  requested_output_tokens: number; estimated_nano_usd: number }>; planned_attempts: number; approved_attempts: number;
  planned_nano_usd: number; approved_nano_usd: number; additional_nano_usd_on_estimate: number;
  additional_attempts_on_estimate: number; retry_attempts_upper: number; retry_nano_usd_upper: number; rejections: Counts }
type Plan = { inventory: Counts; unit_states: Counts; reasons: Counts; batch_states: Counts; claims: Counts;
  mode: 'model' | 'structural'; finished: boolean; estimated_deferred_specialist_nano_usd: number | null;
  specialist_units?: Record<string, { label: string; planned: number; complete: number; batches: number }>;
  budget_plan?: BudgetPlan | null; first_deferred_batch?: string | null; synthesis_states?: Counts;
  semantic_status?: 'STRUCTURAL' | 'COMPLETE' | 'INCOMPLETE'; indexing_status?: 'NOT_CONFIGURED' | 'COMPLETE' | 'SCOPE_BLOCKED' | 'BUDGET_DEFERRED' | 'PARTIAL';
  sources: Array<{ key: string; kind: string; status: string; reason: string | null; selected: boolean;
    objects: number; units: number; batches: number }> }
type BudgetUsage = { measured_nano_usd: number; reserved_nano_usd: number; unresolved_nano_usd: number; unresolved_attempts: number;
  measured_is_capped: boolean; remaining_attempts: number; remaining_nano_usd: number; approved_attempts: number; approved_nano_usd: number }
type Continuation = { status: 'NONE' | 'DEFERRED' | 'BUDGET_REQUIRED' | 'READY' | 'UNAVAILABLE' | 'QUEUED' | 'RUNNING' |
  'CANCELLED' | 'INTERRUPTED' | 'FAILED'; deferred_roles: Counts }
type Analysis = { status: string; plan: Plan | null; active_workers: number;
  continuation: Continuation;
  tasks: Array<{ task_role: string; status: string; reason: string | null; total: number }>;
  usage: { totals: Usage; roles: RoleUsage[]; budget: BudgetUsage | null } | null }
const active = new Set(['QUEUED', 'RUNNING', 'CANCELLING'])
const number = numberFormatter()
const usd = numberFormatter({ maximumFractionDigits: 9 })
const reasons: Record<string, string> = {
  get MODEL_POLICY_NOT_CONFIGURED() { return text("cortex.jobanalysis.buildModelNotConfigured") }, get MODEL_BUDGET_DEFERRED() { return text("cortex.jobanalysis.modelBudgetExhausted") },
  get BUDGET_EXCEEDED() { return text("cortex.jobanalysis.modelBudgetExhausted") }, get VERIFICATION_PENDING() { return text("cortex.jobanalysis.verificationPending") },
  get CLAIM_NOT_SUPPORTED() { return text("cortex.jobanalysis.claimNotSupported") }, get ANALYSIS_CONTEXT_LIMIT() { return text("cortex.jobanalysis.modelContextLimit") },
  get ANALYSIS_CLAIM_REJECTED() { return text("cortex.jobanalysis.expertResponseRejected") }, get ANALYSIS_REVIEW_REJECTED() { return text("cortex.jobanalysis.verificationResponseRejected") },
  get ANALYSIS_DISCOVERY_INVALID() { return text("cortex.jobanalysis.discoveryResponseRejected") }, get INSUFFICIENT_EVIDENCE() { return text("cortex.jobanalysis.insufficientEvidence") },
  get UNRESOLVED_TARGET() { return text("cortex.jobanalysis.targetUnresolved") }, get AMBIGUOUS_TARGET() { return text("cortex.jobanalysis.targetUncertain") }, get CONFLICTING_EVIDENCE() { return text("cortex.jobanalysis.conflictingEvidence") },
  get MODEL_RATE_LIMITED() { return text("cortex.jobanalysis.modelGatewayRateLimitReached") },
  get MODEL_CHECKPOINT_OUTCOME_UNKNOWN() { return text("cortex.jobanalysis.previousCallOutcomeUnknown") },
  get ANALYSIS_REFERENCE_REJECTED() { return text("cortex.jobanalysis.evidenceReferenceInResponseRejected") }, get ANALYSIS_SECURITY_REJECTED() { return text("cortex.jobanalysis.unsafeResponseRejected") },
  get ANALYSIS_OUTPUT_SHAPE() { return text("cortex.jobanalysis.invalidResponseFormat") }, get ANALYSIS_OUTPUT_INCOMPLETE() { return text("cortex.jobanalysis.modelOutputIncomplete") },
  get ANALYSIS_REASONING_EXHAUSTED() { return text("cortex.jobanalysis.reasoningExhaustedOutputBudget") }, get ANALYSIS_OUTPUT_EMPTY() { return text("cortex.jobanalysis.modelReturnedEmptyResponse") },
  get ANALYSIS_OUTPUT_JSON_INVALID() { return text("cortex.jobanalysis.modelReturnedInvalidJson") }, get ANALYSIS_OUTPUT_FILTERED() { return text("cortex.jobanalysis.modelOutputFiltered") },
  get ANALYSIS_SCOPE_INCOMPLETE() { return text("cortex.jobanalysis.responseMissingForSomeUnits") }, get ANALYSIS_RELATION_UNPROVEN() { return text("cortex.jobanalysis.insufficientRelationshipEvidence") },
}
const roleLabel = (role: string) => role === 'discovery' ? text("cortex.fields.discovery") : jobStages[role] ?? role
const amount = (value: number | null | undefined) => value == null ? text("common.unknown") : number.format(value)
const money = (value: number) => `${usd.format(value / 1e9)} USD`
const continuationLabels: Record<Continuation['status'], string> = {
  NONE: '', get DEFERRED() { return text("cortex.jobanalysis.deferredDueToBudget") }, get BUDGET_REQUIRED() { return text("cortex.jobanalysis.increaseAuthorizedBudgetToResume") },
  get READY() { return text("cortex.jobanalysis.theSameBuildCanBeResumed") }, get UNAVAILABLE() { return text("cortex.jobanalysis.thisCandidateCannotBeResumedAutomatically") },
  get QUEUED() { return text("cortex.jobanalysis.resumeJobQueued") }, get RUNNING() { return text("cortex.jobanalysis.resumingBuild") }, get CANCELLED() { return text("cortex.jobanalysis.resumeJobCancelled") },
  get INTERRUPTED() { return text("cortex.jobanalysis.resumeJobInterrupted") }, get FAILED() { return text("cortex.jobanalysis.resumeJobFailed") },
}
const indexingLabels: Record<NonNullable<Plan['indexing_status']>, string> = {
  get NOT_CONFIGURED() { return text("cortex.jobanalysis.notConfigured") }, get COMPLETE() { return text("cortex.status.SUCCEEDED") }, get SCOPE_BLOCKED() { return text("cortex.jobanalysis.blockedBySourceScope") },
  get BUDGET_DEFERRED() { return text("cortex.jobanalysis.deferredDueToBudget") }, get PARTIAL() { return text("cortex.jobanalysis.partialScope") },
}

export function JobAnalysis({ project, job, usageOnly, reload }: {
  project: string; job: string; usageOnly: boolean; reload: number
}) {
  const [result, setResult] = useState<Analysis>()
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    let timer: ReturnType<typeof setTimeout>
    async function load() {
      try {
        const response = await api<Analysis>(queryPath(`/jobs/${encodeURIComponent(job)}/analysis`, { project_id: project }),
          { signal: controller.signal })
        if (controller.signal.aborted) return
        setResult(response)
        setError('')
        if (active.has(response.status)) timer = setTimeout(load, 1500)
      } catch (reason) {
        if (!controller.signal.aborted) setError((reason as Error).message)
      }
    }
    void load()
    return () => { controller.abort(); clearTimeout(timer) }
  }, [job, project, reload])
  if (error) return <Alert type="error" title={displayMessage(error)} role="alert" />
  if (!result) return null
  return <>
    {!usageOnly && result.plan && <PlanSummary plan={result.plan} />}
    {!usageOnly && (result.tasks.length > 0 || result.plan?.specialist_units) &&
      <RoleProgress tasks={result.tasks} plan={result.plan} workers={result.active_workers} />}
    {usageOnly && result.usage != null && result.usage.totals.attempts > 0 &&
      <UsageSummary totals={result.usage.totals} roles={result.usage.roles} showChart={usageOnly} />}
  </>
}

type PackageCounts = {
  data_status: string;
  sources?: unknown[];
  kinds?: { kind: string; count: number }[];
  links?: { verification_status: string; count: number }[];
}

export function JobOutcome({ row, project, openKnowledge, openUsage }: {
  row: Row; project: string; openKnowledge: () => void; openUsage: () => void;
}) {
  const [output, setOutput] = useState<PackageCounts>()
  const [error, setError] = useState('')
  const job = String(row.id)
  const ready = row.status === 'SUCCEEDED'
  useEffect(() => {
    if (!ready) return
    const controller = new AbortController()
    api<PackageCounts>(queryPath('/catalog/overview', { project_id: project, job_id: job }), { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setOutput(value) })
      .catch((reason: Error) => { if (!controller.signal.aborted) setError(reason.message) })
    return () => controller.abort()
  }, [project, job, ready])
  const kinds = output?.kinds
  const links = output?.links
  const objects = kinds?.filter(item => item.kind !== 'business_rule').reduce((sum, item) => sum + item.count, 0)
  const rules = kinds?.filter(item => item.kind === 'business_rule').reduce((sum, item) => sum + item.count, 0)
  const verified = links?.filter(item => item.verification_status === 'VERIFIED').reduce((sum, item) => sum + item.count, 0)
  const candidate = links?.filter(item => item.verification_status === 'CANDIDATE').reduce((sum, item) => sum + item.count, 0)
  const allLinks = links?.reduce((sum, item) => sum + item.count, 0)
  const items = [
    { label: text("cortex.jobanalysis.technicalObjects"), value: objects, field: 'catalog' },
    { label: text("cortex.jobanalysis.businessRule"), value: rules, field: 'business_rule' },
    { label: text("cortex.jobanalysis.verifiedRelationship"), value: verified, field: 'relation' },
    { label: text("cortex.jobanalysis.candidateRelationship"), value: candidate, field: 'relation' },
  ]
  return <section className="job-outcome" aria-label={text("cortex.jobanalysis.scanResult")}>
    <div className="graph-heading">
      <h2>{text("cortex.jobanalysis.scanResult")}</h2><Semantic field={String(row.status)} status />
    </div>
    <dl className="catalog-summary">
      <div><dt>{text("cortex.jobanalysis.dateAndTime")}</dt><dd>{typeof row.created_at === 'string' ? formatDateTime(row.created_at) : text("common.unknown")}</dd></div>
      <div><dt>{text("cortex.fields.source_scope_label")}</dt><dd>{row.source_scope === 'partial' ? text("cortex.jobanalysis.partialScan") : row.source_scope === 'full' ? text("cortex.jobanalysis.fullProject") : text("common.unknown")}</dd></div>
      <div><dt>{text("cortex.jobanalysis.duration")}</dt><dd>{typeof row.duration_ms === 'number' ? amount(row.duration_ms / 1000) + " " + text("cortex.jobanalysis.s") : text("common.unknown")}</dd></div>
      <div><dt>{text("cortex.fields.source_key")}</dt><dd>{amount(output?.sources?.length ?? (Array.isArray(row.source_names) ? row.source_names.length : null))}</dd></div>
      {!ready && <><div data-field="completed_units"><dt>{text("cortex.jobanalysis.completedWorkUnit")}</dt><dd>{amount(row.completed_units as number | null)}</dd></div>
        <div data-field="total_units"><dt>{text("cortex.jobanalysis.plannedWorkUnit")}</dt><dd>{amount(row.total_units as number | null)}</dd></div></>}
    </dl>
    {ready && <section aria-label={text("cortex.jobanalysis.selectedPackageDistribution")}>
      <h3>{text("cortex.jobanalysis.sqliteContents")}</h3>
      {error ? <Alert type="error" title={displayMessage(error)} role="alert" /> : !output ? <p role="status">{text("cortex.jobanalysis.loadingPackageResults")}</p> :
        output.data_status === 'empty' ? <p>{text("cortex.jobanalysis.noReviewablePackageFoundForThisBuild")}</p> :
        <ul className="coverage-bars">{items.map(item => <li key={item.label}>
          <div><Semantic field={item.field} label={item.label} /><b>{amount(item.value)}</b></div>
          {item.value != null && <progress aria-label={item.label} value={item.value}
            max={Math.max(1, item.field === 'relation' ? allLinks ?? 0 : (objects ?? 0) + (rules ?? 0))} />}
        </li>)}</ul>}
    </section>}
    <div className="overview-actions">
      {output && output.data_status !== 'empty' && <Button onClick={openKnowledge}>{text("cortex.jobanalysis.reviewGeneratedKnowledge")}</Button>}
      {row.can_view_diagnostics !== false && <Button onClick={openUsage}>{text("nav.usage")}</Button>}
    </div>
    <details className="job-diagnostics"><summary>{text("cortex.jobanalysis.recordInformation")}</summary><RecordFields record={row} keys={audit} /></details>
  </section>
}

function RoleProgress({ tasks, workers, plan }: { tasks: Analysis['tasks']; workers: number; plan: Plan | null }) {
  const completed = new Map<string, number>()
  for (const task of tasks) {
    if (!completed.has(task.task_role)) completed.set(task.task_role, 0)
    if (task.status === 'SUCCEEDED') completed.set(task.task_role, (completed.get(task.task_role) ?? 0) + task.total)
  }
  return <Surface className="overview-panel" label={text("cortex.jobanalysis.progressByRole")}>
    <div className="overview-heading"><h2>{text("cortex.jobanalysis.progressByRole")}</h2>
      <span>{amount(workers)}{' ' + text("cortex.jobanalysis.activeExperts")}</span></div>
    <ul className="coverage-bars">
      {Object.entries(plan?.specialist_units ?? {}).map(([key, row]) => <li key={key}>
        <div><Semantic field="analysis" label={row.label} />
          <b>{amount(row.complete)} / {amount(row.planned)}{' ' + text("cortex.jobanalysis.units")}</b></div>
        {row.planned > 0 && <progress max={row.planned} value={row.complete} aria-label={row.label + " " + text("cortex.jobanalysis.completedUnits")} />}
      </li>)}
      {[...completed].map(([role, count]) => role !== 'analysis' || !plan?.specialist_units ? <li key={role}>
        <div><Semantic field={role} label={roleLabel(role)} /><span>{amount(count)}{' ' + text("cortex.jobanalysis.successfulTasksTotalUnknown")}</span></div>
      </li> : null)}
    </ul>
    {tasks.some(row => row.reason) && <details className="job-diagnostics"><summary>{text("cortex.jobanalysis.taskDiagnostics")}</summary>
      <ul className="job-events">{tasks.filter(row => row.reason).map(row => <li key={[row.task_role, row.status, row.reason].join(':')}>
        {roleLabel(row.task_role)} · <Semantic field={row.status} status /> · {number.format(row.total)}
        {row.reason && ' · ' + (reasons[row.reason] ?? text("cortex.jobanalysis.taskResultRequiresReview"))}
      </li>)}</ul>
    </details>}
  </Surface>
}

function PlanSummary({ plan }: { plan: Plan }) {
  const { inventory, unit_states: states, claims } = plan
  const metrics = [
    ['source_name', text("cortex.jobanalysis.selectedSource"), inventory.selected_sources], ['kind', text("cortex.fields.objects"), inventory.objects],
    ['total_units', text("cortex.jobanalysis.analysisUnit"), inventory.units], ['jobs', text("cortex.fields.batches"), inventory.batches],
    ['completed_units', text("cortex.fields.completed_units"), states.COMPLETE ?? 0], ['status', text("cortex.jobanalysis.blockedUnit"), states.BLOCKED ?? 0],
    ['status', text("cortex.jobanalysis.openUnit"), states.OPEN ?? 0], ['status', text("cortex.jobanalysis.deferredUnit"), states.DEFERRED ?? 0],
    ['batches', text("cortex.jobanalysis.structuralRelationship"), inventory.deterministic_relations],
    ['verification_status', text("cortex.jobanalysis.reviewedClaim"), claims.validated_reviews], ['verification_status', text("cortex.jobanalysis.supportedClaim"), claims.supported],
  ] as const
  return <Surface className="overview-panel" label={text("cortex.jobanalysis.analysisPlan")}>
    <h2>{text("cortex.jobanalysis.analysisPlan")}</h2>
    <MetricGrid label={text("cortex.jobanalysis.analysisMetrics")}>{metrics.map(([field, label, value]) => <SemanticMetric key={label} field={field} label={label} value={value} />)}</MetricGrid>
    {plan.mode === 'structural' && <p className="muted">{text("cortex.jobanalysis.sourceInventoryIsReadyBuildModelIsNotConfigured")}</p>}
    {!plan.finished && plan.mode === 'model' && <p role="status">{text("cortex.jobanalysis.analysisPlanIsProcessingUnitResultsAreNotFinal")}</p>}
    {plan.semantic_status && plan.semantic_status !== 'STRUCTURAL' &&
      <p><Semantic field="verification_status" label={plan.semantic_status === 'COMPLETE'
        ? text("cortex.jobanalysis.semanticScopeCompleted") : text("cortex.jobanalysis.partialSemanticScope")} /></p>}
    {plan.indexing_status && <p><Semantic field="vectorize" label={text("cortex.fields.vectorize")} /> · {indexingLabels[plan.indexing_status]}</p>}
    <p className="muted">{number.format(plan.batch_states.COMPLETE ?? 0)}{' ' + text("cortex.jobanalysis.workBatchesCompleted") + ' '}{number.format(plan.batch_states.BLOCKED ?? 0)}{' ' + text("cortex.jobanalysis.blocked") + ' '}{number.format(plan.batch_states.OPEN ?? 0)}{' ' + text("cortex.jobanalysis.open")}</p>
    {claims.validated_reviews > 0 && <section aria-label={text("cortex.jobanalysis.independentReviewDistribution")}>
      <h3>{text("cortex.jobanalysis.independentReviewDistribution")}</h3>
      <ul className="coverage-bars">
        {[
          ['supported', text("cortex.jobanalysis.supported")], ['contradicted', text("cortex.jobanalysis.conflicting")],
          ['insufficient_evidence', text("cortex.jobanalysis.insufficientEvidence2")], ['pending_reviews', text("cortex.jobanalysis.pending")],
        ].map(([key, label]) => claims[key] !== undefined && <li key={key}>
          <div><span>{label}</span><b>{amount(claims[key])}</b></div>
          <progress aria-label={label} max={Math.max(1, claims.validated_reviews + (claims.pending_reviews ?? 0))} value={claims[key]} />
        </li>)}
      </ul>
    </section>}
    {(states.OPEN > 0 || states.BLOCKED > 0 || states.DEFERRED > 0 || (plan.synthesis_states?.OPEN ?? 0) > 0) && plan.finished &&
      <Alert type="warning" title={text("cortex.jobanalysis.partialAnalysisScope")} showIcon />}
    {Object.keys(plan.reasons).length > 0 && <details className="job-diagnostics">
      <summary>{text("cortex.jobanalysis.analysisDiagnostics")}</summary>
      <ul className="job-events">{Object.entries(plan.reasons).map(([reason, count]) => <li key={reason}>
        {reasons[reason] ?? text("cortex.jobanalysis.resultRequiresReview")} · {number.format(count)}{' ' + text("cortex.jobanalysis.units")}</li>)}</ul>
    </details>}
    {plan.sources.length > 0 && <details><summary>{text("cortex.jobanalysis.workBatchesBySource")}</summary>
      <DataGrid label={text("cortex.jobanalysis.workBatchesBySource")} keys={['source_key', 'kind', 'status', 'objects', 'total_units', 'batches']}
        rows={plan.sources.map(row => ({ ...row, id: row.key, source_key: row.key, total_units: row.units }))} />
    </details>}
  </Surface>
}

function UsageSummary({ totals, roles, showChart }: { totals: Usage; roles: RoleUsage[]; showChart: boolean }) {
  const tokens = totals.input_tokens == null || totals.output_tokens == null ? null : totals.input_tokens + totals.output_tokens
  const models = new Map<string, { input: number; output: number }>()
  for (const role of roles) {
    if (role.input_tokens == null || role.output_tokens == null) continue
    const model = models.get(role.model_alias) ?? { input: 0, output: 0 }
    models.set(role.model_alias, { input: model.input + role.input_tokens, output: model.output + role.output_tokens })
  }
  const maxTokens = Math.max(1, ...[...models.values()].flatMap(row => [row.input, row.output]))
  return <Surface className="overview-panel" label={text("cortex.jobanalysis.modelUsageSummary")}>
    <h2>{text("cortex.jobanalysis.modelUsageSummary")}</h2>
    <MetricGrid label={text("cortex.jobanalysis.usageMetrics")}>
      <SemanticMetric field="attempt_no" label={text("cortex.jobanalysis.totalAttempts")} value={totals.attempts}
        detail={amount(totals.failed_attempts) + " " + text("cortex.jobanalysis.failed") + " " + amount(totals.retry_count) + " " + text("cortex.jobanalysis.retries")} />
      <SemanticMetric field="input_tokens" label={text("cortex.jobanalysis.totalMeasuredTokens")} value={tokens}
        detail={totals.measured_count < totals.attempts ? amount(totals.measured_count) + " " + text("cortex.jobanalysis.attemptsMeasured") : undefined} />
      <SemanticMetric field="cost_nano_usd" label={text("cortex.jobanalysis.reportedCostUsd")}
        value={totals.cost_nano_usd == null ? null : usd.format(totals.cost_nano_usd / 1e9)}
        detail={<>{totals.capped_cost_count > 0 && <div>{amount(totals.capped_cost_count)}{' ' + text("cortex.jobanalysis.costsExceededTheSafeCalculationLimit")}</div>}
          {totals.cost_count > 0 && totals.cost_count < totals.attempts && <div>{text("cortex.jobanalysis.theCostOfSomeAttemptsIsUnknown")}</div>}</>} />
    </MetricGrid>
    {showChart && models.size > 0 && <section aria-label={text("cortex.jobanalysis.modelTokens")}>
      <h3>{text("cortex.jobanalysis.modelTokens")}</h3>
      <ul className="coverage-bars model-token-chart">{[...models].map(([model, counts]) => <li key={model}>
        <strong>{model}</strong><span>{text("cortex.jobanalysis.input") + ' '}{amount(counts.input)}</span>
        <progress aria-label={text("cortex.jobanalysis.valueInputTokens", { p1: model })} value={counts.input} max={maxTokens} />
        <span>{text("cortex.jobanalysis.output") + ' '}{amount(counts.output)}</span>
        <progress aria-label={text("cortex.jobanalysis.valueOutputTokens", { p1: model })} value={counts.output} max={maxTokens} />
      </li>)}</ul>
    </section>}
    {showChart && roles.length > 0 && <PanelGrid>
      {(['duration_ms', 'cost_nano_usd'] as const).map(metric => <section key={metric}
        aria-label={metric === 'duration_ms' ? text("cortex.jobanalysis.modelDurations") : text("cortex.jobanalysis.modelCosts")}>
        <h3>{metric === 'duration_ms' ? text("cortex.jobanalysis.modelDurations") : text("cortex.jobanalysis.modelCosts")}</h3>
        <ul className="coverage-bars">{roles.map(role => {
          const value = role[metric]
          const maximum = Math.max(1, ...roles.map(row => row[metric] ?? 0))
          const label = roleLabel(role.task_role) + ' · ' + role.model_alias
          return <li key={label}><div><span>{label}</span><b>{value == null ? text("common.unknown") :
            metric === 'duration_ms' ? amount(value) + ' ms' : money(value)}</b></div>
            {value != null && <progress value={value} max={maximum} aria-label={label} />}
          </li>
        })}</ul>
      </section>)}
    </PanelGrid>}
    <DataGrid label={text("cortex.jobanalysis.roleAndModelUsage")} keys={['task_role', 'model_alias', 'attempt_no', 'input_tokens', 'output_tokens',
      'cached_input_tokens', 'reasoning_tokens', 'cost_nano_usd', 'duration_ms']}
      rows={roles.map(row => ({ ...row, id: `${row.task_role}:${row.model_alias}`, task_role: roleLabel(row.task_role),
        attempt_no: row.attempts }))} />
  </Surface>
}
