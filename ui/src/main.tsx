import { Alert, App as AntApp, Button, ConfigProvider, Form, Input, Modal, Select, Spin, theme } from 'antd'
import trTR from 'antd/locale/tr_TR'
import { ChevronDown, ChevronUp, Moon, Plus, RefreshCw, Sun, Upload } from 'lucide-react'
import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, queryPath, type Listing } from './api'
import { audit, DataGrid, type Row } from './grid'
import { Semantic, fields } from './semantic'
import './styles.css'

const pages = ['overview', 'sources', 'jobs', 'usage', 'packages', 'catalog', 'settings'] as const
type Page = typeof pages[number]
const descriptions: Record<Page, string> = {
  overview: 'Seçili projenin kaynaklarını, işlerini ve yayın durumunu izleyin.',
  sources: 'Kaynak girdilerini ve sabitlenen revizyonları yönetin.',
  jobs: 'Derleme aşamalarını ve kalıcı iş kayıtlarını inceleyin.',
  usage: 'Model denemelerini, token kullanımını ve tutar durumunu inceleyin.',
  packages: 'Aday ve onaylanmış paketlerin doğrulama durumunu inceleyin.',
  catalog: 'Etkin bilgi paketinde nesne ve kaynak kanıtı arayın.',
  settings: 'Bağlantı ve model profillerini inceleyin.',
}
const titles: Record<Page, string[]> = {
  overview: ['id', 'stage', 'status', 'completed_units', ...audit],
  sources: ['source_key', 'component_id', 'kind', 'repository_ref', 'default_branch', 'last_observed_revision', ...audit],
  jobs: ['id', 'stage', 'status', 'completed_units', 'total_units', 'last_event_id', 'error_code', ...audit],
  usage: ['model_alias', 'attempt_no', 'status', 'input_tokens', 'output_tokens', 'cached_input_tokens', 'reasoning_tokens',
    'cost_nano_usd', 'usage_status', 'cost_status', 'duration_ms', 'started_at', 'finished_at'],
  packages: ['package_id', 'status', 'production_status', 'activation_allowed', 'blocking_issues', 'created_at'],
  catalog: ['entity_id', 'display_name', 'qualified_name', 'kind', 'verification_status', 'evidence_ids'],
  settings: ['label', 'server_profile', 'authentication', 'last_test_status', ...audit],
}
const endpoints: Record<Exclude<Page, 'usage'>, string> = {
  overview: '/jobs', sources: '/sources', jobs: '/jobs', packages: '/packages',
  catalog: '/catalog', settings: '/connections',
}
const profiles = ['model_alias', 'operation', 'enabled', 'blocked', 'test_status', 'declared_input_limit', 'verified_input_limit']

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

function ActionDialog({ page, project, onClose, refresh, edit }: {
  page: Page | 'project'; project: string; onClose: () => void; refresh: () => void; edit?: Row
}) {
  const [form] = Form.useForm()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [file, setFile] = useState<File>()
  const sources = useList(page === 'jobs' ? queryPath('/sources', { project_id: project, limit: '100' }) : undefined, 0)
  const connections = useList(page === 'sources' ? queryPath('/connections', { project_id: project, limit: '100' }) : undefined, 0)
  const kind = Form.useWatch('kind', form)
  const caption = page === 'project' ? 'Proje Ekle' :
    page === 'jobs' ? 'Derleme Başlat' : page === 'settings' ? 'Bağlantı Ekle' : edit ? 'Kaynağı Düzenle' : 'Kaynak Ekle'
  const submit = async (values: Record<string, unknown>) => {
    setBusy(true); setError('')
    try {
      if (page === 'project') await api('/projects', { method: 'POST', body: JSON.stringify(values) })
      if (page === 'jobs') await api('/jobs', { method: 'POST', body: JSON.stringify({
        project_id: project, source_ids: values.source_ids, build_mode: values.build_mode,
      }) })
      if (page === 'settings') await api('/connections', { method: 'POST', body: JSON.stringify({
        project_id: project, server_profile: 'kurum-bitbucket', ...values,
      }) })
      if (page === 'sources') {
        let handle = edit?.input_handle ?? null
        if (kind !== 'git' && file) {
          const data = new FormData()
          data.set('file', file); data.set('project_id', project); data.set('kind', String(kind))
          handle = (await api<{ input_handle: string }>('/imports', { method: 'POST', body: data })).input_handle
        }
        if (kind !== 'git' && !handle) throw new Error('Bir kaynak dosyası seçin.')
        const options = { project_id: project, subpath: '.', auto_build: false, required_for_publish: true,
          ...values, input_handle: handle }
        await api(edit ? '/sources/' + edit.id : '/sources', {
          method: edit ? 'PUT' : 'POST', body: JSON.stringify(options),
          headers: edit ? { 'If-Match': String(edit.resource_version) } : undefined,
        })
      }
      refresh(); onClose()
    } catch (reason) { setError((reason as Error).message) } finally { setBusy(false) }
  }
  return <Modal open title={caption} okText="Kaydet" cancelText="Vazgeç" onCancel={onClose}
    onOk={() => form.submit()} confirmLoading={busy} destroyOnHidden>
    {error && <Alert type="error" title={error} role="alert" />}
    <Form form={form} layout="vertical" onFinish={submit}
      initialValues={{ kind: 'ddl_export', authentication: 'user_token', component_id: 'core', build_mode: 'full',
        ...(edit ? { kind: edit.kind, source_key: edit.source_key, component_id: edit.component_id,
          default_branch: edit.default_branch, subpath: edit.subpath, repository_ref: edit.repository_ref,
          connection_profile_id: edit.connection_profile_id } : {}) }}>
      {page === 'project' && <>
        <Form.Item name="code" label="Proje" rules={[{ required: true, message: 'Proje seçin.' }]}>
          <Select options={['gpu', 'sky'].map(value => ({ value, label: value.toUpperCase() }))} />
        </Form.Item>
        <Form.Item name="display_name" label="Proje Adı" rules={[{ required: true, message: 'Proje adı girin.' }]}><Input /></Form.Item>
      </>}
      {page === 'jobs' && <><Form.Item name="source_ids" label="Kaynaklar"
        rules={[{ required: true, message: 'En az bir kaynak seçin.' }]}>
        <Select mode="multiple" options={sources.data?.items.map(row => ({ label: String(row.source_key), value: String(row.id) }))} />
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
        <Form.Item name="source_key" label="Kaynak Anahtarı" rules={[{ required: true, message: 'Kaynak anahtarı girin.' }]}>
          <Input disabled={Boolean(edit)} />
        </Form.Item>
        <Form.Item name="component_id" label="Bileşen" rules={[{ required: true, message: 'Bileşen girin.' }]}><Input /></Form.Item>
        <Form.Item name="kind" label="Kaynak Türü"><Select disabled={Boolean(edit)} options={[
          { value: 'ddl_export', label: 'DDL Export' }, { value: 'odi_export', label: 'ODI Export' },
          { value: 'document', label: 'Belge' }, { value: 'git', label: 'Bitbucket' },
        ]} /></Form.Item>
        {kind === 'git' ? <>
          <Form.Item name="connection_profile_id" label="Bağlantı" rules={[{ required: true, message: 'Bağlantı seçin.' }]}>
            <Select options={connections.data?.items.map(row => ({ value: String(row.id), label: String(row.label) }))} />
          </Form.Item>
          <Form.Item name="repository_ref" label="Depo (PROJE/depo)" rules={[{ required: true, message: 'Depo yolunu girin.' }]}><Input /></Form.Item>
          <Form.Item name="default_branch" label="Varsayılan Dal"><Input /></Form.Item>
          <Form.Item name="subpath" label="Alt Yol"><Input placeholder="." /></Form.Item>
        </> : <label className="upload"><Upload size={17} />Kaynak Dosyası
          <input type="file" accept=".zip,.sql,.ddl,.xml,.txt,.md,.json" onChange={event => setFile(event.target.files?.[0])} />
        </label>}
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
  const [selectedJob, setSelectedJob] = useState('')
  const [dialog, setDialog] = useState(false)
  const [editing, setEditing] = useState<Row>()
  const [publish, setPublish] = useState<Row>()
  const [actionError, setActionError] = useState('')
  const [jobEvent, setJobEvent] = useState('')
  const [eventStream, setEventStream] = useState<EventSource | null>(null)
  const [proofs, setProofs] = useState<Row[]>([])
  const [proofController, setProofController] = useState<AbortController | null>(null)
  useEffect(() => () => { eventStream?.close() }, [eventStream])
  useEffect(() => () => { proofController?.abort() }, [proofController])
  const path = page === 'usage' ? (selectedJob ? '/jobs/' + selectedJob + '/model-calls?limit=100' : undefined)
    : queryPath(endpoints[page], { project_id: project, limit: '100', ...(page === 'catalog' ? { query } : {}) })
  const list = useList(path, reload)
  const jobOptions = useList(page === 'usage' ? queryPath('/jobs', { project_id: project, limit: '100' }) : undefined, reload)
  const sourceTotals = useList(page === 'overview' ? queryPath('/sources', { project_id: project, limit: '100' }) : undefined, reload)
  const activation = useList(page === 'overview' ? queryPath('/activations', { project_id: project }) : undefined, reload)
  const profileList = useList(page === 'settings' ? '/model-profiles' : undefined, reload)
  const rows = list.data?.items.filter(row => page === 'catalog' || !query || titles[page].some(
    field => String(row[field] ?? '').toLocaleLowerCase('tr').includes(query.toLocaleLowerCase('tr')),
  )) ?? []
  const reset = () => setReload(value => value + 1)
  const change = async (route: string, close: () => void) => {
    setActionError('')
    try { await api(route, { method: 'POST' }); close(); reset() }
    catch (reason) { setActionError((reason as Error).message) }
  }
  const jobActions = (row: Row, close: () => void) => <>
    {['QUEUED', 'RUNNING'].includes(String(row.status)) && <Button danger onClick={() => change('/jobs/' + row.id + '/cancel', close)}>İptal Et</Button>}
    {['FAILED', 'INTERRUPTED'].includes(String(row.status)) && <Button onClick={() => change('/jobs/' + row.id + '/resume', close)}>Devam Et</Button>}
  </>
  function openRecord(row: Row) {
    setActionError('')
    if ((page === 'jobs' || page === 'overview') && ['QUEUED', 'RUNNING', 'CANCELLING'].includes(String(row.status))) {
      const stream = new EventSource('/api/v1/jobs/' + row.id + '/events')
      for (const event of ['progress', 'interrupted', 'started', 'completed', 'failed', 'cancelled']) {
        stream.addEventListener(event, value => {
          const data = JSON.parse((value as MessageEvent).data)
          setJobEvent(data.message)
          if (['interrupted', 'completed', 'failed', 'cancelled'].includes(event)) { stream.close(); reset() }
        })
      }
      stream.onerror = () => { setJobEvent('Olay akışı kesildi. Güncel iş kaydını yenileyin.'); stream.close() }
      setEventStream(stream)
    }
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
  return <>
    <header className="page-title">
      <div><h1><Semantic field={page} /></h1><p>{descriptions[page]}</p></div>
      {['sources', 'jobs', 'settings'].includes(page) && <Button type="primary" onClick={() => setDialog(true)} icon={<Plus size={17} />}>
        {page === 'sources' ? 'Kaynak Ekle' : page === 'jobs' ? 'Derleme Başlat' : 'Bağlantı Ekle'}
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
          onChange={setSelectedJob} options={jobOptions.data?.items.map(row => ({ label: String(row.id), value: String(row.id) }))} />}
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
    {page === 'usage' && !selectedJob && <Alert type="info" title="Model denemeleri için bir derleme işi seçin." />}
    <DataGrid key={page} rows={rows} keys={titles[page]} loading={list.loading} onOpen={openRecord}
      onClose={() => { setEventStream(null); setProofController(null); setProofs([]); setJobEvent(''); setActionError('') }}
      detailContent={() => <>
        {actionError && <Alert title={actionError} type="error" role="alert" />}
        {jobEvent && <Alert title={jobEvent} type="info" role="status" />}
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
      <DataGrid rows={profileList.data?.items ?? []} keys={profiles} loading={profileList.loading} /></section>}
    {dialog && <ActionDialog project={project} page={page} edit={editing} onClose={() => { setDialog(false); setEditing(undefined) }} refresh={reset} />}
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
  const [showNew, setShowNew] = useState(false)
  const [refresh, setRefresh] = useState(0)
  const projects = useList('/projects', refresh)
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
        <a className="skip" href="#main">Ana İçeriğe Geç</a>
        <div className="topbar">
          <div className="brand"><img src="/brand/innova-logo.svg" alt="İnnova" /><b>Cortex</b></div>
          <div className="top-tools">
            <Select aria-label="Proje Seç" virtual={false} value={availableProject ? String(availableProject) : undefined} onChange={setProject}
              placeholder="Proje Seç" options={projects.data?.items.map(row => ({ label: String(row.display_name), value: String(row.id) }))} />
            <Button icon={dark ? <Sun size={18}/> : <Moon size={18}/>}
              aria-label={dark ? 'Açık Temaya Geç' : 'Koyu Temaya Geç'} onClick={() => setDark(!dark)} />
          </div>
        </div>
        <nav className="rail" aria-label="Yönetim Menüleri">{pages.map(item => <a key={item} href={'#' + item}
          onClick={() => setPage(item)} aria-current={page === item ? 'page' : undefined}><Semantic field={item} /></a>)}</nav>
        <main id="main">
          {projects.error ? <Alert type="error" title={projects.error} role="alert" /> : projects.loading ? <Spin /> :
            availableProject ? <Screen key={String(availableProject) + page} page={page} project={String(availableProject)} navigate={navigate} /> :
              <><h1>Projeler ve Kaynaklar</h1><Alert type="info" title="Erişilebilir proje kaydı bulunamadı." />
                <Button type="primary" icon={<Plus size={16}/>} onClick={() => setShowNew(true)}>Proje Ekle</Button></>}
          {page === 'sources' && Boolean(availableProject) && <Button onClick={() => setShowNew(true)} icon={<Plus size={16}/>}>Proje Ekle</Button>}
          {showNew && <ActionDialog page="project" project="" refresh={() => setRefresh(value => value + 1)} onClose={() => setShowNew(false)} />}
        </main>
      </div>
    </AntApp>
  </ConfigProvider>
}

const root = document.getElementById('root')
if (root) createRoot(root).render(<Cortex />)
