import { Alert, App as AntApp, Button, Checkbox, ConfigProvider, Form, Input, Modal, Popconfirm, Select, Space, Spin, Tabs, theme } from 'antd'
import trTR from 'antd/locale/tr_TR'
import { ArrowRight, ChevronDown, ChevronUp, Moon, Plus, RefreshCw, Settings2, Sun, Upload } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, queryPath, type Listing } from './api'
import { EmbeddingPreview } from './embedding-preview'
import { audit, DataGrid, formatDateTime, type Row } from './grid'
import { JobProgress } from './job-progress'
import { Overview, relationLabel } from './overview'
import { Semantic, fields, jobStages, sourceKinds } from './semantic'
import './styles.css'

const pages = ['overview', 'sources', 'jobs', 'usage', 'packages', 'catalog', 'settings'] as const
const menu = ['overview', 'sources', 'jobs', 'catalog'] as const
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
  packages: ['status', 'production_status', 'activation_allowed', 'blocking_issues', 'created_at'],
  catalog: ['display_name', 'qualified_name', 'kind', 'verification_status'],
  settings: ['label', 'server_profile', 'authentication', 'last_test_status'],
}
const endpoints: Record<Exclude<Page, 'usage'>, string> = {
  overview: '/jobs', sources: '/sources', jobs: '/jobs', packages: '/packages',
  catalog: '/catalog', settings: '/connections',
}
const profiles = ['model_alias', 'roles', 'operation', 'management_configured', 'enabled', 'blocked',
  'test_status', 'declared_input_limit', 'verified_input_limit']

function useList(route: string | undefined, refresh: number) {
  const [data, setData] = useState<Listing>()
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(Boolean(route))
  const paginationRequest = useRef<AbortController | null>(null)
  useEffect(() => {
    const controller = new AbortController()
    setError('')
    setLoading(Boolean(route))
    setData(undefined)
    if (route) api<Listing>(route, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setData(value) })
      .catch((reason: Error) => { if (!controller.signal.aborted) setError(reason.message) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => { controller.abort(); paginationRequest.current?.abort() }
  }, [route, refresh])
  const more = async () => {
    if (!data?.next_cursor || !route) return
    paginationRequest.current?.abort()
    const controller = new AbortController()
    paginationRequest.current = controller
    setLoading(true)
    try {
      const additional = await api<Listing>(route + (route.includes('?') ? '&' : '?') + 'cursor=' + encodeURIComponent(data.next_cursor),
        { signal: controller.signal })
      if (!controller.signal.aborted) setData(previous => ({ ...additional, items: [...previous?.items ?? [], ...additional.items] }))
    } catch (reason) { if (!controller.signal.aborted) setError((reason as Error).message) }
    finally { if (!controller.signal.aborted) setLoading(false) }
  }
  return { data, error, loading, more }
}

function ActionDialog({ page, project, onClose, refresh, edit, onJobStarted }: {
  page: Page; project: string; onClose: () => void; refresh: () => void; edit?: Row
  onJobStarted?: (job: Row) => void
}) {
  const [form] = Form.useForm()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [file, setFile] = useState<File>()
  const requestKey = useRef<string | undefined>(undefined)
  const sources = useList(page === 'jobs' ? queryPath('/sources', { project_id: project, limit: '100' }) : undefined, 0)
  const connections = useList(page === 'sources' ? queryPath('/connections', { project_id: project, limit: '100' }) : undefined, 0)
  const kind = Form.useWatch('kind', form)
  const caption = page === 'jobs' ? 'Taramayı Başlat' :
    page === 'settings' ? 'Bağlantı Ekle' : edit ? 'Kaynağı Düzenle' : 'Kaynak Ekle'
  const submit = async (values: Record<string, unknown>) => {
    setBusy(true); setError('')
    try {
      if (page === 'jobs') {
        requestKey.current ??= crypto.randomUUID()
        const job = await api<Row>('/jobs', { method: 'POST', headers: { 'Idempotency-Key': requestKey.current },
          body: JSON.stringify({ project_id: project, source_ids: values.source_ids, build_mode: values.build_mode }),
        })
        onJobStarted?.(job)
      }
      if (page === 'settings') await api('/connections', { method: 'POST', body: JSON.stringify({
        project_id: project, server_profile: 'kurum-bitbucket', ...values,
      }) })
      if (page === 'sources') {
        const isGit = values.kind === 'git'
        let handle = isGit ? null : edit?.input_handle ?? null
        if (!isGit && file) {
          const data = new FormData()
          data.set('file', file); data.set('project_id', project); data.set('kind', String(values.kind))
          handle = (await api<{ input_handle: string }>('/imports', { method: 'POST', body: data })).input_handle
        }
        if (!isGit && !handle) throw new Error('Bir kaynak dosyası seçin.')
        const options = { project_id: project, kind: values.kind, auto_build: Boolean(values.auto_build),
          required_for_publish: edit?.required_for_publish ?? true,
          ...(isGit ? { connection_profile_id: values.connection_profile_id,
            repository_ref: String(values.repository_ref ?? '').trim(),
            default_branch: String(values.default_branch ?? '').trim() || null,
            subpath: String(values.subpath ?? '').trim() || '.' } : { subpath: '.', input_handle: handle }),
        }
        await api(edit ? '/sources/' + edit.id : '/sources', {
          method: edit ? 'PUT' : 'POST', body: JSON.stringify(options),
          headers: edit ? { 'If-Match': String(edit.resource_version) } : undefined,
        })
      }
      refresh(); onClose()
    } catch (reason) { setError((reason as Error).message) } finally { setBusy(false) }
  }
  return <Modal open title={caption} okText={page === 'jobs' ? 'Taramayı Başlat' : 'Kaydet'} cancelText="Vazgeç" onCancel={onClose}
    onOk={() => form.submit()} confirmLoading={busy} destroyOnHidden>
    {error && <Alert type="error" title={error} role="alert" />}
    <Form form={form} layout="vertical" onFinish={submit}
      initialValues={{ kind: 'ddl_export', authentication: 'user_token', build_mode: 'full', auto_build: false,
        ...(edit ? { kind: edit.kind,
          default_branch: edit.default_branch, subpath: edit.subpath, repository_ref: edit.repository_ref,
          connection_profile_id: edit.connection_profile_id, auto_build: edit.auto_build } : {}) }}>
      {page === 'jobs' && <><Form.Item name="source_ids" label="Kaynaklar"
        rules={[{ required: true, message: 'En az bir kaynak seçin.' }]}>
        <Select mode="multiple" optionFilterProp="label" options={sources.data?.items.map(row => ({
          value: String(row.id), label: `${row.source_name}${row.kind === 'git' && row.subpath !== '.' ? ` · ${row.subpath}` : ''}`
            + ` · ${sourceKinds[String(row.kind)] ?? row.kind}`,
        }))} />
      </Form.Item><Form.Item name="build_mode" label="Derleme Türü"><Select options={[
        { value: 'full', label: 'Tam Derleme' }, { value: 'reuse_validated_cache', label: 'Doğrulanmış Sonuçları Kullan' },
      ]} /></Form.Item></>}
      {page === 'settings' && <>
        <Form.Item name="label" label="Bağlantı Adı" rules={[{ required: true, message: 'Bağlantı adı girin.' }]}><Input /></Form.Item>
        <Form.Item name="authentication" label="Kimlik Doğrulama"><Select options={[
          { value: 'user_token', label: 'Kullanıcı Tokenı' }, { value: 'user_password', label: 'Kullanıcı Parolası' },
          { value: 'repository_token', label: 'Depo Tokenı' }, { value: 'project_token', label: 'Proje Tokenı' },
        ]} /></Form.Item>
      </>}
      {page === 'sources' && <>
        <Form.Item name="kind" label="Kaynak Türü" rules={[{ required: true, message: 'Kaynak türünü seçin.' }]}>
          <Select disabled={Boolean(edit)} options={Object.entries(sourceKinds).map(([value, label]) => ({ value, label }))} />
        </Form.Item>
        {kind === 'git' ? <>
          <Form.Item name="connection_profile_id" label="Bağlantı" rules={[{ required: true, message: 'Bağlantı seçin.' }]}>
            <Select options={connections.data?.items.map(row => ({ value: String(row.id), label: String(row.label) }))} />
          </Form.Item>
          <Form.Item name="repository_ref" label="Depo (PROJE/depo)" rules={[{ required: true, message: 'Depo yolunu girin.' }]}><Input /></Form.Item>
          <Form.Item name="default_branch" label="Dal (isteğe bağlı)"><Input placeholder="Deponun varsayılan dalı" /></Form.Item>
          <Form.Item name="subpath" label="Depodaki klasör (isteğe bağlı)"><Input placeholder="Tüm depo" /></Form.Item>
        </> : <label className="upload"><Upload size={17} />Kaynak Dosyası
          <input type="file" accept=".zip,.sql,.ddl,.xml,.jrxml,.txt,.md,.json,.py,.docx,.pdf" onChange={event => setFile(event.target.files?.[0])} />
        </label>}
        {edit && kind !== 'git' && !file && <p className="muted">Mevcut dosya {String(edit.source_name)}</p>}
        <Form.Item name="auto_build" valuePropName="checked"><Checkbox>Kaynak değiştiğinde derle</Checkbox></Form.Item>
        <Alert type="info" title="Tarama Cortex ayrıştırıcılarıyla çalışır."
          description="Model kullanımı etkindeyse derleme aşamalarını ve Embedding-IT çağrılarını Derlemeler ekranında izleyebilirsiniz." />
      </>}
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
  return <Modal open title={record ? 'Projeyi Düzenle' : 'Proje Ekle'} onCancel={close} onOk={() => form.submit()}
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

function Screen({ page, project, navigate, component, kind, manageProject }: { page: Page; project: string;
  manageProject: (edit: boolean) => void;
  navigate: (page: Page, component?: string, kind?: string) => void; component: string; kind: string }) {
  const [filter, setFilter] = useState('')
  const [query, setQuery] = useState('')
  const [filtersOpen, setFiltersOpen] = useState(true)
  const [reload, setReload] = useState(0)
  const [selectedJobId, setSelectedJobId] = useState('')
  const [trackedJob, setTrackedJob] = useState<Row>()
  const [previewBusy, setPreviewBusy] = useState(false)
  const [previewError, setPreviewError] = useState('')
  const [dialog, setDialog] = useState(false)
  const [editing, setEditing] = useState<Row>()
  const [publish, setPublish] = useState<Row>()
  const [actionError, setActionError] = useState('')
  const [checkResult, setCheckResult] = useState('')
  const [proofs, setProofs] = useState<Row[]>([])
  const [relations, setRelations] = useState<Row[]>()
  const [relationsPartial, setRelationsPartial] = useState(false)
  const [relationEntity, setRelationEntity] = useState('')
  const [direction, setDirection] = useState('both')
  const [depth, setDepth] = useState('1')
  const [difference, setDifference] = useState<PackageDifference>()
  const [proofController, setProofController] = useState<AbortController | null>(null)
  useEffect(() => () => { proofController?.abort() }, [proofController])
  useEffect(() => {
    if (!relationEntity) return
    const controller = new AbortController()
    setRelations(undefined)
    api<Listing & { partial: boolean }>(queryPath('/catalog/relations', { project_id: project, entity_id: relationEntity, direction, depth }),
      { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) { setRelations(result.items); setRelationsPartial(result.partial) } })
      .catch((reason: Error) => { if (!controller.signal.aborted) setActionError(reason.message) })
    return () => controller.abort()
  }, [project, relationEntity, direction, depth])
  const jobOptions = useList(page === 'usage' ? queryPath('/jobs', { project_id: project, limit: '100' }) : undefined, reload)
  const usageJobs = jobOptions.data?.items.toSorted((a, b) => String(b.created_at).localeCompare(String(a.created_at))) ?? []
  const selectedJob = selectedJobId || String(usageJobs[0]?.id ?? '')
  const usageJob = usageJobs.find(row => row.id === selectedJob) ?? (trackedJob?.id === selectedJob ? trackedJob : undefined)
  const previewSelected = usageJob?.stage === 'embedding'
  const path = page === 'usage' ? (selectedJob ? '/jobs/' + selectedJob + '/model-calls?limit=100' : undefined)
    : page === 'overview' ? undefined : queryPath(endpoints[page], {
      project_id: project, limit: '100', ...(page === 'catalog' ? { query, component, kind } : {}),
    })
  const list = useList(path, reload)
  const buildMetrics = useList(page === 'jobs' ? queryPath('/build-metrics', { project_id: project }) : undefined, reload)
  const profileList = useList(page === 'settings' ? queryPath('/model-profiles', { project_id: project }) : undefined, reload)
  const rows = list.data?.items.filter(row => page === 'catalog' || !query || titles[page].some(
    field => String(row[field] ?? '').toLocaleLowerCase('tr').includes(query.toLocaleLowerCase('tr')),
  )) ?? []
  const reset = useCallback(() => setReload(value => value + 1), [])
  async function startPreview() {
    setPreviewError(''); setPreviewBusy(true)
    try {
      const row = await api<Row>(`/projects/${encodeURIComponent(project)}/embedding-preview`, {
        method: 'POST', headers: { 'Idempotency-Key': crypto.randomUUID() },
      })
      setSelectedJobId(String(row.id))
      setTrackedJob(row)
      reset()
    } catch (reason) { setPreviewError((reason as Error).message) }
    finally { setPreviewBusy(false) }
  }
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
    <Button onClick={() => { setTrackedJob(row); close() }}>Akışı İzle</Button>
    {['QUEUED', 'RUNNING'].includes(String(row.status)) && <Button danger onClick={() => change('/jobs/' + row.id + '/cancel', close, true)}>İptal Et</Button>}
    {['FAILED', 'INTERRUPTED'].includes(String(row.status)) && <Button onClick={() => change('/jobs/' + row.id + '/resume', close, true)}>Devam Et</Button>}
  </>
  function openRecord(row: Row) {
    setActionError('')
    setCheckResult('')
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
        api<Listing>(queryPath('/catalog/evidence', { project_id: project, ids: row.evidence_ids.join(',') }), options)
          .then(result => { if (!controller.signal.aborted) setProofs(result.items) }).catch(report)
    }
  }
  async function sourceAction(row: Row, close?: () => void) {
    setActionError(''); setCheckResult('')
    const route = '/sources/' + encodeURIComponent(String(row.id))
    try {
      if (close) {
        await api(queryPath(route, { project_id: project }), { method: 'DELETE', headers: { 'If-Match': String(row.resource_version) } })
        close(); reset()
      } else {
        const result = await api<{ status: string }>(queryPath(route + '/check', { project_id: project }))
        const messages: Record<string, string> = { UNAVAILABLE: 'Kaynak erişimi doğrulanamadı.',
          NOT_BUILT: 'Kaynağa erişildi. İlk derleme bekleniyor.', UNCHANGED: 'Son kaynak kopyasıyla aynı.',
          CHANGED: 'Kaynak değişti. Yeni derleme gerekli.' }
        setCheckResult(messages[result.status])
      }
    } catch (reason) { setActionError((reason as Error).message) }
  }
  if (page === 'overview') return <>
    <header className="page-title"><div><h1><Semantic field="overview" /></h1><p>{descriptions.overview}</p></div></header>
    <Overview project={project} showSources={() => navigate('sources')} showJobs={() => navigate('jobs')}
      discover={(selected, selectedKind) => navigate('catalog', selected, selectedKind)} />
  </>
  const isBuild = page === 'jobs' || page === 'usage' || page === 'packages'
  const alert = list.error || jobOptions.error || profileList.error
  const usageEmpty = !selectedJob ? 'Bu projede derleme işi bulunamadı.'
    : list.data?.items.length === 0 ? 'Bu işte model çağrısı kaydedilmedi.' : undefined
  const groups = new Map<string, { input: number; output: number }>()
  if (page === 'usage') for (const row of rows) {
    if (row.usage_status !== 'MEASURED' || typeof row.input_tokens !== 'number' || typeof row.output_tokens !== 'number') continue
    const model = String(row.model_alias)
    const totals = groups.get(model) ?? { input: 0, output: 0 }
    groups.set(model, { input: totals.input + row.input_tokens, output: totals.output + row.output_tokens })
  }
  const maxTokens = Math.max(1, ...[...groups.values()].flatMap(group => [group.input, group.output]))
  const activeJob = trackedJob ?? (page === 'jobs' ? list.data?.items.find(row => ['QUEUED', 'RUNNING'].includes(String(row.status))) : undefined)
  return <>
    <header className="page-title">
      <div><h1><Semantic field={isBuild ? 'jobs' : page} /></h1><p>{descriptions[page]}</p></div>
      {['sources', 'jobs', 'settings'].includes(page) && <Button type="primary" onClick={() => setDialog(true)} icon={<Plus size={17} />}>
        {page === 'sources' ? 'Kaynak Ekle' : page === 'jobs' ? 'Derle' : 'Bağlantı Ekle'}
      </Button>}
    </header>
    {isBuild && <Tabs activeKey={page} onChange={key => navigate(key as Page)} items={buildTabs.map(key => ({
      key, label: <Semantic field={key} label={key === 'jobs' ? 'Derleme Geçmişi' : undefined} />,
    }))} />}
    {page === 'catalog' && (component || kind) && <div className="overview-actions">
      <Semantic field="component_id" label={[component, fields[kind]?.label ?? kind].filter(Boolean).join(' / ')} />
      <Button onClick={() => navigate('catalog')}>Filtreyi Kaldır</Button>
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
    {alert && <Alert type="error" title={alert} role="alert" />}
    {page === 'catalog' && list.data?.available === false && <Alert type="warning" title="İncelenebilir bilgi paketi bulunamadı." role="status" />}
    {page === 'catalog' && list.data?.data_status === 'candidate' && <Alert type="info" title="Aday paket inceleniyor." role="status" />}
    {page === 'catalog' && list.data?.sources_changed && <Alert type="warning" title="Kaynak tanımları değişti. Yeni derleme gerekli." role="status" />}
    {page === 'settings' && <section className="job-progress" aria-label="Embedding denemesi başlat">
      <div className="job-progress-heading">
        <p>Üç sentetik ODI mapping ile kurum modelinde vektör üretimini ve aramayı dene. Deneme iki model çağrısı yapar.</p>
        <Button onClick={startPreview} loading={previewBusy}>Embedding’i Dene</Button>
      </div>
      {previewError && <Alert type="error" title={previewError} role="alert" />}
    </section>}
    {activeJob && (page !== 'usage' || activeJob.id === selectedJob) &&
      <JobProgress key={`${activeJob.id}:${activeJob.last_event_id}`} job={activeJob} onSettled={reset} />}
    {page === 'jobs' && buildMetrics.data && <div className="overview-layout">
      <BuildHistoryBars data={buildMetrics.data.items} field="duration_ms" heading="Derleme Süreleri" />
      <BuildHistoryBars data={buildMetrics.data.items} field="cost_nano_usd" heading="Model Maliyeti" />
    </div>}
    {((page === 'usage' && previewSelected) || (page === 'settings' && selectedJob)) &&
      <EmbeddingPreview key={selectedJob} job={selectedJob} revision={reload} />}
    {groups.size > 0 && <section className="overview-panel" aria-labelledby="token-chart">
      <h2 id="token-chart">Model Tokenları</h2>
      <p className="muted">Listelenen denemelerde bildirilen girdi ve çıktı tokenları</p>
      <ul className="coverage-bars model-token-chart">{[...groups].map(([model, tokens]) => <li key={model}>
        <strong>{model}</strong><span>Girdi · {tokens.input.toLocaleString('tr-TR')}</span>
        <progress aria-label={`${model} girdi tokenı`} value={tokens.input} max={maxTokens} />
        <span>Çıktı · {tokens.output.toLocaleString('tr-TR')}</span>
        <progress aria-label={`${model} çıktı tokenı`} value={tokens.output} max={maxTokens} />
      </li>)}</ul>
    </section>}
    <DataGrid key={page} rows={rows} keys={titles[page]} label={page === 'settings' ? 'Bağlantılar' : undefined}
      detailKeys={page === 'sources' || page === 'jobs' || page === 'settings'
        ? [...new Set([...titles[page], ...audit])] : titles[page]}
      loading={list.loading || (page === 'usage' && jobOptions.loading)}
      emptyText={page === 'usage' ? usageEmpty : undefined} onOpen={openRecord}
      onClose={() => { setProofController(null); setProofs([]); setRelations(undefined); setRelationsPartial(false);
        setRelationEntity(''); setDirection('both'); setDepth('1'); setDifference(undefined); setActionError('') }}
      detailContent={row => <>
        {actionError && <Alert title={actionError} type="error" role="alert" />}
        {checkResult && <Alert title={checkResult} type="info" role="status" />}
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
          {relations === undefined ? <Spin /> : relations.length ? <ul className="overview-links">{relations.map(row => <li key={String(row.id)}>
            <span>{String(row.origin)}</span><ArrowRight size={16} aria-label="hedefine" /><span>{String(row.target)}</span>
            <span>{relationLabel(String(row.kind))}</span><Semantic field={String(row.verification_status)} status />
          </li>)}</ul> : <p className="muted">Bu seçimde görünür ilişki yok.</p>}
          {relationsPartial && <p className="muted">İlk 25 bağlantı gösteriliyor.</p>}
        </section>}
        {proofs.map(row => <div className="proof" key={String(row.evidence_id)}>
          <Semantic field="evidence" /><p>{String(row.relative_path)}{typeof row.pdf_page === 'number' ? ` · Sayfa ${row.pdf_page}` : ''}</p>
          <code>{String(row.excerpt)}</code>
        </div>)}
      </>}
      actions={(row, close) => page === 'jobs' ? jobActions(row, close) :
        page === 'sources' ? <Space wrap>
          <Button onClick={() => { close(); setEditing(row); setDialog(true) }}>Düzenle</Button>
          <Button onClick={() => sourceAction(row)}>Değişikliği Kontrol Et</Button>
          <Popconfirm title="Kaynak yeni derlemelerden kaldırılsın mı?" okText="Kaldır" cancelText="Vazgeç"
            onConfirm={() => sourceAction(row, close)}><Button danger>Kaldır</Button></Popconfirm>
        </Space> :
        page === 'packages' && row.status === 'VALIDATED' ? <Button onClick={() => change('/packages/' + row.package_id + '/approve', close)}>Onayla</Button> :
        page === 'packages' && row.status === 'APPROVED' ? <Button type="primary" onClick={() => { close(); setPublish(row) }}>Etkinleştir</Button> :
        page === 'settings' ? <Button onClick={() => change('/connections/' + row.id + '/test', close)}>Bağlantıyı Kontrol Et</Button> : undefined}
    />
    {list.data?.next_cursor && <Button onClick={list.more} loading={list.loading}>Daha Fazla Yükle</Button>}
    {page === 'settings' && <section className="model-settings"><h2>Model Profilleri</h2>
      <DataGrid rows={profileList.data?.items ?? []} keys={profiles} label="Model Profilleri" loading={profileList.loading} /></section>}
    {page === 'settings' && <section className="overview-panel" aria-labelledby="projects-settings">
      <h2 id="projects-settings">Proje</h2><Space wrap><Button onClick={() => manageProject(false)}>Proje Ekle</Button>
        <Button onClick={() => manageProject(true)}>Projeyi Düzenle</Button></Space>
    </section>}
    {dialog && <ActionDialog project={project} page={page} edit={editing} onJobStarted={setTrackedJob}
      onClose={() => { setDialog(false); setEditing(undefined) }} refresh={reset} />}
    {publish && <ActivationDialog record={publish} project={project} onClose={() => setPublish(undefined)}
      onDone={() => { setPublish(undefined); reset() }} />}
  </>
}

function readLocation() {
  const [fragment, search] = window.location.hash.slice(1).split('?', 2)
  const next = fragment === 'jobs/usage' ? 'usage' : fragment === 'jobs/packages' ? 'packages' : fragment
  const page = pages.find(value => value === next) ?? 'overview'
  const filters = new URLSearchParams(search)
  return { page, component: filters.get('component') ?? '', kind: filters.get('kind') ?? '' }
}

function Cortex() {
  const [{ page, component, kind }, setLocation] = useState(readLocation)
  const [dark, setDark] = useState(false)
  const [project, setProject] = useState('')
  const [projectVersion, setProjectVersion] = useState(0)
  const [projectDialog, setProjectDialog] = useState<'add' | 'edit'>()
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
  const navigate = (next: Page, selectedComponent = '', selectedKind = '') => {
    const params = new URLSearchParams()
    if (selectedComponent) params.set('component', selectedComponent)
    if (selectedKind) params.set('kind', selectedKind)
    const fragment = next === 'usage' || next === 'packages' ? 'jobs/' + next : next
    setLocation({ page: next, component: selectedComponent, kind: selectedKind })
    window.location.hash = fragment + (params.size ? '?' + params.toString() : '')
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
            <Select aria-label="Proje Seç" virtual={false} value={availableProject ? String(availableProject) : undefined}
              onChange={value => { if (component || kind) navigate(page); setProject(value) }}
              placeholder="Proje Seç" disabled={!projects.data?.items.length}
              options={projects.data?.items.map(row => ({ label: String(row.display_name), value: String(row.id) }))} />
            <Button icon={dark ? <Sun size={18}/> : <Moon size={18}/>}
              aria-label={dark ? 'Açık Temaya Geç' : 'Koyu Temaya Geç'} onClick={() => setDark(!dark)} />
            <Button icon={<Settings2 size={18} />} aria-label="Ayarlar" aria-pressed={page === 'settings'}
              onClick={() => navigate(page === 'settings' ? 'overview' : 'settings')} />
          </div>
        </div>
        <nav className="rail" aria-label="Yönetim Menüleri">{menu.map(item => <a key={item} href={'#' + item}
          onClick={event => { event.preventDefault(); navigate(item) }}
          aria-current={page === item || (item === 'jobs' && (page === 'usage' || page === 'packages')) ? 'page' : undefined}>
          <Semantic field={item} /></a>)}</nav>
        <main id="main" ref={main} tabIndex={-1}>
          {projects.error ? <Alert type="error" title={projects.error} role="alert" /> : projects.loading ? <Spin /> :
            availableProject ? <Screen key={JSON.stringify([availableProject, page, component, kind])} page={page}
              project={String(availableProject)} navigate={navigate} component={component} kind={kind}
              manageProject={edit => setProjectDialog(edit ? 'edit' : 'add')} /> :
              <Alert type="info" title="Hesabınızla erişebileceğiniz bir proje bulunamadı."
                action={page === 'settings' ? <Button onClick={() => setProjectDialog('add')}>Proje Ekle</Button> : undefined} />}
          {projectDialog && <ProjectDialog record={projectDialog === 'edit' ? projectRecord : undefined}
            close={() => setProjectDialog(undefined)} saved={row => {
              setProjectDialog(undefined); setProject(String(row.id)); setProjectVersion(value => value + 1)
            }} />}
        </main>
      </div>
    </AntApp>
  </ConfigProvider>
}

const root = document.getElementById('root')
if (root) createRoot(root).render(<Cortex />)
