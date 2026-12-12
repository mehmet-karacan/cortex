import { Alert, App as AntApp, Button, ConfigProvider, Form, Input, Modal, Select, Spin, theme } from 'antd'
import trTR from 'antd/locale/tr_TR'
import { ChevronDown, ChevronUp, Moon, Plus, RefreshCw, Sun, Upload } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, queryPath, type Listing } from './api'
import { EmbeddingPreview } from './embedding-preview'
import { audit, DataGrid, formatDateTime, type Row } from './grid'
import { JobProgress } from './job-progress'
import { Semantic, fields, jobStages, sourceKinds } from './semantic'
import './styles.css'

const pages = ['overview', 'sources', 'jobs', 'usage', 'packages', 'catalog', 'settings'] as const
type Page = typeof pages[number]
const descriptions: Record<Page, string> = {
  overview: 'Seçili projenin kaynaklarını, işlerini ve yayın durumunu izleyin.',
  sources: 'Seçili projeye dosya yükleyin veya Bitbucket deposu ekleyin.',
  jobs: 'Derleme aşamalarını ve kalıcı iş kayıtlarını inceleyin.',
  usage: 'Model denemelerini, token kullanımını ve tutar durumunu inceleyin.',
  packages: 'Aday ve onaylanmış paketlerin doğrulama durumunu inceleyin.',
  catalog: 'Etkin bilgi paketinde nesne ve kaynak kanıtı arayın.',
  settings: 'Bağlantı ve model profillerini inceleyin.',
}
const titles: Record<Page, string[]> = {
  overview: ['id', 'stage', 'status', 'completed_units', ...audit],
  sources: ['source_name', 'kind', 'subpath', 'default_branch', 'last_observed_revision', ...audit],
  jobs: ['id', 'stage', 'status', 'completed_units', 'total_units', 'last_event_id', 'error_code', ...audit],
  usage: ['model_alias', 'call_profile', 'operation', 'attempt_no', 'status', 'input_tokens', 'output_tokens', 'cached_input_tokens', 'reasoning_tokens',
    'cost_nano_usd', 'usage_status', 'cost_status', 'duration_ms', 'started_at', 'finished_at'],
  packages: ['package_id', 'status', 'production_status', 'activation_allowed', 'blocking_issues', 'created_at'],
  catalog: ['entity_id', 'display_name', 'qualified_name', 'kind', 'verification_status', 'evidence_ids'],
  settings: ['label', 'server_profile', 'authentication', 'last_test_status', ...audit],
}
const endpoints: Record<Exclude<Page, 'usage'>, string> = {
  overview: '/jobs', sources: '/sources', jobs: '/jobs', packages: '/packages',
  catalog: '/catalog', settings: '/connections',
}
const profiles = ['model_alias', 'operation', 'management_configured', 'query_configured', 'enabled', 'blocked',
  'test_status', 'declared_input_limit', 'verified_input_limit']

function useList(route: string | undefined, refresh: number) {
  const [data, setData] = useState<Listing>()
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(Boolean(route))
  useEffect(() => {
    const controller = new AbortController()
    setError('')
    setLoading(Boolean(route))
    setData(undefined)
    if (route) api<Listing>(route, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setData(value) })
      .catch((reason: Error) => { if (!controller.signal.aborted) setError(reason.message) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [route, refresh])
  const more = async () => {
    if (!data?.next_cursor || !route) return
    setLoading(true)
    try {
      const additional = await api<Listing>(route + (route.includes('?') ? '&' : '?') + 'cursor=' + encodeURIComponent(data.next_cursor))
      setData(previous => ({ ...additional, items: [...previous?.items ?? [], ...additional.items] }))
    } catch (reason) { setError((reason as Error).message) } finally { setLoading(false) }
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
        const options = { project_id: project, kind: values.kind, auto_build: edit?.auto_build ?? false,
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
      initialValues={{ kind: 'ddl_export', authentication: 'user_token', build_mode: 'full',
        ...(edit ? { kind: edit.kind,
          default_branch: edit.default_branch, subpath: edit.subpath, repository_ref: edit.repository_ref,
          connection_profile_id: edit.connection_profile_id } : {}) }}>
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
          <input type="file" accept=".zip,.sql,.ddl,.xml,.txt,.md,.json" onChange={event => setFile(event.target.files?.[0])} />
        </label>}
        {edit && kind !== 'git' && !file && <p className="muted">Mevcut dosya {String(edit.source_name)}</p>}
        <Alert type="info" title="Tarama Cortex ayrıştırıcılarıyla çalışır."
          description="Cortex kaynağın yapısını okur ve kanıtları çıkarır. Embedding-IT ise Model Kullanımı ekranındaki ayrı denemede metni arama için vektöre çevirir." />
      </>}
    </Form>
  </Modal>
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

function Screen({ page, project, navigate }: { page: Page; project: string; navigate: (page: Page) => void }) {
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
  const [proofs, setProofs] = useState<Row[]>([])
  const [proofController, setProofController] = useState<AbortController | null>(null)
  useEffect(() => () => { proofController?.abort() }, [proofController])
  const jobOptions = useList(page === 'usage' ? queryPath('/jobs', { project_id: project, limit: '100' }) : undefined, reload)
  const usageJobs = jobOptions.data?.items.toSorted((a, b) => String(b.created_at).localeCompare(String(a.created_at))) ?? []
  const selectedJob = selectedJobId || String(usageJobs[0]?.id ?? '')
  const usageJob = usageJobs.find(row => row.id === selectedJob) ?? (trackedJob?.id === selectedJob ? trackedJob : undefined)
  const previewSelected = usageJob?.stage === 'embedding'
  const path = page === 'usage' ? (selectedJob ? '/jobs/' + selectedJob + '/model-calls?limit=100' : undefined)
    : queryPath(endpoints[page], { project_id: project, limit: '100', ...(page === 'catalog' ? { query } : {}) })
  const list = useList(path, reload)
  const sourceTotals = useList(page === 'overview' ? queryPath('/sources', { project_id: project, limit: '100' }) : undefined, reload)
  const activation = useList(page === 'overview' ? queryPath('/activations', { project_id: project }) : undefined, reload)
  const profileList = useList(page === 'settings' ? '/model-profiles' : undefined, reload)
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
    if (page === 'catalog' && Array.isArray(row.evidence_ids) && row.evidence_ids.length) {
      const controller = new AbortController()
      setProofController(controller)
      api<Listing>(queryPath('/catalog/evidence', { project_id: project, ids: row.evidence_ids.join(',') }),
        { signal: controller.signal })
        .then(result => { if (!controller.signal.aborted) setProofs(result.items) })
        .catch((reason: Error) => { if (!controller.signal.aborted) setActionError(reason.message) })
    }
  }
  const alert = list.error || jobOptions.error || profileList.error
  const usageEmpty = !selectedJob ? 'Bu projede derleme işi bulunamadı.'
    : list.data?.items.length === 0 ? 'Bu işte model çağrısı kaydedilmedi.' : undefined
  return <>
    <header className="page-title">
      <div><h1><Semantic field={page} /></h1><p>{descriptions[page]}</p></div>
      {['sources', 'jobs', 'settings'].includes(page) && <Button type="primary" onClick={() => setDialog(true)} icon={<Plus size={17} />}>
        {page === 'sources' ? 'Kaynak Ekle' : page === 'jobs' ? 'Taramayı Başlat' : 'Bağlantı Ekle'}
      </Button>}
    </header>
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
            label: `${formatDateTime(String(row.created_at))} · ${jobStages[String(row.stage)] ?? row.stage} · ${String(row.id).slice(0, 8)}`,
            value: String(row.id),
          }))} />}
        <Input aria-label="Arama Metni" value={filter} onChange={event => setFilter(event.target.value)}
          allowClear placeholder={page === 'catalog' ? 'Nesne adı veya terim' : 'Kayıtlarda ara'} />
        <Button type="primary" htmlType="submit">Sorgula</Button>
      </form>}
    </section>
    {page === 'overview' && <div className="summary">
      <button onClick={() => navigate('sources')}><Semantic field="sources" />
        <strong>{sourceTotals.data ? sourceTotals.data.items.length + (sourceTotals.data.next_cursor ? '+' : '') : 'Bilinmiyor'}</strong></button>
      <button onClick={() => navigate('jobs')}><Semantic field="jobs" />
        <strong>{list.data ? list.data.items.length + (list.data.next_cursor ? '+' : '') : 'Bilinmiyor'}</strong></button>
      <button onClick={() => navigate('packages')}><Semantic field="packages" label="Etkin Paket" />
        <strong>{activation.data?.items.some(row => row.status === 'ACTIVATED') ? 'Etkin' : activation.data ? 'Kayıt yok' : 'Bilinmiyor'}</strong></button>
    </div>}
    {alert && <Alert type="error" title={alert} role="alert" />}
    {page === 'catalog' && list.data?.available === false && <Alert type="warning" title="Etkin bilgi paketi bulunamadı." role="status" />}
    {page === 'usage' && <section className="job-progress" aria-label="Embedding denemesi başlat">
      <div className="job-progress-heading">
        <p>Üç sentetik ODI mapping ile kurum modelinde vektör üretimini ve aramayı dene. Deneme iki model çağrısı yapar.</p>
        <Button onClick={startPreview} loading={previewBusy}>Embedding’i Dene</Button>
      </div>
      {previewError && <Alert type="error" title={previewError} role="alert" />}
    </section>}
    {trackedJob && (page !== 'usage' || trackedJob.id === selectedJob) &&
      <JobProgress key={`${trackedJob.id}:${trackedJob.last_event_id}`} job={trackedJob} onSettled={reset} />}
    {page === 'usage' && previewSelected && <EmbeddingPreview key={selectedJob} job={selectedJob} revision={reload} />}
    {page === 'usage' && usageJob && !previewSelected && list.data?.items.length === 0 && <Alert type="info"
      title="Standart tarama kaynakları ayrıştırır ve kanıtları çıkarır. Bu akış embedding veya başka bir model çağrısı başlatmaz." />}
    <DataGrid key={page} rows={rows} keys={titles[page]} label={page === 'settings' ? 'Bağlantılar' : undefined}
      loading={list.loading || (page === 'usage' && jobOptions.loading)}
      emptyText={page === 'usage' ? usageEmpty : undefined} onOpen={openRecord}
      onClose={() => { setProofController(null); setProofs([]); setActionError('') }}
      detailContent={() => <>
        {actionError && <Alert title={actionError} type="error" role="alert" />}
        {proofs.map(row => <div className="proof" key={String(row.evidence_id)}>
          <Semantic field="evidence" /><p>{String(row.relative_path)}</p><code>{String(row.excerpt)}</code>
        </div>)}
      </>}
      actions={(row, close) => page === 'jobs' || page === 'overview' ? jobActions(row, close) :
        page === 'sources' ? <Button onClick={() => { close(); setEditing(row); setDialog(true) }}>Düzenle</Button> :
        page === 'packages' && row.status === 'VALIDATED' ? <Button onClick={() => change('/packages/' + row.package_id + '/approve', close)}>Onayla</Button> :
        page === 'packages' && row.status === 'APPROVED' ? <Button type="primary" onClick={() => { close(); setPublish(row) }}>Etkinleştir</Button> :
        page === 'settings' ? <Button onClick={() => change('/connections/' + row.id + '/test', close)}>Bağlantıyı Kontrol Et</Button> : undefined}
    />
    {list.data?.next_cursor && <Button onClick={list.more} loading={list.loading}>Daha Fazla Yükle</Button>}
    {page === 'settings' && <section className="model-settings"><h2>Model Profilleri</h2>
      <DataGrid rows={profileList.data?.items ?? []} keys={profiles} label="Model Profilleri" loading={profileList.loading} /></section>}
    {dialog && <ActionDialog project={project} page={page} edit={editing} onJobStarted={setTrackedJob}
      onClose={() => { setDialog(false); setEditing(undefined) }} refresh={reset} />}
    {publish && <ActivationDialog record={publish} project={project} onClose={() => setPublish(undefined)}
      onDone={() => { setPublish(undefined); reset() }} />}
  </>
}

function locationPage(): Page {
  const fragment = window.location.hash.slice(1)
  return pages.find(page => page === fragment) ?? 'overview'
}

function Cortex() {
  const [page, setPage] = useState<Page>(locationPage)
  const [dark, setDark] = useState(false)
  const [project, setProject] = useState('')
  const main = useRef<HTMLElement>(null)
  const projects = useList('/projects', 0)
  const availableProject = projects.data?.items.find(row => row.id === project)?.id ?? projects.data?.items[0]?.id
  useEffect(() => { document.documentElement.dataset.theme = dark ? 'dark' : 'light' }, [dark])
  useEffect(() => {
    const sync = () => setPage(locationPage())
    window.addEventListener('hashchange', sync)
    return () => window.removeEventListener('hashchange', sync)
  }, [])
  const navigate = (next: Page) => { setPage(next); window.location.hash = next }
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
            <Select aria-label="Proje Seç" virtual={false} value={availableProject ? String(availableProject) : undefined} onChange={setProject}
              placeholder="Proje Seç" disabled={!projects.data?.items.length}
              options={projects.data?.items.map(row => ({ label: String(row.display_name), value: String(row.id) }))} />
            <Button icon={dark ? <Sun size={18}/> : <Moon size={18}/>}
              aria-label={dark ? 'Açık Temaya Geç' : 'Koyu Temaya Geç'} onClick={() => setDark(!dark)} />
          </div>
        </div>
        <nav className="rail" aria-label="Yönetim Menüleri">{pages.map(item => <a key={item} href={'#' + item}
          onClick={() => setPage(item)} aria-current={page === item ? 'page' : undefined}><Semantic field={item} /></a>)}</nav>
        <main id="main" ref={main} tabIndex={-1}>
          {projects.error ? <Alert type="error" title={projects.error} role="alert" /> : projects.loading ? <Spin /> :
            availableProject ? <Screen key={String(availableProject) + page} page={page} project={String(availableProject)} navigate={navigate} /> :
              <Alert type="info" title="Hesabınızla erişebileceğiniz bir proje bulunamadı." />}
        </main>
      </div>
    </AntApp>
  </ConfigProvider>
}

const root = document.getElementById('root')
if (root) createRoot(root).render(<Cortex />)
