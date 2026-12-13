import { Alert, App as AntApp, Button, ConfigProvider, Dropdown, Form, Input, Modal, Select, Space, Spin, Tabs, theme } from 'antd'
import type { MenuProps } from 'antd'
import trTR from 'antd/locale/tr_TR'
import { ChevronDown, ChevronUp, Moon, Plus, RefreshCw, Sun } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, queryPath, type Listing } from './api'
import { audit, DataGrid, formatDateTime, type Row } from './grid'
import { JobProgress, type JobProgressUpdate } from './job-progress'
import { JobAnalysis } from './job-analysis'
import { Overview } from './overview'
import { KnowledgeGraph, proofLocation, type KnowledgeRelation, type KnowledgeNode } from './knowledge-graph'
import { Semantic, fields, jobStages, sourceKinds } from './semantic'
import { SettingsPage } from './settings-page'
import { SourcesPage } from './sources-page'
import { useList } from './use-list'
import './styles.css'

const pages = ['overview', 'sources', 'jobs', 'usage', 'packages', 'catalog', 'settings'] as const
const menu = ['overview', 'sources', 'jobs', 'catalog', 'settings'] as const
const buildTabs = ['jobs', 'usage', 'packages'] as const
type Page = typeof pages[number]
type PackageDifference = { available: boolean; baseline_at?: string; added?: number; updated?: number; removed?: number }
const descriptions: Record<Page, string> = {
  overview: 'Paketin proje hakkında sunduğu nesneler, bağlantılar ve kaynak kapsamı.',
  sources: 'Seçili projeye dosya yükleyin veya Bitbucket deposu ekleyin.',
  jobs: 'Derleme aşamalarını ve kalıcı iş kayıtlarını inceleyin.',
  usage: 'Model denemelerini, token kullanımını ve tutar durumunu inceleyin.',
  packages: 'Aday ve onaylanmış paketlerin doğrulama durumunu inceleyin.',
  catalog: 'İncelenen bilgi paketinde nesneleri, ilişkileri ve kaynak kanıtlarını bulun.',
  settings: 'Bağlantı ve model profillerini inceleyin.',
}
const titles: Record<Page, string[]> = {
  overview: ['id', 'stage', 'status', 'completed_units', ...audit],
  sources: ['source_name', 'component_id', 'kind', 'subpath', 'default_branch', 'updated_at'],
  jobs: ['stage', 'status', 'completed_units', 'total_units', 'created_at'],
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
type Navigation = (page: Page, component?: string, kind?: string, job?: string) => void
type Relations = { items: KnowledgeRelation[]; nodes?: KnowledgeNode[]; partial: boolean }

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
  const submit = async (values: { source_ids: string[]; build_mode: string }) => {
    if (submitting.current) return
    submitting.current = true
    setBusy(true); setError('')
    try {
      requestKey.current ??= crypto.randomUUID()
      const row = await api<Row>('/jobs', { method: 'POST', headers: { 'Idempotency-Key': requestKey.current },
        body: JSON.stringify({ project_id: project, ...values }),
      })
      if (mounted.current && row.project_id === project) { close(); onJobStarted(row) }
    } catch (reason) { setError((reason as Error).message) }
    finally { submitting.current = false; setBusy(false) }
  }
  return <Modal open title="Taramayı Başlat" okText="Taramayı Başlat" cancelText="Vazgeç"
    onCancel={busy ? undefined : close} onOk={() => form.submit()} confirmLoading={busy} destroyOnHidden>
    {(error || sources.error) && <Alert type="error" title={error || sources.error} role="alert" />}
    <Form form={form} layout="vertical" onFinish={submit} onValuesChange={() => { requestKey.current = undefined }}
      initialValues={{ build_mode: 'reuse_validated_cache' }}>
      <Form.Item name="source_ids" label="Kaynaklar" rules={[{ required: true, message: 'En az bir kaynak seçin.' }]}>
        <Select mode="multiple" optionFilterProp="label" options={sources.data?.items.map(row => ({
          value: String(row.id), label: `${row.source_name} · ${sourceKinds[String(row.kind)] ?? row.kind}`,
        }))} />
      </Form.Item>
      {sources.data?.next_cursor && <Button onClick={sources.more} loading={sources.loading}>Daha Fazla Kaynak Yükle</Button>}
      <Form.Item name="build_mode" label="Derleme Türü"><Select options={[
        { value: 'full', label: 'Tam Derleme' }, { value: 'reuse_validated_cache', label: 'Doğrulanmış Sonuçları Kullan' },
      ]} /></Form.Item>
    </Form>
  </Modal>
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

function Screen({ page, project, navigate, component, kind, jobId }: { page: Page; project: string;
  navigate: Navigation; component: string; kind: string; jobId: string }) {
  const [filter, setFilter] = useState('')
  const [query, setQuery] = useState('')
  const [filtersOpen, setFiltersOpen] = useState(true)
  const [reload, setReload] = useState(0)
  const [selectedJobId, setSelectedJobId] = useState('')
  const [trackedJob, setTrackedJob] = useState<Row>()
  const [jobProgress, setJobProgress] = useState<JobProgressUpdate>()
  const [dialog, setDialog] = useState(false)
  const [publish, setPublish] = useState<Row>()
  const [actionError, setActionError] = useState('')
  const [proofs, setProofs] = useState<Row[]>([])
  const [relations, setRelations] = useState<Relations>()
  const [relationEntity, setRelationEntity] = useState('')
  const [direction, setDirection] = useState('both')
  const [depth, setDepth] = useState('1')
  const [difference, setDifference] = useState<PackageDifference>()
  const [technicalDetails, setTechnicalDetails] = useState(false)
  const [proofController, setProofController] = useState<AbortController | null>(null)
  useEffect(() => () => { proofController?.abort() }, [proofController])
  useEffect(() => {
    if (!relationEntity) return
    const controller = new AbortController()
    setRelations(undefined)
    api<Relations>(queryPath('/catalog/relations', { project_id: project, entity_id: relationEntity, direction, depth,
      ...(jobId ? { job_id: jobId } : {}) }),
      { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setRelations(result) })
      .catch((reason: Error) => { if (!controller.signal.aborted) setActionError(reason.message) })
    return () => controller.abort()
  }, [project, jobId, relationEntity, direction, depth])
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
      project_id: project, limit: '100', ...(page === 'catalog' ? { query, component, kind, ...(jobId ? { job_id: jobId } : {}) } : {}),
    })
  const list = useList(path, reload)
  const buildMetrics = useList(page === 'jobs' ? queryPath('/build-metrics', { project_id: project }) : undefined, reload)
  const rows = list.data?.items.map(row => {
    if (page === 'packages') return {
      ...row, source_scope_label: row.source_scope === 'full' ? 'Tam Proje' : row.source_scope === 'partial' ? 'Kısmi Tarama' : null,
    } as Row
    if (page === 'jobs' && jobProgress && row.id === jobProgress.jobId &&
      jobProgress.eventId > Number(row.last_event_id ?? 0)) return {
        ...row, stage: jobProgress.stage ?? row.stage, status: jobProgress.status ?? row.status,
        completed_units: jobProgress.completed_units ?? row.completed_units,
        total_units: jobProgress.total_units === undefined ? row.total_units : jobProgress.total_units,
      }
    return row
  }).filter(row => page === 'catalog' || !query || titles[page].some(
    field => String(row[field] ?? '').toLocaleLowerCase('tr').includes(query.toLocaleLowerCase('tr')),
  )) ?? []
  const reset = useCallback(() => setReload(value => value + 1), [])
  const change = async (route: string, close: () => void, follow = false) => {
    setActionError('')
    try {
      const response = await api<Row>(route, { method: 'POST' })
      if (follow) setTrackedJob(response)
      close(); reset()
    }
    catch (reason) { setActionError((reason as Error).message) }
  }
  const jobActions = (row: Row, close: () => void) => <>
    <Button onClick={() => { close(); navigate('jobs', '', '', String(row.id)) }}>Akışı İzle</Button>
    {['QUEUED', 'RUNNING'].includes(String(row.status)) && <Button danger onClick={() => change('/jobs/' + row.id + '/cancel', close, true)}>İptal Et</Button>}
    {['FAILED', 'INTERRUPTED'].includes(String(row.status)) && <Button onClick={() => change('/jobs/' + row.id + '/resume', close, true)}>Devam Et</Button>}
  </>
  function openRecord(row: Row) {
    setActionError('')
    if (page === 'catalog' || page === 'packages') {
      const controller = new AbortController()
      setProofController(controller)
      const options = { signal: controller.signal }
      const report = (reason: Error) => { if (!controller.signal.aborted) setActionError(reason.message) }
      if (page === 'packages') {
        api<PackageDifference>('/packages/' + encodeURIComponent(String(row.package_id)) + '/difference', options)
          .then(result => { if (!controller.signal.aborted) setDifference(result) }).catch(report)
        return
      }
      setRelationEntity(String(row.entity_id))
      if (Array.isArray(row.evidence_ids) && row.evidence_ids.length)
        api<Listing>(queryPath('/catalog/evidence', { project_id: project, ids: row.evidence_ids.join(','),
          ...(jobId ? { job_id: jobId } : {}) }), options)
          .then(result => { if (!controller.signal.aborted) setProofs(result.items) }).catch(report)
    }
  }
  if (page === 'overview') return <>
    <header className="page-title"><div><h1><Semantic field="overview" /></h1><p>{descriptions.overview}</p></div></header>
    <Overview project={project} showSources={() => navigate('sources')} showJobs={() => navigate('jobs')}
      discover={(selected, selectedKind) => navigate('catalog', selected, selectedKind)} />
  </>
  const isBuild = page === 'jobs' || page === 'usage' || page === 'packages'
  const alert = list.error || jobOptions.error
  const usageEmpty = !selectedJob ? jobId || jobOptions.loading ? undefined : 'Bu projede derleme işi bulunamadı.'
    : list.data?.items.length === 0 ? 'Bu işte model çağrısı kaydedilmedi.' : undefined
  const activeJob = trackedJob ?? (page === 'jobs' && !jobId
    ? list.data?.items.find(row => ['QUEUED', 'RUNNING'].includes(String(row.status))) : undefined)
  const analysisJob = page === 'usage' ? selectedJob : page === 'jobs' && activeJob ? String(activeJob.id) : ''
  return <>
    <header className="page-title">
      <div><h1><Semantic field={isBuild ? 'jobs' : page} /></h1><p>{descriptions[page]}</p></div>
      {page === 'jobs' && <Button type="primary" onClick={() => setDialog(true)} icon={<Plus size={17} />}>Derle</Button>}
    </header>
    {isBuild && <Tabs activeKey={page} onChange={key => navigate(key as Page, '', '', key === 'usage' ? jobId : '')} items={buildTabs.map(key => ({
      key, label: <Semantic field={key} label={key === 'jobs' ? 'Derleme Geçmişi' : undefined} />,
    }))} />}
    {page === 'catalog' && (component || kind) && <div className="overview-actions">
      <Semantic field="component_id" label={[component, fields[kind]?.label ?? kind].filter(Boolean).join(' / ')} />
      <Button onClick={() => navigate('catalog', '', '', jobId)}>Filtreyi Kaldır</Button>
    </div>}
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
          allowClear placeholder={page === 'catalog' ? 'Nesne adı veya terim' : 'Kayıtlarda ara'} />
        <Button type="primary" htmlType="submit">Sorgula</Button>
      </form>}
    </section>
    {(alert || (page === 'jobs' || page === 'usage') && actionError) &&
      <Alert type="error" title={alert || actionError} role="alert" />}
    {page === 'catalog' && jobId && <Alert type="info" title="Seçili taramanın sonucu"
      description="Yalnız bu tarama işinin kapsadığı kaynaklar gösteriliyor." role="status"
      action={<Button onClick={() => navigate('catalog')}>Projenin Tam Bağlamı</Button>} />}
    {page === 'catalog' && list.data?.available === false && <Alert type="warning" title="İncelenebilir bilgi paketi bulunamadı." role="status" />}
    {page === 'catalog' && list.data?.data_status === 'candidate' && <Alert type="info" title="Aday paket inceleniyor." role="status" />}
    {page === 'catalog' && list.data?.sources_changed && <Alert type="warning" title="Kaynaklar değişti. Yeni derleme gerekli." role="status" />}
    {page === 'jobs' && activeJob && Array.isArray(activeJob.source_names) && activeJob.source_names.length > 0 &&
      <section className="overview-panel" aria-label="Seçili Tarama">
        <div className="overview-heading">
          <h2>{activeJob.source_scope === 'partial' ? 'Kısmi Tarama' : 'Tarama'}</h2>
          {activeJob.package_id ? <Button onClick={() => navigate('catalog', '', '', String(activeJob.id))}>Sonucu İncele</Button> : null}
        </div>
        <ul className="job-source-list">{activeJob.source_names.map((name, index) =>
          <li key={index}><Semantic field="source_name" label={String(name)} /></li>)}</ul>
      </section>}
    {activeJob && (page !== 'usage' || activeJob.id === selectedJob) &&
      <JobProgress key={`${activeJob.id}:${activeJob.last_event_id}`} job={activeJob} onSettled={reset} onUpdate={setJobProgress} />}
    {analysisJob && <JobAnalysis key={analysisJob} project={project} job={analysisJob} usageOnly={page === 'usage'} reload={reload} />}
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
      detailKeys={page === 'jobs' ? [...new Set([...titles[page], ...audit])] : titles[page]}
      detailWidth={page === 'catalog' ? 1000 : undefined}
      loading={list.loading}
      onOpen={openRecord}
      onClose={() => { setProofController(null); setProofs([]); setRelations(undefined);
        setRelationEntity(''); setDirection('both'); setDepth('1'); setDifference(undefined); setActionError('') }}
      detailContent={row => <>
        {actionError && <Alert title={actionError} type="error" role="alert" />}
        {typeof row.candidate_summary === 'string' && <Alert title="Aday Model Açıklaması"
          description={row.candidate_summary} type="info" />}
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
        {relationEntity && <section aria-label={depth === '1' ? 'Doğrudan ilişkiler' : 'Dolaylı ilişkiler'}>
          <h3>{depth === '1' ? 'Doğrudan İlişkiler' : 'İlişki ve Lineage'}</h3>
          <Space wrap><Select aria-label="İlişki Yönü" value={direction} onChange={setDirection} options={[
            { value: 'both', label: 'Her İki Yön' }, { value: 'incoming', label: 'Gelen' }, { value: 'outgoing', label: 'Giden' },
          ]} /><Select aria-label="İlişki Derinliği" value={depth} onChange={setDepth} options={['1', '2', '3'].map(value => ({
            value, label: `${value} Adım`,
          }))} /></Space>
          <KnowledgeGraph project={project} jobId={jobId || undefined}
            focus={{ id: relationEntity, label: String(row.qualified_name), kind: String(row.kind) }}
            relations={relations?.items} nodes={relations?.nodes} partial={relations?.partial} />
        </section>}
        {proofs.map(row => <div className="proof" key={String(row.evidence_id)}>
          <Semantic field="evidence" /><p>{proofLocation(row)}</p>
          <code>{String(row.excerpt)}</code>
        </div>)}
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
  return { page, component: filters.get('component') ?? '', kind: filters.get('kind') ?? '', jobId: filters.get('job') ?? '' }
}

function Cortex() {
  const [{ page, component, kind, jobId }, setLocation] = useState(readLocation)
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
  const navigate: Navigation = (next, selectedComponent = '', selectedKind = '', selectedJob = '') => {
    const params = new URLSearchParams()
    if (selectedComponent) params.set('component', selectedComponent)
    if (selectedKind) params.set('kind', selectedKind)
    if (selectedJob) params.set('job', selectedJob)
    const fragment = next === 'usage' || next === 'packages' ? 'jobs/' + next : next
    setLocation({ page: next, component: selectedComponent, kind: selectedKind, jobId: selectedJob })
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
    if (component || kind || jobId) navigate(page)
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
              : <Screen key={JSON.stringify([availableProject, page, component, kind, jobId])} page={page}
                project={String(availableProject)} navigate={navigate} component={component} kind={kind} jobId={jobId} />) :
              <Alert type="info" title="Hesabınızla erişebileceğiniz bir proje bulunamadı."
                action={<Button onClick={() => navigate('settings')}>Ayarlar</Button>} />}
          {canManageProjects && projectDialog && <ProjectDialog record={projectDialog === 'edit' ? projectRecord : undefined}
            close={() => setProjectDialog(undefined)} saved={row => {
              if (row.id !== availableProject && (component || kind || jobId)) navigate(page)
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
