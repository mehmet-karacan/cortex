import { Alert } from 'antd'
import { useEffect, useState } from 'react'
import { api, queryPath } from './api'
import { DataGrid } from './grid'
import { jobStages, Semantic } from './semantic'

type Counts = Record<string, number>
type Usage = { attempts: number; cost_count: number; measured_count: number; cost_nano_usd: number | null;
  input_tokens: number | null; output_tokens: number | null; cached_input_tokens: number | null;
  reasoning_tokens: number | null; duration_ms: number | null; failed_attempts: number; retry_count: number }
type RoleUsage = Usage & { task_role: string; model_alias: string }
type BudgetPlan = { roles: Record<string, { attempts: number; model_alias: string; estimated_input_tokens: number;
  requested_output_tokens: number; estimated_nano_usd: number }>; planned_attempts: number; approved_attempts: number;
  planned_nano_usd: number; approved_nano_usd: number; additional_nano_usd_on_estimate: number;
  additional_attempts_on_estimate: number; retry_attempts_upper: number; retry_nano_usd_upper: number; rejections: Counts }
type Plan = { inventory: Counts; unit_states: Counts; reasons: Counts; batch_states: Counts; claims: Counts;
  mode: 'model' | 'structural'; finished: boolean; estimated_deferred_specialist_nano_usd: number | null;
  budget_plan?: BudgetPlan | null; first_deferred_batch?: string | null; synthesis_states?: Counts;
  sources: Array<{ key: string; kind: string; status: string; reason: string | null; selected: boolean;
    objects: number; units: number; batches: number }> }
type Analysis = { status: string; plan: Plan | null; active_workers: number;
  tasks: Array<{ task_role: string; status: string; reason: string | null; total: number }>;
  usage: { totals: Usage; roles: RoleUsage[] } | null }
const active = new Set(['QUEUED', 'RUNNING', 'CANCELLING'])
const number = new Intl.NumberFormat('tr-TR')
const usd = new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 9 })
const reasons: Record<string, string> = {
  MODEL_POLICY_NOT_CONFIGURED: 'Derleme modeli ayarlı değil', MODEL_BUDGET_DEFERRED: 'Model bütçesi yetmedi',
  BUDGET_EXCEEDED: 'Model bütçesi yetmedi', VERIFICATION_PENDING: 'Doğrulama açık',
  CLAIM_NOT_SUPPORTED: 'İddia desteklenmedi', ANALYSIS_CONTEXT_LIMIT: 'Model bağlam sınırı',
  ANALYSIS_CLAIM_REJECTED: 'Uzman yanıtı reddedildi', ANALYSIS_REVIEW_REJECTED: 'Doğrulama yanıtı reddedildi',
  ANALYSIS_DISCOVERY_INVALID: 'Keşif yanıtı reddedildi', INSUFFICIENT_EVIDENCE: 'Kanıt yetersiz',
  UNRESOLVED_TARGET: 'Hedef çözülemedi', AMBIGUOUS_TARGET: 'Hedef belirsiz', CONFLICTING_EVIDENCE: 'Çelişkili kanıt',
  MODEL_CHECKPOINT_OUTCOME_UNKNOWN: 'Önceki çağrının sonucu belirsiz',
  ANALYSIS_REFERENCE_REJECTED: 'Yanıttaki kanıt referansı reddedildi', ANALYSIS_SECURITY_REJECTED: 'Güvenli olmayan yanıt reddedildi',
  ANALYSIS_OUTPUT_SHAPE: 'Yanıt biçimi geçersiz', ANALYSIS_OUTPUT_INCOMPLETE: 'Model çıktısı tamamlanmadı',
  ANALYSIS_SCOPE_INCOMPLETE: 'Bazı birimler için yanıt eksik', ANALYSIS_RELATION_UNPROVEN: 'İlişki kanıtı yetersiz',
}
const roleLabel = (role: string) => role === 'discovery' ? 'Keşif' : jobStages[role] ?? role
const amount = (value: number | null | undefined) => value == null ? 'Bilinmiyor' : number.format(value)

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
  if (error) return <Alert type="error" title={error} role="alert" />
  if (!result) return null
  return <>
    {!usageOnly && result.plan && <PlanSummary plan={result.plan} workers={result.active_workers} />}
    {!usageOnly && result.tasks.length > 0 && <section className="overview-panel" aria-label="Analiz Görevleri">
      <h2>Analiz Görevleri</h2>
      <ul className="job-source-list">{result.tasks.map(row => <li key={`${row.task_role}:${row.status}:${row.reason}`}>
        {roleLabel(row.task_role)} · <Semantic field={row.status} status /> · {number.format(row.total)}
        {row.reason && ` · ${reasons[row.reason] ?? row.reason}`}
      </li>)}</ul>
    </section>}
    {result.usage != null && result.usage.totals.attempts > 0 &&
      <UsageSummary totals={result.usage.totals} roles={result.usage.roles} showChart={usageOnly} />}
  </>
}

function PlanSummary({ plan, workers }: { plan: Plan; workers: number }) {
  const { inventory, unit_states: states, claims } = plan
  const metrics = [
    ['source_name', 'Seçili Kaynak', inventory.selected_sources], ['kind', 'Envanter Nesnesi', inventory.objects],
    ['total_units', 'Analiz Birimi', inventory.units], ['jobs', 'İş Paketi', inventory.batches],
    ['completed_units', 'Tamamlanan Birim', states.COMPLETE ?? 0], ['status', 'Engelli Birim', states.BLOCKED ?? 0],
    ['status', 'Açık Birim', states.OPEN ?? 0], ['status', 'Ertelenen Birim', states.DEFERRED ?? 0],
    ['batches', 'Yapısal İlişki', inventory.deterministic_relations], ['model_alias', 'Etkin Uzman', workers],
    ['verification_status', 'Desteklenen İddia', claims.supported],
  ] as const
  return <section className="overview-panel" aria-label="Analiz Planı">
    <h2>Analiz Planı</h2>
    <div className="overview-totals usage-totals">{metrics.map(([field, label, value]) => <div key={label}>
      <Semantic field={field} label={label} /><strong>{amount(value)}</strong>
    </div>)}</div>
    {plan.mode === 'structural' && <p className="muted">Kaynak envanteri hazır. Derleme modeli ayarlı değil.</p>}
    {!plan.finished && plan.mode === 'model' && <p role="status">Analiz planı işleniyor. Birim sonuçları henüz kesinleşmedi.</p>}
    <p className="muted">{number.format(plan.batch_states.COMPLETE ?? 0)} iş paketi tamamlandı · {number.format(plan.batch_states.BLOCKED ?? 0)} engelli · {number.format(plan.batch_states.OPEN ?? 0)} açık</p>
    {claims.validated_reviews > 0 && <p className="muted">
      {number.format(claims.validated_reviews)} bağımsız inceleme · {number.format(claims.contradicted ?? 0)} çelişkili · {number.format(claims.insufficient_evidence ?? 0)} yetersiz kanıt
    </p>}
    {(states.OPEN > 0 || states.BLOCKED > 0 || states.DEFERRED > 0 || (plan.synthesis_states?.OPEN ?? 0) > 0) && plan.finished &&
      <Alert type="warning" title="Analiz kapsamı kısmi" showIcon />}
    {Boolean(plan.estimated_deferred_specialist_nano_usd) && <p className="muted">Ertelenen uzman işleri için tahmini rezervasyon {usd.format((plan.estimated_deferred_specialist_nano_usd ?? 0) / 1e9)} USD</p>}
    {plan.first_deferred_batch && <p className="muted">İlk ertelenen iş paketi <code title={plan.first_deferred_batch}>{plan.first_deferred_batch.slice(0, 12)}</code></p>}
    {plan.budget_plan && <BudgetSummary plan={plan.budget_plan} />}
    {Object.keys(plan.reasons).length > 0 && <ul className="job-source-list">
      {Object.entries(plan.reasons).map(([reason, count]) => <li key={reason}>
        {reasons[reason] ?? reason} · {number.format(count)} birim
      </li>)}
    </ul>}
    {plan.sources.length > 0 && <details><summary>Kaynak Bazında İş Paketleri</summary>
      <DataGrid label="Kaynak Bazında İş Paketleri" keys={['source_key', 'kind', 'status', 'objects', 'total_units', 'batches']}
        rows={plan.sources.map(row => ({ ...row, id: row.key, source_key: row.key, total_units: row.units }))} />
    </details>}
  </section>
}

function BudgetSummary({ plan }: { plan: BudgetPlan }) {
  return <details>
    <summary>Tahmini Çağrı ve Bütçe Planı</summary>
    <p>{amount(plan.planned_attempts)} tahmini istek · {usd.format(plan.planned_nano_usd / 1e9)} USD</p>
    <p>{amount(plan.approved_attempts)} onaylı istek · {usd.format(plan.approved_nano_usd / 1e9)} USD</p>
    {(plan.additional_attempts_on_estimate > 0 || plan.additional_nano_usd_on_estimate > 0) &&
      <p>Tahmini ek ihtiyaç {amount(plan.additional_attempts_on_estimate)} istek · {usd.format(plan.additional_nano_usd_on_estimate / 1e9)} USD</p>}
    {plan.retry_attempts_upper > 0 && <p>Tekrarlar için üst sınır {amount(plan.retry_attempts_upper)} istek · {usd.format(plan.retry_nano_usd_upper / 1e9)} USD</p>}
    <DataGrid label="Rol Bazında Çağrı Planı" keys={['task_role', 'model_alias', 'attempt_no', 'estimated_input_tokens',
      'output_tokens', 'cost_nano_usd']}
      rows={Object.entries(plan.roles).map(([role, row]) => ({ ...row, id: role, task_role: roleLabel(role),
        attempt_no: row.attempts, output_tokens: row.requested_output_tokens, cost_nano_usd: row.estimated_nano_usd }))} />
    {Object.keys(plan.rejections).length > 0 && <ul aria-label="Yanıt ve Yürütme Durumları" className="job-source-list">
      {Object.entries(plan.rejections).map(([reason, count]) => <li key={reason}>
        {reasons[reason] ?? reason} · {amount(count)}
      </li>)}
    </ul>}
  </details>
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
  return <section className="overview-panel" aria-label="Model Kullanımı Özeti">
    <h2>Model Kullanımı Özeti</h2>
    <div className="overview-totals usage-totals">
      <div><Semantic field="attempt_no" label="Toplam Deneme" /><strong>{amount(totals.attempts)}</strong>
        <small>{amount(totals.failed_attempts)} başarısız · {amount(totals.retry_count)} tekrar</small></div>
      <div><Semantic field="input_tokens" label="Ölçülen Toplam Token" /><strong>{amount(tokens)}</strong>
        {totals.measured_count < totals.attempts && <small>{amount(totals.measured_count)} deneme ölçüldü.</small>}</div>
      <div><Semantic field="cost_nano_usd" label="Bildirilen Tutar (USD)" /><strong>{totals.cost_nano_usd == null
        ? 'Bilinmiyor' : usd.format(totals.cost_nano_usd / 1e9)}</strong>
        {totals.cost_count > 0 && totals.cost_count < totals.attempts && <small>Bazı denemelerin tutarı bilinmiyor.</small>}</div>
    </div>
    {showChart && models.size > 0 && <section aria-label="Model Tokenları">
      <h3>Model Tokenları</h3>
      <ul className="coverage-bars model-token-chart">{[...models].map(([model, counts]) => <li key={model}>
        <strong>{model}</strong><span>Girdi · {amount(counts.input)}</span>
        <progress aria-label={`${model} girdi tokenı`} value={counts.input} max={maxTokens} />
        <span>Çıktı · {amount(counts.output)}</span>
        <progress aria-label={`${model} çıktı tokenı`} value={counts.output} max={maxTokens} />
      </li>)}</ul>
    </section>}
    <DataGrid label="Rol ve Model Kullanımı" keys={['task_role', 'model_alias', 'attempt_no', 'input_tokens', 'output_tokens',
      'cached_input_tokens', 'reasoning_tokens', 'cost_nano_usd', 'duration_ms']}
      rows={roles.map(row => ({ ...row, id: `${row.task_role}:${row.model_alias}`, task_role: roleLabel(row.task_role),
        attempt_no: row.attempts }))} />
  </section>
}
