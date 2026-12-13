import { Alert, Button } from 'antd'
import { useEffect, useState } from 'react'
import { api, queryPath } from './api'
import { DataGrid, RecordFields, audit, formatDateTime, type Row } from './grid'
import { jobStages, Semantic } from './semantic'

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
const number = new Intl.NumberFormat('tr-TR')
const usd = new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 9 })
const reasons: Record<string, string> = {
  MODEL_POLICY_NOT_CONFIGURED: 'Derleme modeli ayarlı değil', MODEL_BUDGET_DEFERRED: 'Model bütçesi yetmedi',
  BUDGET_EXCEEDED: 'Model bütçesi yetmedi', VERIFICATION_PENDING: 'Doğrulama açık',
  CLAIM_NOT_SUPPORTED: 'İddia desteklenmedi', ANALYSIS_CONTEXT_LIMIT: 'Model bağlam sınırı',
  ANALYSIS_CLAIM_REJECTED: 'Uzman yanıtı reddedildi', ANALYSIS_REVIEW_REJECTED: 'Doğrulama yanıtı reddedildi',
  ANALYSIS_DISCOVERY_INVALID: 'Keşif yanıtı reddedildi', INSUFFICIENT_EVIDENCE: 'Kanıt yetersiz',
  UNRESOLVED_TARGET: 'Hedef çözülemedi', AMBIGUOUS_TARGET: 'Hedef belirsiz', CONFLICTING_EVIDENCE: 'Çelişkili kanıt',
  MODEL_RATE_LIMITED: 'Model geçidi istek sınırına ulaştı',
  MODEL_CHECKPOINT_OUTCOME_UNKNOWN: 'Önceki çağrının sonucu belirsiz',
  ANALYSIS_REFERENCE_REJECTED: 'Yanıttaki kanıt referansı reddedildi', ANALYSIS_SECURITY_REJECTED: 'Güvenli olmayan yanıt reddedildi',
  ANALYSIS_OUTPUT_SHAPE: 'Yanıt biçimi geçersiz', ANALYSIS_OUTPUT_INCOMPLETE: 'Model çıktısı tamamlanmadı',
  ANALYSIS_REASONING_EXHAUSTED: 'Muhakeme çıktı bütçesini tüketti', ANALYSIS_OUTPUT_EMPTY: 'Model boş yanıt döndürdü',
  ANALYSIS_OUTPUT_JSON_INVALID: 'Model geçersiz JSON döndürdü', ANALYSIS_OUTPUT_FILTERED: 'Model çıktısı filtrelendi',
  ANALYSIS_SCOPE_INCOMPLETE: 'Bazı birimler için yanıt eksik', ANALYSIS_RELATION_UNPROVEN: 'İlişki kanıtı yetersiz',
}
const roleLabel = (role: string) => role === 'discovery' ? 'Keşif' : jobStages[role] ?? role
const amount = (value: number | null | undefined) => value == null ? 'Bilinmiyor' : number.format(value)
const money = (value: number) => `${usd.format(value / 1e9)} USD`
const continuationLabels: Record<Continuation['status'], string> = {
  NONE: '', DEFERRED: 'Bütçe nedeniyle ertelendi', BUDGET_REQUIRED: 'Devam için yetkili bütçeyi artırın',
  READY: 'Aynı derlemeye devam edilebilir', UNAVAILABLE: 'Bu aday otomatik olarak devam ettirilemiyor',
  QUEUED: 'Devam işi sırada', RUNNING: 'Derlemeye devam ediliyor', CANCELLED: 'Devam işi iptal edildi',
  INTERRUPTED: 'Devam işi kesildi', FAILED: 'Devam işi başarısız',
}
const indexingLabels: Record<NonNullable<Plan['indexing_status']>, string> = {
  NOT_CONFIGURED: 'Yapılandırılmadı', COMPLETE: 'Tamamlandı', SCOPE_BLOCKED: 'Kaynak kapsamı nedeniyle engelli',
  BUDGET_DEFERRED: 'Bütçe nedeniyle ertelendi', PARTIAL: 'Kısmi kapsam',
}

export function JobAnalysis({ project, job, usageOnly, reload }: {
  project: string; job: string; usageOnly: boolean; reload: number
}) {
  const [result, setResult] = useState<Analysis>()
  const [error, setError] = useState('')
  const [resumeError, setResumeError] = useState('')
  const [resuming, setResuming] = useState(false)
  const [refresh, setRefresh] = useState(0)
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
  }, [job, project, reload, refresh])
  async function resume() {
    setResumeError('')
    setResuming(true)
    try {
      await api(`/jobs/${encodeURIComponent(job)}/resume?continue_budget=true`, { method: 'POST' })
      setRefresh(value => value + 1)
    } catch (reason) {
      setResumeError((reason as Error).message)
    } finally {
      setResuming(false)
    }
  }
  if (error) return <Alert type="error" title={error} role="alert" />
  if (!result) return null
  return <>
    {!usageOnly && result.plan && <PlanSummary plan={result.plan} />}
    {!usageOnly && result.continuation.status !== 'NONE' &&
      <ContinuationSummary state={result.continuation} resume={resume} resuming={resuming} error={resumeError} />}
    {!usageOnly && (result.tasks.length > 0 || result.plan?.specialist_units) &&
      <RoleProgress tasks={result.tasks} plan={result.plan} workers={result.active_workers} />}
    {result.usage?.budget && <details className="overview-panel">
      <summary>Tarihsel Bütçe Kaydı</summary><LedgerSummary budget={result.usage.budget} />
    </details>}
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
    { label: 'Teknik Nesne', value: objects, field: 'catalog' },
    { label: 'İş Kuralı', value: rules, field: 'business_rule' },
    { label: 'Doğrulanmış İlişki', value: verified, field: 'relation' },
    { label: 'Aday İlişki', value: candidate, field: 'relation' },
  ]
  return <section className="job-outcome" aria-label="Derleme Sonucu">
    <div className="graph-heading">
      <h2>Derleme Sonucu</h2><Semantic field={String(row.status)} status />
    </div>
    <dl className="catalog-summary">
      <div><dt>Tarih ve Saat</dt><dd>{typeof row.created_at === 'string' ? formatDateTime(row.created_at) : 'Bilinmiyor'}</dd></div>
      <div><dt>Kaynak Kapsamı</dt><dd>{row.source_scope === 'partial' ? 'Kısmi Tarama' : row.source_scope === 'full' ? 'Tam Proje' : 'Bilinmiyor'}</dd></div>
      <div><dt>Süre</dt><dd>{typeof row.duration_ms === 'number' ? amount(row.duration_ms / 1000) + ' sn' : 'Bilinmiyor'}</dd></div>
      <div><dt>Kaynak</dt><dd>{amount(output?.sources?.length ?? (Array.isArray(row.source_names) ? row.source_names.length : null))}</dd></div>
      {!ready && <><div data-field="completed_units"><dt>Tamamlanan İş Birimi</dt><dd>{amount(row.completed_units as number | null)}</dd></div>
        <div data-field="total_units"><dt>Planlanan İş Birimi</dt><dd>{amount(row.total_units as number | null)}</dd></div></>}
    </dl>
    {ready && <section aria-label="Seçili Paketin Dağılımı">
      <h3>Paket Dağılımı</h3>
      {error ? <Alert type="error" title={error} role="alert" /> : !output ? <p role="status">Paket sonuçları yükleniyor.</p> :
        output.data_status === 'empty' ? <p>Bu derlemeye ait incelenebilir paket bulunamadı.</p> :
        <ul className="coverage-bars">{items.map(item => <li key={item.label}>
          <div><Semantic field={item.field} label={item.label} /><b>{amount(item.value)}</b></div>
          {item.value != null && <progress aria-label={item.label} value={item.value}
            max={Math.max(1, item.field === 'relation' ? allLinks ?? 0 : (objects ?? 0) + (rules ?? 0))} />}
        </li>)}</ul>}
    </section>}
    <div className="overview-actions">
      {output && output.data_status !== 'empty' && <Button onClick={openKnowledge}>Üretilen Bilgileri İncele</Button>}
      {row.can_view_diagnostics !== false && <Button onClick={openUsage}>Model Kullanımı</Button>}
    </div>
    <details className="job-diagnostics"><summary>Kayıt Bilgileri</summary><RecordFields record={row} keys={audit} /></details>
  </section>
}

function RoleProgress({ tasks, workers, plan }: { tasks: Analysis['tasks']; workers: number; plan: Plan | null }) {
  const completed = new Map<string, number>()
  for (const task of tasks) {
    if (!completed.has(task.task_role)) completed.set(task.task_role, 0)
    if (task.status === 'SUCCEEDED') completed.set(task.task_role, (completed.get(task.task_role) ?? 0) + task.total)
  }
  return <section className="overview-panel" aria-label="Rol Bazında İlerleme">
    <div className="overview-heading"><h2>Rol Bazında İlerleme</h2>
      <span>{amount(workers)} etkin uzman</span></div>
    <ul className="coverage-bars">
      {Object.entries(plan?.specialist_units ?? {}).map(([key, row]) => <li key={key}>
        <div><Semantic field="analysis" label={row.label} />
          <b>{amount(row.complete)} / {amount(row.planned)} birim</b></div>
        {row.planned > 0 && <progress max={row.planned} value={row.complete} aria-label={row.label + ' tamamlanan birimler'} />}
      </li>)}
      {[...completed].map(([role, count]) => role !== 'analysis' || !plan?.specialist_units ? <li key={role}>
        <div><Semantic field={role} label={roleLabel(role)} /><span>{amount(count)} başarılı görev · Toplam bilinmiyor</span></div>
      </li> : null)}
    </ul>
    {tasks.some(row => row.reason) && <details className="job-diagnostics"><summary>Görev Teşhisi</summary>
      <ul className="job-events">{tasks.filter(row => row.reason).map(row => <li key={[row.task_role, row.status, row.reason].join(':')}>
        {roleLabel(row.task_role)} · <Semantic field={row.status} status /> · {number.format(row.total)}
        {row.reason && ' · ' + (reasons[row.reason] ?? 'Görev sonucu incelenmeli')}
      </li>)}</ul>
    </details>}
  </section>
}

function PlanSummary({ plan }: { plan: Plan }) {
  const { inventory, unit_states: states, claims } = plan
  const metrics = [
    ['source_name', 'Seçili Kaynak', inventory.selected_sources], ['kind', 'Envanter Nesnesi', inventory.objects],
    ['total_units', 'Analiz Birimi', inventory.units], ['jobs', 'İş Paketi', inventory.batches],
    ['completed_units', 'Tamamlanan Birim', states.COMPLETE ?? 0], ['status', 'Engelli Birim', states.BLOCKED ?? 0],
    ['status', 'Açık Birim', states.OPEN ?? 0], ['status', 'Ertelenen Birim', states.DEFERRED ?? 0],
    ['batches', 'Yapısal İlişki', inventory.deterministic_relations],
    ['verification_status', 'İncelenen İddia', claims.validated_reviews], ['verification_status', 'Desteklenen İddia', claims.supported],
  ] as const
  return <section className="overview-panel" aria-label="Analiz Planı">
    <h2>Analiz Planı</h2>
    <div className="overview-totals usage-totals">{metrics.map(([field, label, value]) => <div key={label}>
      <Semantic field={field} label={label} /><strong>{amount(value)}</strong>
    </div>)}</div>
    {plan.mode === 'structural' && <p className="muted">Kaynak envanteri hazır. Derleme modeli ayarlı değil.</p>}
    {!plan.finished && plan.mode === 'model' && <p role="status">Analiz planı işleniyor. Birim sonuçları henüz kesinleşmedi.</p>}
    {plan.semantic_status && plan.semantic_status !== 'STRUCTURAL' &&
      <p><Semantic field="verification_status" label={plan.semantic_status === 'COMPLETE'
        ? 'Anlamsal kapsam tamamlandı' : 'Anlamsal kapsam kısmi'} /></p>}
    {plan.indexing_status && <p><Semantic field="vectorize" label="Vektör Dizini" /> · {indexingLabels[plan.indexing_status]}</p>}
    <p className="muted">{number.format(plan.batch_states.COMPLETE ?? 0)} iş paketi tamamlandı · {number.format(plan.batch_states.BLOCKED ?? 0)} engelli · {number.format(plan.batch_states.OPEN ?? 0)} açık</p>
    {claims.validated_reviews > 0 && <section aria-label="Bağımsız İnceleme Dağılımı">
      <h3>Bağımsız İnceleme Dağılımı</h3>
      <ul className="coverage-bars">
        {[
          ['supported', 'Desteklenen'], ['contradicted', 'Çelişkili'],
          ['insufficient_evidence', 'Yetersiz Kanıt'], ['pending_reviews', 'Bekleyen'],
        ].map(([key, label]) => claims[key] !== undefined && <li key={key}>
          <div><span>{label}</span><b>{amount(claims[key])}</b></div>
          <progress aria-label={label} max={Math.max(1, claims.validated_reviews + (claims.pending_reviews ?? 0))} value={claims[key]} />
        </li>)}
      </ul>
    </section>}
    {(states.OPEN > 0 || states.BLOCKED > 0 || states.DEFERRED > 0 || (plan.synthesis_states?.OPEN ?? 0) > 0) && plan.finished &&
      <Alert type="warning" title="Analiz kapsamı kısmi" showIcon />}
    {plan.budget_plan && <details className="job-diagnostics"><summary>Tarihsel Bütçe Planı</summary>
      <BudgetSummary plan={plan.budget_plan} />
    </details>}
    {Object.keys(plan.reasons).length > 0 && <details className="job-diagnostics">
      <summary>Analiz Teşhisi</summary>
      <ul className="job-events">{Object.entries(plan.reasons).map(([reason, count]) => <li key={reason}>
        {reasons[reason] ?? 'Sonuç incelenmeli'} · {number.format(count)} birim
      </li>)}</ul>
    </details>}
    {plan.sources.length > 0 && <details><summary>Kaynak Bazında İş Paketleri</summary>
      <DataGrid label="Kaynak Bazında İş Paketleri" keys={['source_key', 'kind', 'status', 'objects', 'total_units', 'batches']}
        rows={plan.sources.map(row => ({ ...row, id: row.key, source_key: row.key, total_units: row.units }))} />
    </details>}
  </section>
}

function ContinuationSummary({ state, resume, resuming, error }: {
  state: Continuation; resume: () => Promise<void>; resuming: boolean; error: string
}) {
  return <section className="overview-panel" aria-label="Derlemeye Devam">
    <h2>Derlemeye Devam</h2>
    <p role="status">{continuationLabels[state.status]}</p>
    {Object.keys(state.deferred_roles).length > 0 && <ul className="job-source-list">
      {Object.entries(state.deferred_roles).map(([role, count]) => <li key={role}>
        {roleLabel(role)} · {amount(count)} ertelenen iş
      </li>)}
    </ul>}
    {state.status === 'READY' && <Button loading={resuming} onClick={() => void resume()}>Derlemeye Devam Et</Button>}
    {error && <Alert type="error" title={error} role="alert" showIcon />}
  </section>
}

function LedgerSummary({ budget }: { budget: BudgetUsage }) {
  return <section className="overview-panel" aria-label="Gerçek Bütçe Durumu">
    <h2>Gerçek Bütçe Durumu</h2>
    <div className="overview-totals usage-totals">
      <div><Semantic field="cost_nano_usd" label="Ölçülen Tutar" /><strong>{money(budget.measured_nano_usd)}</strong>
        {budget.measured_is_capped && <small>Sağlayıcı bildirimine üst sınır uygulandı.</small>}</div>
      <div><Semantic field="cost_nano_usd" label="Etkin Rezervasyon" /><strong>{money(budget.reserved_nano_usd)}</strong></div>
      <div><Semantic field="cost_nano_usd" label="Belirsiz Çağrı Karşılığı" /><strong>{money(budget.unresolved_nano_usd)}</strong>
        {budget.unresolved_attempts > 0 && <small>{amount(budget.unresolved_attempts)} belirsiz deneme hesaba katılıyor.</small>}</div>
      <div><Semantic field="cost_nano_usd" label="Kalan Bütçe" /><strong>{money(budget.remaining_nano_usd)}</strong>
        <small>{amount(budget.remaining_attempts)} istek kaldı · {amount(budget.approved_attempts)} istek ve {money(budget.approved_nano_usd)} onaylı</small></div>
    </div>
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
        {totals.capped_cost_count > 0 && <small>{amount(totals.capped_cost_count)} tutar güvenli hesaplama sınırını aştı.</small>}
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
    {showChart && roles.length > 0 && <div className="overview-layout">
      {(['duration_ms', 'cost_nano_usd'] as const).map(metric => <section key={metric}
        aria-label={metric === 'duration_ms' ? 'Model Süreleri' : 'Model Tutarları'}>
        <h3>{metric === 'duration_ms' ? 'Model Süreleri' : 'Model Tutarları'}</h3>
        <ul className="coverage-bars">{roles.map(role => {
          const value = role[metric]
          const maximum = Math.max(1, ...roles.map(row => row[metric] ?? 0))
          const label = roleLabel(role.task_role) + ' · ' + role.model_alias
          return <li key={label}><div><span>{label}</span><b>{value == null ? 'Bilinmiyor' :
            metric === 'duration_ms' ? amount(value) + ' ms' : money(value)}</b></div>
            {value != null && <progress value={value} max={maximum} aria-label={label} />}
          </li>
        })}</ul>
      </section>)}
    </div>}
    <DataGrid label="Rol ve Model Kullanımı" keys={['task_role', 'model_alias', 'attempt_no', 'input_tokens', 'output_tokens',
      'cached_input_tokens', 'reasoning_tokens', 'cost_nano_usd', 'duration_ms']}
      rows={roles.map(row => ({ ...row, id: `${row.task_role}:${row.model_alias}`, task_role: roleLabel(row.task_role),
        attempt_no: row.attempts }))} />
  </section>
}
