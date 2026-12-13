import { Alert, App as AntApp, Button, ConfigProvider, Checkbox, Dropdown, Form, Input, Modal, Select, Space, Spin, Tabs, theme } from 'antd'
import type { MenuProps } from 'antd'
import trTR from 'antd/locale/tr_TR'
import { ChevronDown, ChevronUp, Moon, Plus, RefreshCw, Sun } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, queryPath, type Listing } from './api'
import { audit, DataGrid, formatDateTime, type Row } from './grid'
import { JobProgress, type JobProgressUpdate } from './job-progress'
import { JobAnalysis, JobOutcome } from './job-analysis'
import { Overview } from './overview'
import { CatalogPage } from './catalog-page'
import { Semantic, jobStages, sourceKinds } from './semantic'
import { SettingsPage } from './settings-page'
import { SourcesPage } from './sources-page'
import { useList } from './use-list'
import './styles.css'

const pages = ['overview', 'sources', 'jobs', 'usage', 'packages', 'catalog', 'settings'] as const
const menu = ['overview', 'sources', 'jobs', 'catalog', 'settings'] as const
const buildTabs = ['jobs', 'usage', 'packages'] as const
type Page = typeof pages[number]
type PackageDifference = { available: boolean; baseline_at?: string; added?: number; updated?: number; removed?: number }
const titles: Record<Page, string[]> = {
  overview: ['id', 'stage', 'status', 'completed_units', ...audit],
  sources: ['source_name', 'component_id', 'kind', 'subpath', 'default_branch', 'updated_at'],
  jobs: ['created_at', 'source_scope_label', 'duration_ms', 'status'],
  usage: ['model_alias', 'task_role', 'operation', 'attempt_no', 'status', 'input_tokens', 'output_tokens', 'cached_input_tokens', 'reasoning_tokens',
    'cost_nano_usd', 'usage_status', 'cost_status', 'duration_ms', 'started_at', 'finished_at'],
  packages: ['status', 'source_scope_label', 'production_status', 'activation_allowed', 'blocking_issues', 'created_at'],
  catalog: ['display_name', 'qualified_name', 'kind', 'verification_status'],
  settings: ['label', 'server_profile', 'authentication', 'last_test_status'],
}
const endpoints: Record<Exclude<Page, 'usage'>, string> = {
  overview: '/jobs', sources: '/sources', jobs: '/jobs', packages: '/packages',
  catalog: '/catalog', settings: '/connections',
}
type Navigation = (page: Page, component?: string, kind?: string, job?: string, entity?: string, relation?: string) => void

function BuildDialog({ project, close, onJobStarted }: {
  project: string; close: () => void; onJobStarted: (job: Row) => void
}) {
  const [form] = Form.useForm()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submitting = useRef(false)
  const mounted = useRef(true)
  const requestKey = useRef<string | undefined>(undefined)
  const sources = useList(queryPath('/sources', { project_id: project, limit: '100' }), 0)
  useEffect(() => { mounted.current = true; return () => { mounted.current = false } }, [])
  const selectedSources = Form.useWatch('source_ids', form) as string[] | undefined
  const withOracle = sources.data?.items.some(row => row.kind === 'oracle_metadata' && selectedSources?.includes(String(row.id)))
  useEffect(() => {
    if (!form.isFieldTouched('analysis_mode')) {
      form.setFieldValue('analysis_mode', withOracle ? 'structural' : 'configured')
    }
  }, [form, withOracle])
  const submit = async (values: {
    source_ids: string[]; build_mode: string; analysis_mode: 'structural' | 'configured' | 'embedding'; reuse_oracle_snapshot?: boolean
  }) => {
    if (submitting.current) return
    submitting.current = true
    setBusy(true); setError('')
    try {
      requestKey.current ??= crypto.randomUUID()
      const { analysis_mode, reuse_oracle_snapshot, ...selection } = values
      const row = await api<Row>('/jobs', { method: 'POST', headers: { 'Idempotency-Key': requestKey.current },
        body: JSON.stringify({ project_id: project, ...selection, structural_only: analysis_mode === 'structural',
          embedding_only: analysis_mode === 'embedding', reuse_oracle_snapshot: Boolean(withOracle && reuse_oracle_snapshot) }),
      })
      if (mounted.current && row.project_id === project) { close(); onJobStarted(row) }
    } catch (reason) { setError((reason as Error).message) }
    finally { submitting.current = false; setBusy(false) }
  }
  return <Modal open title="Taramayı Başlat" okText="Taramayı Başlat" cancelText="Vazgeç"
    onCancel={busy ? undefined : close} onOk={() => form.submit()} confirmLoading={busy} destroyOnHidden>
    {(error || sources.error) && <Alert type="error" title={error || sources.error} role="alert" />}
    <Form form={form} layout="vertical" onFinish={submit} onValuesChange={() => { requestKey.current = undefined }}
      initialValues={{ build_mode: 'reuse_validated_cache', analysis_mode: 'configured' }}>
      <Form.Item name="source_ids" label="Kaynaklar" rules={[{ required: true, message: 'En az bir kaynak seçin.' }]}>
        <Select mode="multiple" listHeight={112} optionFilterProp="label" options={sources.data?.items.map(row => ({
          value: String(row.id), label: `${row.source_name} · ${sourceKinds[String(row.kind)] ?? row.kind}`,
        }))} />
      </Form.Item>
      {sources.data?.next_cursor && <Button onClick={sources.more} loading={sources.loading}>Daha Fazla Kaynak Yükle</Button>}
      <Form.Item name="build_mode" label="Derleme Türü"><Select options={[
        { value: 'full', label: 'Tam Derleme' }, { value: 'reuse_validated_cache', label: 'Doğrulanmış Sonuçları Kullan' },
        { value: 'incremental', label: 'Artımlı Güncelle' },
      ]} /></Form.Item>
      <Form.Item name="analysis_mode" label="Analiz Modu"><Select options={[
        { value: 'structural', label: 'Yapısal derleme' },
        { value: 'embedding', label: 'Yapısal derleme ve embedding' },
        { value: 'configured', label: 'Yapılandırılmış uzman analizi' },
      ]} /></Form.Item>
      {withOracle && <Form.Item name="reuse_oracle_snapshot" valuePropName="checked" preserve={false}>
        <Checkbox>Son doğrulanmış Oracle snapshot’ını kullan</Checkbox>
      </Form.Item>}
    </Form>
  </Modal>
}

type IncrementalReport = {
  status: string; previous_job?: string; added?: number; updated?: number; removed?: number
  affected?: number; unchanged?: number; parsed_files?: number; reused_parses?: number; reused_vectors?: number
}

function IncrementalResult({ result, openPrevious }: { result: IncrementalReport; openPrevious: (id: string) => void }) {
  const status: Record<string, string> = {
    NO_CHANGE: 'Kaynak ve iş politikası değişmedi. Önceki paket kullanılabilir.',
    BASELINE_REQUIRED: 'Önceki tam paket bulunamadı. İlk yapısal derleme çalıştı.',
    BASELINE_UNAVAILABLE: 'Önceki paket doğrulanamadı. Yapısal derleme çalıştı.',
    PARTIAL_INPUT: 'Eksik kaynak nedeniyle etki kapsamı kısmi.',
    COMPILER_CHANGED: 'Derleyici sürümü değişti. Yapısal temel yeniden üretildi.',
    MODEL_POLICY_CHANGED: 'Model veya talimat ayarı değişti. Yapısal temel yeniden üretildi.',
    IMPACT_LIMIT: 'Etki alanı güvenli sınırı aştı. Yapısal derleme tamamlandı.',
  }
  const metrics = [
    ['added', 'Eklenen', result.added], ['updated', 'Güncellenen', result.updated], ['removed', 'Kaldırılan', result.removed],
    ['entity', 'Etkilenen nesne', result.affected], ['parser', 'Yeniden kullanılan ayrıştırma', result.reused_parses],
    ['vectorize', 'Yeniden kullanılan vektör', result.reused_vectors],
  ] as const
  return <section className="overview-panel" aria-label="Artımlı Güncelleme">
    <h2>Artımlı Güncelleme</h2>
    {status[result.status] && <p role="status">{status[result.status]}</p>}
    {metrics.some(([, , amount]) => amount !== undefined) &&
      <ul className="job-source-list">{metrics.map(([field, label, amount]) => amount !== undefined &&
        <li key={field}><Semantic field={field} label={label} /> <strong>{amount.toLocaleString('tr-TR')}</strong></li>)}</ul>}
    {result.status === 'NO_CHANGE' && result.previous_job &&
      <Button onClick={() => openPrevious(result.previous_job!)}>Önceki Paketi İncele</Button>}
  </section>
}

function ProjectDialog({ record, close, saved }: { record?: Row; close: () => void; saved: (row: Row) => void }) {
  const [form] = Form.useForm()
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)
  async function submit(values: { code: string; display_name: string }) {
    setSaving(true); setError('')
    try {
      saved(await api<Row>(record ? '/projects/' + String(record.id) : '/projects', {
        method: record ? 'PUT' : 'POST', headers: record ? { 'If-Match': String(record.resource_version) } : undefined,
        body: JSON.stringify({ code: values.code.trim(), display_name: values.display_name.trim() }),
      }))
    } catch (reason) { setError((reason as Error).message) }
    finally { setSaving(false) }
  }
  return <Modal open title={record ? 'Seçili Projeyi Düzenle' : 'Yeni Proje'} onCancel={close} onOk={() => form.submit()}
    okText="Kaydet" cancelText="Vazgeç" confirmLoading={saving}>
    {error && <Alert type="error" title={error} role="alert" />}
    <Form form={form} layout="vertical" initialValues={record} onFinish={submit}>
      <Form.Item name="display_name" label="Proje Adı" rules={[{ required: true, whitespace: true, max: 128 }]}><Input /></Form.Item>
      <Form.Item name="code" label="Yetkili Proje Kodu" rules={[{ required: true, pattern: /^[a-z][a-z0-9-]{1,31}$/ }]}>
        <Input disabled={Boolean(record)} />
      </Form.Item>
    </Form>
  </Modal>
}

function BuildTotals({ counts }: { counts: Record<string, number> }) {
  const values = [
    ['jobs', 'Toplam', Object.values(counts).reduce((sum, value) => sum + value, 0)],
    ['SUCCEEDED', 'Başarılı', counts.SUCCEEDED ?? 0],
    ['RUNNING', 'Devam Eden', (counts.QUEUED ?? 0) + (counts.RUNNING ?? 0) + (counts.CANCELLING ?? 0)],
    ['FAILED', 'Başarısız veya Kesintili', (counts.FAILED ?? 0) + (counts.INTERRUPTED ?? 0)],
    ['CANCELLED', 'İptal Edilen', counts.CANCELLED ?? 0],
  ] as const
  return <section className="overview-totals job-totals" aria-label="Derleme Özeti">
    {values.map(([field, label, value]) => <div key={label}>
      <Semantic field={field} status={field !== 'jobs'} label={label} /><strong>{value.toLocaleString('tr-TR')}</strong>
    </div>)}
  </section>
}

function BuildHistoryBars({ data, field, heading }: { data: Row[]; field: 'duration_ms' | 'cost_nano_usd'; heading: string }) {
  const points = data.flatMap(row => typeof row[field] === 'number' && row[field] >= 0
    ? [{ id: String(row.id), date: String(row.created_at), value: row[field] }] : [])
  if (points.length < 2) return null
  const max = Math.max(...points.map(point => point.value), 1)
  const seconds = field === 'duration_ms'
  const number = new Intl.NumberFormat('tr-TR', { maximumFractionDigits: seconds ? 2 : 9 })
  return <section className="overview-panel" aria-label={heading}>
    <h2>{heading}</h2>
    <p className="muted">{seconds ? 'Başlangıçtan tamamlanmaya kadar geçen saniye' : 'Bildirilen kullanımdan hesaplanan USD'}</p>
    <ul className="coverage-bars">{points.map(point => <li key={point.id}>
      <div><time dateTime={point.date}>{formatDateTime(point.date)}</time>
        <b>{number.format(point.value / (seconds ? 1000 : 1e9))}</b></div>
      <progress value={point.value} max={max} aria-label={`${heading} · ${formatDateTime(point.date)}`} />
    </li>)}</ul>
  </section>
}

function ActivationDialog({ record, project, onClose, onDone }: {
  record: Row; project: string; onClose: () => void; onDone: () => void
}) {
  const [form] = Form.useForm()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = async (fields: Record<string, string>) => {
    setBusy(true)
    setError('')
    try {
      const activations = await api<Listing>(queryPath('/activations', { project_id: project, limit: '100' }))
      const active = activations.items.find(row => row.environment_key === fields.environment_key && row.status === 'ACTIVATED')
      if (!active && activations.next_cursor) throw new Error('Etkin yayın kaydı doğrulanamadı.')
      await api('/activations', { method: 'POST', body: JSON.stringify({
        ...fields, package_id: record.package_id, expected_active_package_id: active?.package_id ?? null,
      }) })
      onDone()
    } catch (reason) { setError((reason as Error).message) } finally { setBusy(false) }
  }
  return <Modal open title="Yayın Makbuzuyla Etkinleştir" okText="Etkinleştir" cancelText="Vazgeç"
    onCancel={onClose} onOk={() => form.submit()} confirmLoading={busy}>
    {error && <Alert title={error} type="error" role="alert" />}
    <Form form={form} layout="vertical" onFinish={submit}>
      {[
        ['environment_key', 'Hedef Ortam'],
        ['application_release_id', 'Uygulama Yayın Kimliği'],
        ['deployment_manifest_handle', 'Dağıtım Makbuzu Kimliği'],
      ].map(([key, label]) => <Form.Item key={key} name={key} label={label}
        rules={[{ required: true, message: 'Bu alanı doldurun.' }]}><Input /></Form.Item>)}
    </Form>
  </Modal>
}

function Screen({ page, project, navigate, jobId }: { page: Exclude<Page, 'sources' | 'catalog' | 'settings'>;
  project: string; navigate: Navigation; jobId: string }) {
  const [filter, setFilter] = useState('')
  const [query, setQuery] = useState('')
  const [filtersOpen, setFiltersOpen] = useState(true)
  const [reload, setReload] = useState(0)
  const [selectedJobId, setSelectedJobId] = useState('')
  const [trackedJob, setTrackedJob] = useState<Row>()
  const [jobProgress, setJobProgress] = useState<JobProgressUpdate>()
  const [streamRun, setStreamRun] = useState(0)
  const [dialog, setDialog] = useState(false)
  const [publish, setPublish] = useState<Row>()
  const [actionError, setActionError] = useState('')
  const [difference, setDifference] = useState<PackageDifference>()
  const [technicalDetails, setTechnicalDetails] = useState(false)
  const [detailController, setDetailController] = useState<AbortController | null>(null)
  useEffect(() => () => { detailController?.abort() }, [detailController])
  useEffect(() => {
    if ((page !== 'jobs' && page !== 'usage') || !jobId) return
    const controller = new AbortController()
    api<Row>(queryPath('/jobs/' + encodeURIComponent(jobId), { project_id: project }), { signal: controller.signal })
      .then(row => {
        if (controller.signal.aborted) return
        if (row.project_id !== project) {
          setActionError('Bu iş seçili projeye ait değil.')
          return
        }
        setTrackedJob(row)
        if (page === 'usage') setSelectedJobId(current => current || String(row.id))
      })
      .catch((reason: Error) => { if (!controller.signal.aborted) setActionError(reason.message) })
    return () => controller.abort()
  }, [page, project, jobId, reload])
  const jobOptions = useList(page === 'usage' ? queryPath('/jobs', { project_id: project, limit: '100' }) : undefined, reload)
  const usageJobs = [...(jobOptions.data?.items ?? [])]
  if (page === 'usage' && trackedJob && !usageJobs.some(row => row.id === trackedJob.id)) usageJobs.push(trackedJob)
  usageJobs.sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)))
  const selectedJob = selectedJobId || (jobId ? '' : String(usageJobs[0]?.id ?? ''))
  const path = page === 'usage' ? (selectedJob ? queryPath('/jobs/' + encodeURIComponent(selectedJob) + '/model-calls',
    { limit: '100', project_id: project }) : undefined)
    : page === 'overview' ? undefined : queryPath(endpoints[page], {
      project_id: project, limit: '100',
    })
  const list = useList(path, reload)
  const buildMetrics = useList(page === 'jobs' ? queryPath('/build-metrics', { project_id: project }) : undefined, reload)
  const rows = list.data?.items.map(row => {
    if (page === 'packages') return {
      ...row, source_scope_label: row.source_scope === 'full' ? 'Tam Proje' : row.source_scope === 'partial' ? 'Kısmi Tarama' : null,
    } as Row
    if (page === 'jobs') row = { ...row, source_scope_label: row.source_scope === 'partial' ? 'Kısmi Tarama' :
      row.source_scope === 'full' ? 'Tam Proje' : null }
    if (page === 'jobs' && jobProgress && row.id === jobProgress.jobId &&
      jobProgress.eventId > Number(row.last_event_id ?? 0)) return {
        ...row, stage: jobProgress.stage ?? row.stage, status: jobProgress.status ?? row.status,
        completed_units: jobProgress.completed_units ?? row.completed_units,
        total_units: jobProgress.total_units === undefined ? row.total_units : jobProgress.total_units,
      }
    return row
  }).filter(row => !query || titles[page].some(
    field => String(row[field] ?? '').toLocaleLowerCase('tr').includes(query.toLocaleLowerCase('tr')),
  )) ?? []
  const reset = useCallback(() => setReload(value => value + 1), [])
  const change = async (route: string, close: () => void, follow = false) => {
    setActionError('')
    try {
      const response = await api<Row>(route, { method: 'POST' })
      if (follow) setTrackedJob(response)
      if (route.endsWith('/resume')) {
        setJobProgress(undefined)
        setStreamRun(value => value + 1)
      }
      close(); reset()
    }
    catch (reason) { setActionError((reason as Error).message) }
  }
  const jobActions = (row: Row, close: () => void) => <>
    <Button onClick={() => { close(); navigate('jobs', '', '', String(row.id)) }}>Akışı İzle</Button>
    {row.package_id ? <Button onClick={() => { close(); navigate('catalog', '', '', String(row.id)) }}>Üretilen Bilgileri İncele</Button> : null}
    {['QUEUED', 'RUNNING'].includes(String(row.status)) && <Button danger onClick={() => change('/jobs/' + row.id + '/cancel', close, true)}>İptal Et</Button>}
    {['FAILED', 'INTERRUPTED'].includes(String(row.status)) && <Button onClick={() => change('/jobs/' + row.id + '/resume', close, true)}>Devam Et</Button>}
  </>
  function openRecord(row: Row) {
    setActionError('')
    if (page !== 'packages' && (page !== 'jobs' || !row.package_id)) return
    const controller = new AbortController()
    setDetailController(controller)
    api<PackageDifference>('/packages/' + encodeURIComponent(String(row.package_id)) + '/difference', { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setDifference(result) })
      .catch(reason => { if (!controller.signal.aborted) setActionError((reason as Error).message) })
  }
  const isBuild = page === 'jobs' || page === 'usage' || page === 'packages'
  const alert = list.error || jobOptions.error
  const usageEmpty = !selectedJob ? jobId || jobOptions.loading ? undefined : 'Bu projede derleme işi bulunamadı.'
    : list.data?.items.length === 0 ? 'Bu işte model çağrısı kaydedilmedi.' : undefined
  const activeJob = trackedJob ?? (page === 'jobs' && !jobId
    ? list.data?.items.find(row => ['QUEUED', 'RUNNING'].includes(String(row.status))) : undefined)
  const incrementalReport = activeJob?.incremental as IncrementalReport | undefined
  const observedJob = page === 'jobs' && !jobId && activeJob ? String(activeJob.id) : ''
  useEffect(() => {
    if (!observedJob) return
    const controller = new AbortController()
    api<Row>(queryPath('/jobs/' + encodeURIComponent(observedJob), { project_id: project }), { signal: controller.signal })
      .then(row => { if (!controller.signal.aborted && row.project_id === project) setTrackedJob(row) })
      .catch((reason: Error) => { if (!controller.signal.aborted) setActionError(reason.message) })
    return () => controller.abort()
  }, [observedJob, project, reload])
  const analysisJob = page === 'usage' ? selectedJob : page === 'jobs' && activeJob ? String(activeJob.id) : ''
  if (page === 'overview') return <>
    <header className="page-title"><h1><Semantic field="overview" /></h1></header>
    <Overview project={project} showSources={() => navigate('sources')} showJobs={() => navigate('jobs')}
      discover={(selected, selectedKind, entity, relation) => navigate('catalog', selected, selectedKind, jobId, entity, relation)} />
  </>
  return <>
    <header className="page-title">
      <h1><Semantic field={isBuild ? 'jobs' : page} /></h1>
      {page === 'jobs' && <Button type="primary" onClick={() => setDialog(true)} icon={<Plus size={17} />}>Derle</Button>}
    </header>
    {isBuild && <Tabs activeKey={page} onChange={key => navigate(key as Page, '', '', key === 'usage' ? String(activeJob?.id ?? jobId) : '')} items={buildTabs.map(key => ({
      key, label: <Semantic field={key} label={key === 'jobs' ? 'Derleme Geçmişi' : undefined} />,
    }))} />}
    <section className="filters" aria-label="Filtreler">
      <div className="filter-heading">
        <button type="button" className="plain" aria-expanded={filtersOpen} aria-controls="filters" onClick={() => setFiltersOpen(!filtersOpen)}>
          {filtersOpen ? <ChevronUp size={17} /> : <ChevronDown size={17} />} Filtreler
        </button>
        <Button type="text" onClick={reset} icon={<RefreshCw size={16} />}>Yenile</Button>
      </div>
      {filtersOpen && <form id="filters" onSubmit={event => { event.preventDefault(); setQuery(filter.trim()) }}>
        {page === 'usage' && <Select aria-label="Derleme İşi" placeholder="Derleme İşi" value={selectedJob || undefined}
          onChange={setSelectedJobId} options={usageJobs.map(row => ({
            label: `${formatDateTime(String(row.created_at))} · ${jobStages[String(row.stage)] ?? row.stage}`,
            value: String(row.id),
          }))} />}
        <Input aria-label="Arama Metni" value={filter} onChange={event => setFilter(event.target.value)}
          allowClear placeholder="Kayıtlarda ara" />
        <Button type="primary" htmlType="submit">Sorgula</Button>
      </form>}
    </section>
    {(alert || (page === 'jobs' || page === 'usage') && actionError) &&
      <Alert type="error" title={alert || actionError} role="alert" />}
    {page === 'jobs' && buildMetrics.data?.job_counts && <BuildTotals counts={buildMetrics.data.job_counts} />}
    {page === 'jobs' && activeJob && Array.isArray(activeJob.source_names) && activeJob.source_names.length > 0 &&
      <section className="overview-panel" aria-label="Seçili Tarama">
        <div className="overview-heading">
          <h2>{activeJob.source_scope === 'partial' ? 'Kısmi Tarama' : 'Tarama'}</h2>
        </div>
        <ul className="job-source-list">{activeJob.source_names.map((name, index) =>
          <li key={index}><Semantic field="source_name" label={String(name)} /></li>)}</ul>
      </section>}
    {page === 'jobs' && incrementalReport && <IncrementalResult
      result={incrementalReport}
      openPrevious={id => navigate('catalog', '', '', id)} />}
    {page === 'jobs' && activeJob?.status === 'SUCCEEDED' &&
      incrementalReport?.status !== 'NO_CHANGE' &&
      <JobOutcome key={"outcome:" + String(activeJob.id)} row={activeJob} project={project}
      openKnowledge={() => navigate('catalog', '', '', String(activeJob.id))}
      openUsage={() => navigate('usage', '', '', String(activeJob.id))} />}
    {page === 'jobs' && activeJob &&
      <JobProgress key={"progress:" + String(activeJob.id) + ':' + streamRun} job={activeJob} onSettled={reset} onUpdate={setJobProgress} />}
    {analysisJob && <JobAnalysis key={"analysis:" + analysisJob} project={project} job={analysisJob} usageOnly={page === 'usage'} reload={reload} />}
    {page === 'jobs' && buildMetrics.data && <div className="overview-layout">
      <BuildHistoryBars data={buildMetrics.data.items} field="duration_ms" heading="Derleme Süreleri" />
      <BuildHistoryBars data={buildMetrics.data.items} field="cost_nano_usd" heading="Model Maliyeti" />
    </div>}
    {page === 'usage' && usageEmpty && <Alert type="info" title={usageEmpty} role="status" />}
    {page === 'usage' ? rows.length > 0 && <details className="overview-panel" onToggle={event => setTechnicalDetails(event.currentTarget.open)}>
      <summary>Teknik Deneme Ayrıntıları</summary>
      {technicalDetails && <DataGrid rows={rows} keys={titles.usage} label="Model Denemeleri" loading={list.loading} />}
    </details> :
    <DataGrid key={page} rows={rows} keys={titles[page]}
      detailKeys={page === 'jobs' ? [] : titles[page]} detailWidth={page === 'jobs' ? 820 : undefined}
      loading={list.loading}
      onOpen={openRecord}
      onClose={() => { setDetailController(null); setDifference(undefined); setActionError('') }}
      detailContent={row => <>
        {actionError && <Alert title={actionError} type="error" role="alert" />}
        {page === 'jobs' && <>
          <JobOutcome key={String(row.id)} row={row} project={project}
            openKnowledge={() => navigate('catalog', '', '', String(row.id))}
            openUsage={() => navigate('usage', '', '', String(row.id))} />
          <JobAnalysis project={project} job={String(row.id)} usageOnly={false} reload={reload} />
        </>}
        {difference && <section aria-label="Paket Farkı"><h3>Paket Farkı</h3>
          {difference.available ? <>
            {difference.baseline_at && <p className="muted">Önceki başarılı paket · {formatDateTime(difference.baseline_at)}</p>}
            <ul className="coverage-bars">{(['added', 'updated', 'removed'] as const).map(key => {
              const amount = difference[key] ?? 0
              return <li key={key}><Semantic field={key} label={key === 'added' ? 'Eklenen' : key === 'updated' ? 'Güncellenen' : 'Kaldırılan'} />
                <progress aria-label={`${key === 'added' ? 'Eklenen' : key === 'updated' ? 'Güncellenen' : 'Kaldırılan'} nesne sayısı`}
                  value={amount} max={Math.max(1, difference.added ?? 0, difference.updated ?? 0, difference.removed ?? 0)} />
                <small>{amount.toLocaleString('tr-TR')} nesne</small>
              </li>
            })}</ul>
          </> : <p className="muted">Karşılaştırılacak önceki paket yok.</p>}
        </section>}
      </>}
      actions={(row, close) => page === 'jobs' ? jobActions(row, close) :
        page === 'packages' && row.source_scope === 'full' && row.blocking_issue_count === 0 && row.enrichment_blocked !== true
          ? row.status === 'VALIDATED' ? <Button onClick={() => change('/packages/' + row.package_id + '/approve', close)}>Onayla</Button> :
            row.status === 'APPROVED' ? <Button type="primary" onClick={() => { close(); setPublish(row) }}>Etkinleştir</Button> : undefined
          : undefined}
    />}
    {list.data?.next_cursor && <Button onClick={list.more} loading={list.loading}>Daha Fazla Yükle</Button>}
    {dialog && <BuildDialog project={project} onJobStarted={row => navigate('jobs', '', '', String(row.id))}
      close={() => setDialog(false)} />}
    {publish && <ActivationDialog record={publish} project={project} onClose={() => setPublish(undefined)}
      onDone={() => { setPublish(undefined); reset() }} />}
  </>
}

function readLocation() {
  const [fragment, search] = window.location.hash.slice(1).split('?', 2)
  const next = fragment === 'jobs/usage' ? 'usage' : fragment === 'jobs/packages' ? 'packages' : fragment
  const page = pages.find(value => value === next) ?? 'overview'
  const filters = new URLSearchParams(search)
  return { page, component: filters.get('component') ?? '', kind: filters.get('kind') ?? '', jobId: filters.get('job') ?? '', entity: filters.get('entity') ?? '', relation: filters.get('relation') ?? '' }
}

function Cortex() {
  const [{ page, component, kind, jobId, entity, relation }, setLocation] = useState(readLocation)
  const [dark, setDark] = useState(false)
  const [project, setProject] = useState('')
  const [projectVersion, setProjectVersion] = useState(0)
  const [projectDialog, setProjectDialog] = useState<'add' | 'edit'>()
  const [projectMenuOpen, setProjectMenuOpen] = useState(false)
  const main = useRef<HTMLElement>(null)
  const projects = useList('/projects', projectVersion)
  const projectRecord = project ? projects.data?.items.find(row => row.id === project) : projects.data?.items[0]
  const availableProject = projectRecord?.id
  useEffect(() => { document.documentElement.dataset.theme = dark ? 'dark' : 'light' }, [dark])
  useEffect(() => {
    const sync = () => {
      const legacy = window.location.hash
      if (legacy === '#usage' || legacy === '#packages') history.replaceState(null, '', '#jobs/' + legacy.slice(1))
      setLocation(readLocation())
    }
    sync()
    window.addEventListener('hashchange', sync)
    return () => window.removeEventListener('hashchange', sync)
  }, [])
  const navigate: Navigation = (next, selectedComponent = '', selectedKind = '', selectedJob = '', selectedEntity = '', selectedRelation = '') => {
    const params = new URLSearchParams()
    if (selectedComponent) params.set('component', selectedComponent)
    if (selectedKind) params.set('kind', selectedKind)
    if (selectedJob) params.set('job', selectedJob)
    if (selectedEntity) params.set('entity', selectedEntity)
    if (selectedRelation) params.set('relation', selectedRelation)
    const fragment = next === 'usage' || next === 'packages' ? 'jobs/' + next : next
    setLocation({ page: next, component: selectedComponent, kind: selectedKind, jobId: selectedJob, entity: selectedEntity, relation: selectedRelation })
    window.location.hash = fragment + (params.size ? '?' + params.toString() : '')
  }
  const canManageProjects = projects.data?.can_manage_projects === true
  const projectItems: MenuProps['items'] = projects.data?.items.map(row => ({
    key: 'project:' + String(row.id),
    label: <Semantic field={row.id === availableProject ? 'selected_project' : 'project'} label={String(row.display_name)} />,
  })) ?? []
  if (canManageProjects) {
    if (projectItems.length) projectItems.push({ type: 'divider' }, {
      key: 'edit', label: <Semantic field="edit_project" />,
    })
    projectItems.push({ key: 'add', label: <Semantic field="add_project" /> })
  }
  const onProjectAction: MenuProps['onClick'] = ({ key }) => {
    setProjectMenuOpen(false)
    if (key === 'add' || key === 'edit') {
      if (canManageProjects) setProjectDialog(key)
      return
    }
    const next = key.slice('project:'.length)
    if (next === availableProject) return
    if (component || kind || jobId || entity) navigate(page)
    setProjectDialog(undefined)
    setProject(next)
  }

  return <ConfigProvider locale={trTR} theme={{
    algorithm: dark ? theme.darkAlgorithm : theme.defaultAlgorithm,
    token: { colorPrimary: dark ? '#fa737e' : '#b91727', borderRadius: 8, fontFamily: '"Open Sans", Arial, sans-serif' },
  }}>
    <AntApp>
      <div className="shell" data-theme={dark ? 'dark' : 'light'}>
        <a className="skip" href="#main" onClick={event => { event.preventDefault(); main.current?.focus() }}>Ana İçeriğe Geç</a>
        <div className="topbar">
          <div className="brand"><img src="/brand/innova-logo.svg" alt="İnnova" /><b>Cortex</b></div>
          <div className="top-tools">
            <Dropdown trigger={['click']} open={projectMenuOpen} onOpenChange={setProjectMenuOpen} menu={{
              items: projectItems, onClick: onProjectAction, selectable: true,
              selectedKeys: availableProject ? ['project:' + String(availableProject)] : [],
            }} placement="bottomRight" disabled={!projectItems.length}>
              <Button className="project-picker" aria-label="Proje Seç" aria-haspopup="menu"
                aria-expanded={projectMenuOpen} icon={<ChevronDown size={16} />} iconPlacement="end">
                <span>{projectRecord?.display_name ? String(projectRecord.display_name) : 'Proje Seç'}</span>
              </Button>
            </Dropdown>
            <Button icon={dark ? <Sun size={18}/> : <Moon size={18}/>}
              aria-label={dark ? 'Açık Temaya Geç' : 'Koyu Temaya Geç'} onClick={() => setDark(!dark)} />
          </div>
        </div>
        <nav className="rail" aria-label="Yönetim Menüleri">{menu.map(item => <a key={item} href={'#' + item}
          onClick={event => { event.preventDefault(); navigate(item) }}
          aria-current={page === item || (item === 'jobs' && (page === 'usage' || page === 'packages')) ? 'page' : undefined}>
          <Semantic field={item} /></a>)}</nav>
        <main id="main" ref={main} tabIndex={-1}>
          {projects.error ? <Alert type="error" title={projects.error} role="alert" /> : projects.loading ? <Spin /> :
            page === 'settings' ? <>
              <header className="page-title"><h1><Semantic field="settings" /></h1></header>
              <SettingsPage key={String(availableProject ?? '')} project={availableProject ? String(availableProject) : undefined} />
            </> : availableProject ? (page === 'sources'
              ? <SourcesPage key={String(availableProject)} project={String(availableProject)}
                openJob={row => navigate('jobs', '', '', String(row.id))} />
              : page === 'catalog' ? <CatalogPage key={JSON.stringify([availableProject, component, kind, jobId, entity, relation])}
                project={String(availableProject)} initialComponent={component} initialKind={kind} initialEntity={entity} initialRelation={relation} jobId={jobId}
                fullContext={() => navigate('catalog')} />
              : <Screen key={JSON.stringify([availableProject, page, component, kind, jobId])} page={page}
                project={String(availableProject)} navigate={navigate} jobId={jobId} />) :
              <Alert type="info" title="Hesabınızla erişebileceğiniz bir proje bulunamadı."
                action={<Button onClick={() => navigate('settings')}>Ayarlar</Button>} />}
          {canManageProjects && projectDialog && <ProjectDialog record={projectDialog === 'edit' ? projectRecord : undefined}
            close={() => setProjectDialog(undefined)} saved={row => {
              if (row.id !== availableProject && (component || kind || jobId || entity)) navigate(page)
              setProjectDialog(undefined)
              setProject(String(row.id))
              setProjectVersion(value => value + 1)
            }} />}
        </main>
      </div>
    </AntApp>
  </ConfigProvider>
}

const root = document.getElementById('root')
if (root) createRoot(root).render(<Cortex />)
