import { Alert, AutoComplete, Button, Form, Input, Modal, Popconfirm, Radio, Select, Space } from 'antd'
import { ChevronDown, ChevronUp, Plus, RefreshCw, Upload } from 'lucide-react'
import { useEffect, useRef, useState, type Key } from 'react'
import { api, queryPath } from './api'
import { audit, DataGrid, type Row } from './grid'
import { OracleSourceDialog } from './oracle-source'
import { BitbucketConnection } from './bitbucket-profile'
import { Semantic, sourceKinds } from './semantic'
import { useList } from './use-list'

const columns = ['source_name', 'source_category', 'acquisition', 'source_detail', 'freshness_status', 'last_scan_at']
const details = [...columns, 'last_scan_status', 'checked_at', 'next_check_at', ...audit]
const sourceOptions = [
  { value: 'git', label: 'Bitbucket Deposu' }, { value: 'ddl_export', label: 'Veritabanı' },
  { value: 'odi_export', label: 'ODI' }, { value: 'document', label: 'Belge' },
  { value: 'local_folder', label: 'Yerel Klasör' },
]
const sourceCategories = ['application', 'database', 'odi', 'document']
const intervals = [10, 15, 30, 60].map(value => ({ value, label: value + ' Dakika' }))
const checks: Record<string, string> = {
  PASS: 'Kaynağa erişildi.', AVAILABLE: 'Kaynağa erişildi.', VALIDATED: 'Kaynağa erişildi.',
  MISSING_CREDENTIAL: 'Bitbucket kimlik bilgisi eksik. Kaynak bağlantısı tanımlayabilirsiniz.',
  MISSING_CREDENTIALS: 'Bitbucket kimlik bilgisi eksik. Kaynak bağlantısı tanımlayabilirsiniz.',
  NOT_TESTED: 'Bağlantı test edilmedi.',
  AUTH_ERROR: 'Bitbucket kimlik doğrulaması başarısız.', PERMISSION_DENIED: 'Kaynağa erişim reddedildi.',
  AUTH_REJECTED: 'Bitbucket kimlik bilgisi veya depo erişimi reddedildi.',
  ORIGIN_REJECTED: 'Sunucu adresi yönetim allowlist’iyle eşleşmiyor.',
  ORIGIN_REQUIRED: 'Bitbucket için güvenilir sunucu adresi yönetim yapılandırmasında tanımlanmalı.',
  TLS_ERROR: 'Bağlantının TLS sertifikası doğrulanamadı.', NETWORK_ERROR: 'Bitbucket ağına erişilemedi.',
  TLS_FAILED: 'Bağlantının TLS sertifikası doğrulanamadı.', NETWORK_FAILED: 'Bitbucket ağına erişilemedi.',
  NOT_FOUND: 'Depo, dal veya klasör bulunamadı.', ROOTS_REQUIRED: 'Yerel klasör için yönetim sunucusunda izinli çalışma kökü tanımlanmalı.',
  PATH_NOT_FOUND: 'Alt klasör bu dalda bulunamadı.', OUTSIDE_ROOTS: 'Klasör izinli çalışma köklerinin dışında.',
  INVALID_PATH: 'Klasör yolu geçersiz.', INVALID_BRANCH: 'Dal adı geçersiz.',
  INVALID_REPOSITORY: 'Depo adresi geçersiz.', UNREADABLE: 'Klasör okunamadı.',
  ENTRY_REJECTED: 'Klasörde izin verilmeyen dosya veya bağlantı var.', RATE_LIMITED: 'Bitbucket istek sınırına ulaşıldı.',
  NOT_BUILT: 'Kaynak okunabiliyor. İlk tarama bekleniyor.', UNCHANGED: 'Son taramadan bu yana kaynak değişmedi.',
  ORACLE_AUTH_REJECTED: 'Oracle kimlik doğrulamayı reddetti.',
  ORACLE_METADATA_DENIED: 'Oracle metadata okuma yetkisini reddetti.',
  ORACLE_TIMEOUT: 'Oracle metadata kontrolü zaman aşımına uğradı.',
  ORACLE_SCOPE_EMPTY_OR_INACCESSIBLE: 'Seçili Oracle kapsamı boş veya erişilemiyor.',
  ORACLE_CONNECTION_FAILED: 'Onaylı Oracle bağlantısı kurulamadı.',
  ORACLE_NETWORK_ENCRYPTION_REQUIRED: 'Oracle hedefi bu sürücünün desteklemediği yerel ağ şifrelemesi gerektiriyor.',
  UNKNOWN: 'Oracle envanteri doğrulandı. İçeriğin aynı kaldığı kesinleşmedi.',
  POSSIBLY_CHANGED: 'Oracle envanteri değişmiş olabilir. Yapısal tarama başlatabilirsiniz.',
  CHANGED: 'Kaynak değişti. Yeni tarama gerekli.', UNAVAILABLE: 'Kaynağa erişim doğrulanamadı.', CHECKING: 'Kaynak kontrol ediliyor.',
  CHECK_STALE: 'Kaynak kontrol sırasında değişti. Yeniden kontrol edin.',
}
const successful = new Set(['PASS', 'AVAILABLE', 'VALIDATED'])

type SourceValues = {
  kind: string; display_name?: string; folder_path?: string; check_minutes?: number | 'manual'; acquisition?: 'file' | 'git';
  source_category?: 'application' | 'database'; connection_profile_id?: string
  repository_ref?: string; default_branch?: string; directory_mode?: 'whole' | 'subpath'; subpath?: string
}
type Preview = { status: string; default_branch?: string; items?: { name: string }[]; next_cursor?: string | null; file_count?: number }

function sourceLocation(row: Row) {
  if (row.kind === 'local_folder' && typeof row.folder_path === 'string') return row.folder_path.split(/[\\/]/).filter(Boolean).at(-1)
  if (row.kind === 'oracle_metadata') return Array.isArray(row.schemas) ? row.schemas.join(', ') : null
  if (row.kind !== 'git') return null
  return [row.default_branch || 'Deponun varsayılan dalı', row.subpath !== '.' && row.subpath].filter(Boolean).join(' / ')
}

function SourceDialog({ project, edit, close, changed, openOracle }: {
  project: string; edit?: Row; close: () => void; changed: () => void; openOracle: () => void
}) {
  const [form] = Form.useForm<SourceValues>()
  const [connectionOpen, setConnectionOpen] = useState(false)
  const [connectionVersion, setConnectionVersion] = useState(0)
  const [createdProfile, setCreatedProfile] = useState<Row>()
  const [repositories, setRepositories] = useState<{ items: { reference: string }[]; next_cursor?: string }>()
  const [listingRepos, setListingRepos] = useState(false)
  const [files, setFiles] = useState<File[]>([])
  const [busy, setBusy] = useState(false)
  const [checking, setChecking] = useState(false)
  const [preview, setPreview] = useState<Preview>()
  const [error, setError] = useState('')
  const submitLock = useRef(false)
  const previewGeneration = useRef(0)
  const kind = Form.useWatch('kind', form)
  const directory = Form.useWatch('directory_mode', form)
  const acquisition = Form.useWatch('acquisition', form)
  const git = kind === 'git' || kind === 'ddl_export' && acquisition === 'git'
  const folder = kind === 'local_folder'
  const connectionId = Form.useWatch('connection_profile_id', form)
  const connections = useList(git ? queryPath('/connections', { project_id: project, limit: '100' }) : undefined, connectionVersion)
  const profileOptions = [...connections.data?.items ?? []]
  if (createdProfile && !profileOptions.some(row => row.id === createdProfile.id)) profileOptions.push(createdProfile)

  async function listRepos(more = false) {
    if (!connectionId) return
    setListingRepos(true)
    setError('')
    try {
      const response = await api<{ items: { reference: string }[]; next_cursor?: string }>(queryPath(
        '/connections/' + encodeURIComponent(connectionId) + '/repositories',
        { project_id: project, ...(more && repositories?.next_cursor ? { cursor: repositories.next_cursor } : {}) }))
      setRepositories(more ? { ...response, items: [...repositories?.items ?? [], ...response.items] } : response)
    } catch (failure) {
      setError((failure as Error).message)
    } finally { setListingRepos(false) }
  }

  const sourceInput = (values: SourceValues) => {
    const useGit = values.kind === 'git' || values.kind === 'ddl_export' && values.acquisition === 'git'
    return {
    project_id: project, kind: useGit ? 'git' : values.kind,
    ...(useGit ? {
      connection_profile_id: values.connection_profile_id || undefined,
      repository_ref: values.repository_ref?.trim(),
      default_branch: values.default_branch?.trim() || null,
      subpath: values.directory_mode === 'subpath' ? values.subpath?.trim() : '.',
    } : values.kind === 'local_folder' ? { folder_path: values.folder_path?.trim() } : {}),
    }
  }
  const check = async (more = false) => {
    const generation = ++previewGeneration.current
    setError(''); setChecking(true)
    try {
      const values = await form.validateFields(git ? ['repository_ref', 'subpath'] : ['folder_path'])
      const response = await api<Preview>('/sources/preview', { method: 'POST', body: JSON.stringify({
        ...sourceInput({ ...form.getFieldsValue(true), ...values }), ...(more ? { cursor: preview?.next_cursor } : {}),
      }) })
      if (generation !== previewGeneration.current) return
      setPreview(more ? { ...response, items: [...preview?.items ?? [], ...response.items ?? []] } : response)
      if (response.default_branch && !form.getFieldValue('default_branch')) form.setFieldValue('default_branch', response.default_branch)
    } catch (reason) {
      if (reason instanceof Error && generation === previewGeneration.current) setError(reason.message)
    } finally {
      if (generation === previewGeneration.current) setChecking(false)
    }
  }
  const submit = async (values: SourceValues) => {
    if (submitLock.current) return
    submitLock.current = true
    setBusy(true); setError('')
    try {
      const input = sourceInput(values)
      const upload = !['git', 'local_folder'].includes(input.kind)
      if (upload && !files.length && !edit?.input_handle) throw new Error('En az bir kaynak dosyası seçin.')
      const pending = upload && files.length ? [...files] : [undefined]
      const multiple = pending.length > 1
      for (const file of pending) {
        let handle = upload ? edit?.input_handle : undefined
        if (file) {
          const data = new FormData()
          data.set('file', file); data.set('project_id', project); data.set('kind', values.kind)
          handle = (await api<{ input_handle: string }>('/imports', { method: 'POST', body: data })).input_handle
        }
        await api(edit ? '/sources/' + encodeURIComponent(String(edit.id)) : '/sources', {
          method: edit ? 'PUT' : 'POST',
          headers: edit ? { 'If-Match': String(edit.resource_version) } : undefined,
          body: JSON.stringify({
            ...input, display_name: multiple ? undefined : values.display_name?.trim() || undefined,
            auto_build: edit?.auto_build === true,
            check_minutes: typeof values.check_minutes === 'number' ? values.check_minutes : null,
            ...(['git', 'local_folder'].includes(input.kind) && {
              source_category: values.kind === 'ddl_export' ? 'database' : values.source_category,
            }),
            ...(upload ? { input_handle: handle, subpath: '.' } : {}),
          }),
        })
        if (file) setFiles(remaining => remaining.filter(item => item !== file))
        changed()
      }
      close()
    } catch (reason) { setError((reason as Error).message) }
    finally { submitLock.current = false; setBusy(false) }
  }
  const savedSubpath = typeof edit?.subpath === 'string' && edit.subpath !== '.' ? edit.subpath : ''
  return <><Modal open centered styles={{ body: { maxHeight: "calc(100dvh - 180px)", overflowY: "auto" } }}
    title={edit ? 'Kaynağı Düzenle' : 'Kaynak Ekle'} okText="Kaydet" cancelText="Vazgeç"
    onOk={() => form.submit()} onCancel={busy ? undefined : close} confirmLoading={busy} closable={!busy}
    mask={{ closable: false }} destroyOnHidden cancelButtonProps={{ disabled: busy }}>
    {error && <Alert type="error" title={error} role="alert" />}
    <Form form={form} layout="vertical" onFinish={submit} disabled={busy} onValuesChange={fields => {
      previewGeneration.current++; setPreview(undefined); setChecking(false)
      if (Object.hasOwn(fields, 'connection_profile_id')) {
        setRepositories(undefined)
        form.setFieldValue('default_branch', undefined)
      }
    }} initialValues={{
      kind: edit?.kind ?? 'ddl_export', display_name: edit?.display_name,
      default_branch: edit?.default_branch, repository_ref: edit?.repository_ref,
      connection_profile_id: edit?.connection_profile_id, folder_path: edit?.folder_path,
      directory_mode: savedSubpath ? 'subpath' : 'whole', subpath: savedSubpath,
      source_category: edit?.source_category === 'database' ? 'database' : 'application',
      acquisition: 'file', check_minutes: edit?.check_minutes ?? 'manual',
    }}>
      <Form.Item name="kind" label="Kaynak Türü" rules={[{ required: true }]}>
        <Select disabled={Boolean(edit)} options={sourceOptions} virtual={false} />
      </Form.Item>
      <Form.Item name="display_name" label="Kaynak Adı (isteğe bağlı)" rules={[{ max: 128 }]}>
        <Input disabled={files.length > 1} placeholder="Dosya veya depo adı kullanılır" />
      </Form.Item>
      {kind === 'ddl_export' && <>
        <Form.Item label="Veritabanı Motoru"><Input value="Oracle" readOnly /></Form.Item>
        {!edit && <Form.Item name="acquisition" label="DDL Kaynağı">
          <Radio.Group onChange={event => { if (event.target.value === 'oracle') openOracle() }} options={[
            { value: 'file', label: 'Dosya veya arşiv' }, { value: 'git', label: 'Bitbucket deposu' },
            { value: 'oracle', label: 'Canlı Metadata Bağlantısı' },
          ]} />
        </Form.Item>}
      </>}
      {(kind === 'git' || folder) && <Form.Item name="source_category" label="Kaynak İçeriği">
        <Select options={[{ value: 'application', label: 'Uygulama Kodu' }, { value: 'database', label: 'Veritabanı DDL' }]} />
      </Form.Item>}
      {git ? <>
        <Form.Item name="connection_profile_id" label="Bağlantı">
          <Select placeholder="Varsayılan Bitbucket bağlantısı" allowClear disabled={listingRepos}
            options={profileOptions.map(row => ({ value: String(row.id), label: String(row.label) }))} />
        </Form.Item>
        <Space className="source-controls" wrap>
          <Button onClick={() => setConnectionOpen(true)}>Bağlantı Profili Ekle</Button>
          {connectionId && <Button loading={listingRepos} onClick={() => void listRepos()}>Depoları Getir</Button>}
          {repositories?.next_cursor && <Button loading={listingRepos} onClick={() => void listRepos(true)}>Daha Fazla Depo</Button>}
        </Space>
        {connections.error && <Alert type="warning" title={connections.error} />}
        <Form.Item name="repository_ref" label="Depo (PROJE/depo veya HTTPS URL)" rules={[{ required: true, whitespace: true, message: 'Depo adresini girin.' }]}>
          <AutoComplete placeholder="PROJE/depo" options={repositories?.items.map(row => ({ value: row.reference }))}
            filterOption={(input, option) => String(option?.value).toLocaleLowerCase('tr').includes(input.toLocaleLowerCase('tr'))} />
        </Form.Item>
        <Form.Item name="default_branch" label="Dal (isteğe bağlı)">
          <AutoComplete placeholder="Deponun varsayılan dalı" options={preview?.items?.map(row => ({ value: row.name }))} />
        </Form.Item>
        <Form.Item name="directory_mode" label="Tarama Kapsamı">
          <Radio.Group options={[{ value: 'whole', label: 'Tüm depo' }, { value: 'subpath', label: 'Belirli alt klasör' }]} />
        </Form.Item>
        {directory === 'subpath' && <Form.Item name="subpath" label="Depodaki Alt Klasör" rules={[{ required: true, whitespace: true }]}>
          <Input placeholder="src/main" />
        </Form.Item>}
      </> : folder ? <Form.Item name="folder_path" label="Yerel Klasör Yolu" rules={[{ required: true, whitespace: true }]}>
        <Input />
      </Form.Item> : <>
        <label className="upload"><Upload size={17} />Kaynak Dosyası
          <input type="file" multiple={!edit} accept={kind === 'ddl_export' ? '.zip,.sql,.ddl' : kind === 'odi_export' ? '.xml,.zip,.7z' : '.zip,.sql,.xml,.jrxml,.txt,.md,.json,.py,.docx,.pdf'}
            disabled={busy} onChange={event => setFiles(Array.from(event.target.files ?? []))} />
        </label>
        {kind === 'odi_export' && <p className="muted">ODI 11g Smart Export için XML, ZIP veya 7z seçin.</p>}
        {files.length > 0 && <ul className="source-files">{files.map((file, index) => <li key={index}>{file.name}</li>)}</ul>}
        {edit && !files.length && <p className="muted">Mevcut dosya {String(edit.source_name)}</p>}
      </>}
      {(git || folder) && <Space wrap className="source-controls">
        <Button loading={checking} onClick={() => check()}>{git ? 'Depo ve Dalları Kontrol Et' : 'Klasörü Kontrol Et'}</Button>
        {git && preview?.next_cursor && <Button onClick={() => check(true)} loading={checking}>Daha Fazla Dal</Button>}
      </Space>}
      {preview ? <Alert type={successful.has(preview.status) ? 'success' : 'warning'}
        title={checks[preview.status] ?? 'Bağlantı doğrulanamadı.'} role="status"
        description={preview.items?.length ? `${preview.items.length} dal · Varsayılan: ${preview.default_branch ?? 'Bilinmiyor'}` :
          typeof preview.file_count === 'number' ? `${preview.file_count} dosya` : undefined} /> :
        git && <p className="muted">Depo erişimi henüz doğrulanmadı.</p>}
      <Form.Item name="check_minutes" label="Güncelleme Kontrolü">
        <Select options={[{ value: 'manual', label: 'Manuel' }, ...intervals]} />
      </Form.Item>
    </Form>
  </Modal>
  {connectionOpen && <BitbucketConnection project={project} close={() => setConnectionOpen(false)} saved={profile => {
    setCreatedProfile(profile)
    form.setFieldValue('connection_profile_id', String(profile.id))
    setConnectionVersion(value => value + 1)
    setRepositories(undefined)
    setPreview(undefined)
    setConnectionOpen(false)
  }} />}
  </>
}

export function SourcesPage({ project, openJob }: { project: string; openJob: (row: Row) => void }) {
  const [reload, setReload] = useState(0)
  const [selected, setSelected] = useState<Key[]>([])
  const [draft, setDraft] = useState('')
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState(false)
  const [dialog, setDialog] = useState<'add' | 'oracle' | Row>()
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ text: string; error?: boolean }>()
  const pending = useRef<{ fingerprint: string; key: string } | undefined>(undefined)
  const watch = useRef(false)
  const mounted = useRef(true)
  useEffect(() => { mounted.current = true; return () => { mounted.current = false } }, [])
  const list = useList(queryPath('/sources', { project_id: project, limit: '100' }), reload)
  const rows = (list.data?.items ?? []).map(row => ({
    ...row, source_detail: sourceLocation(row),
    acquisition: row.kind === 'oracle_metadata' ? 'oracle_metadata' : row.kind === 'git' ? 'bitbucket' : row.kind === 'local_folder' ? 'local_folder' : 'Dosya veya Arşiv',
    freshness_status: (row.freshness as { status?: string } | null)?.status ?? 'UNKNOWN',
    checked_at: (row.freshness as { checked_at?: string } | null)?.checked_at,
    next_check_at: (row.freshness as { next_check_at?: string } | null)?.next_check_at,
    last_scan_status: !row.last_scan_status || row.last_scan_status === 'IDLE' ? 'NOT_SCANNED' : row.last_scan_status,
  } as Row)).filter(row => !query || [row.source_name, row.source_detail, sourceKinds[String(row.kind)]].some(
    value => String(value ?? '').toLocaleLowerCase('tr').includes(query.toLocaleLowerCase('tr')),
  ))
  const refresh = () => setReload(value => value + 1)
  async function scan(ids?: string[]) {
    if (watch.current || ids?.length === 0) return
    watch.current = true; setBusy(true); setMessage(undefined)
    const scope = ids ? { source_ids: [...ids].sort() } : { selection: 'all' }
    const fingerprint = JSON.stringify(scope)
    if (pending.current?.fingerprint !== fingerprint) pending.current = { fingerprint, key: crypto.randomUUID() }
    try {
      const row = await api<Row>('/jobs', { method: 'POST', headers: { 'Idempotency-Key': pending.current.key },
        body: JSON.stringify({ project_id: project, ...scope }),
      })
      pending.current = undefined
      if (mounted.current && row.project_id === project) openJob(row)
    } catch (error) { setMessage({ text: (error as Error).message, error: true }) }
    finally { watch.current = false; setBusy(false) }
  }
  async function sourceAction(row: Row, close?: () => void) {
    setMessage(undefined)
    const route = '/sources/' + encodeURIComponent(String(row.id))
    try {
      if (close) {
        await api(queryPath(route, { project_id: project }), { method: 'DELETE', headers: { 'If-Match': String(row.resource_version) } })
        setSelected(keys => keys.filter(key => String(key) !== String(row.id)))
        close(); refresh()
      } else {
        const result = await api<{ status: string }>(queryPath(route + '/check', { project_id: project }), { method: 'POST' })
        setMessage({ text: checks[result.status] ?? 'Kaynak durumu doğrulanamadı.' })
        refresh()
      }
    } catch (error) { setMessage({ text: (error as Error).message, error: true }) }
  }
  return <>
    <header className="page-title">
      <h1><Semantic field="sources" /></h1>
      <Space wrap>
        <Button disabled={!list.data?.items.length || busy} onClick={() => scan()}><Semantic field="scan" label="Taramayı Başlat" /></Button>
        <Button type="primary" icon={<Plus size={17} />} onClick={() => setDialog('add')}>Kaynak Ekle</Button>
      </Space>
    </header>
    <section className="filters" aria-label="Filtreler">
      <div className="filter-heading">
        <button type="button" className="plain" aria-expanded={filter} aria-controls="source-filters" onClick={() => setFilter(!filter)}>
          {filter ? <ChevronUp size={17} /> : <ChevronDown size={17} />} Filtreler
        </button>
        <Space wrap>
          {selected.length > 0 && <Button disabled={busy} onClick={() => scan(selected.map(String))}>
            <Semantic field="scan" label={`Seçilenleri Tara (${selected.length})`} />
          </Button>}
          <Button type="text" onClick={refresh} icon={<RefreshCw size={16} />}>Yenile</Button>
        </Space>
      </div>
      {filter && <form id="source-filters" onSubmit={event => { event.preventDefault(); setQuery(draft.trim()) }}>
        <Input aria-label="Arama Metni" value={draft} allowClear onChange={event => setDraft(event.target.value)} />
        <Button htmlType="submit">Sorgula</Button>
      </form>}
    </section>
    {(list.error || message) && <Alert type={list.error || message?.error ? 'error' : 'info'}
      title={list.error || message?.text} role={list.error || message?.error ? 'alert' : 'status'} />}
    {list.data?.source_counts && <section className="overview-totals" aria-label="Kaynak dağılımı">
      <div><Semantic field="sources" label="Toplam Kaynak" /><strong>{Object.values(list.data.source_counts).reduce((sum, n) => sum + n, 0)}</strong></div>
      {sourceCategories.filter(key => key !== 'document' || list.data?.source_counts?.[key]).map(key =>
        <div key={key}><Semantic field={key} /><strong>{list.data?.source_counts?.[key] ?? 0}</strong></div>)}
    </section>}
    <DataGrid rows={rows} keys={columns} detailKeys={details} loading={list.loading}
      selectedKeys={selected} onSelectionChange={setSelected} label="Proje Kaynakları"
      rowAction={row => <Button type="text" disabled={busy} onClick={() => scan([String(row.id)])}>
        <Semantic field="scan" />
      </Button>}
      onOpen={() => setMessage(undefined)}
      detailContent={() => message && <Alert type={message.error ? 'error' : 'info'} title={message.text} />}
      actions={(row, close) => <Space wrap>
        <Button onClick={() => { close(); setDialog(row) }}>Düzenle</Button>
        <Button onClick={() => sourceAction(row)}>Değişikliği Kontrol Et</Button>
        <Popconfirm title="Kaynak yeni taramalardan kaldırılsın mı?" okText="Kaldır" cancelText="Vazgeç"
          onConfirm={() => sourceAction(row, close)}><Button danger>Kaldır</Button></Popconfirm>
      </Space>} />
    {list.data?.next_cursor && <Button onClick={list.more} loading={list.loading}>Daha Fazla Yükle</Button>}
    {dialog === 'oracle' || typeof dialog === 'object' && dialog.kind === 'oracle_metadata'
      ? <OracleSourceDialog project={project} edit={dialog === 'oracle' ? undefined : dialog} changed={() => { refresh(); setDialog(undefined) }}
        close={() => setDialog(dialog === 'oracle' ? 'add' : undefined)} />
      : dialog && <SourceDialog project={project} edit={dialog === 'add' ? undefined : dialog} changed={refresh}
        openOracle={() => setDialog('oracle')} close={() => setDialog(undefined)} />}
  </>
}
