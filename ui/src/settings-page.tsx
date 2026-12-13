import { Alert, App, Button, Form, Input, Modal, Select, Spin, Tabs } from 'antd'
import { FlaskConical, RefreshCw, Save } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
import { formatDateTime, DataGrid } from './grid'
import { Semantic } from './semantic'
import './settings-page.css'

type Check = {
  status: string
  checked_at?: string
  listing_status?: string
  checks?: { completion: string; embedding: string }
}
type Connection = Check & {
  base_url?: string | null
  credential_configured: boolean
  override_fields?: string[]
}
type Auth = 'user_token' | 'user_password' | 'project_token' | 'repository_token'
type Bitbucket = Connection & {
  username?: string | null
  authentication?: Auth | null
  credential_override_methods?: Auth[]
}
const roles = [
  { name: 'discovery', label: 'Keşif' }, { name: 'specialist', label: 'Uzman Analizi' },
  { name: 'synthesis', label: 'Sentez' }, { name: 'verification', label: 'Bağımsız Doğrulama' },
  { name: 'embedding', label: 'Embedding' },
] as const
type Role = typeof roles[number]['name']
type LiteForm = { base_url?: string; secret?: string }
type LiteLLM = Connection & { credential_override?: boolean }
type Assignment = { alias: string; effort: string | null }
type Model = { alias: string; operation: 'completion' | 'embedding' | null; status: string;
  input_limit: number | null; output_limit: number | null; dimensions: number | null;
  prices: [number | null, number | null, number | null]; efforts: string[]; revision: string | null }
type ModelSettings = { models: Model[]; checked_at: string | null; metadata_status: string | null;
  roles: Record<Role, Assignment> }
type BitbucketForm = { base_url?: string; username?: string; authentication?: Auth; secret?: string }
type Settings = { local_write_available: boolean; litellm: LiteLLM; bitbucket: Bitbucket }

const authenticationOptions = [
  { value: 'user_token', label: 'Kişisel Erişim Tokenı' }, { value: 'user_password', label: 'Kullanıcı Adı ve Parola' },
  { value: 'project_token', label: 'Proje Tokenı' }, { value: 'repository_token', label: 'Depo Tokenı' },
]
const messages: Record<string, string> = {
  NOT_RUN: 'Kaydedilen bağlantıyı sınayın.',
  MISSING_ADDRESS: 'Bağlantı için sunucu adresini girin.',
  MISSING_CREDENTIAL: 'Bağlantı için kimlik bilgisi tanımlayın.',
  MISSING_USERNAME: 'Parola ile bağlanmak için kullanıcı adını girin.',
  ORIGIN_REQUIRED: 'Kurulum yöneticisi sunucuyu güvenilir adres listesine eklemeli.',
  ORIGIN_REJECTED: 'HTTPS adresinin kurulumda onaylanan sunucuyla eşleştiğini doğrulayın.',
  AUTH_REJECTED: 'Kimlik bilgisini ve sunucudaki erişim yetkisini kontrol edin.',
  AUTH_METHOD_INVALID: 'Kimlik doğrulama yöntemini seçin.',
  TLS_FAILED: 'Kurulumdaki CA zincirini ve sunucu sertifikasını kontrol edin.',
  NETWORK_FAILED: 'Kurum ağına erişiminizi ve sunucu adresini kontrol edin.',
  NOT_FOUND: 'Sunucu adresini ve API yolunu kontrol edin.',
  NO_PROJECT_ACCESS: 'Bu kimlikle listelenebilen proje bulunamadı. Depo ile sınırlı tokenı Kaynaklar ekranından seçili depoda sınayın.',
  LOCAL_SETTINGS_UNAVAILABLE: 'Kurulumun kullanıcıya özel ayar dosyasını ve erişim izinlerini kontrol edin.',
  PROCESS_OVERRIDE: 'Bu alanı yönetim ve derleme çalışanının süreç ortamında değiştirin.',
  INPUT_INVALID: 'Girdi biçimini ve boş alanları kontrol edin.',
  RESPONSE_REJECTED: 'Sunucunun beklenen API yanıtını verdiğini kontrol edin.',
  MODEL_UNAVAILABLE: 'Atanan modelin adresini ve Management API Key erişimini kontrol edin.',
  RATE_LIMIT: 'Geçidin istek sınırını kontrol edip daha sonra tekrar deneyin.',
  SERVICE_UNAVAILABLE: 'Hizmetin durumunu kontrol edip daha sonra tekrar deneyin.',
}

const dateTime = new Intl.DateTimeFormat('tr-TR', {
  day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit',
})

function ConnectionStatus({ result, label }: { result: Check; label: string }) {
  return <div className="cortex-connection-status" role="status" aria-label={label}>
    <span><Semantic field={result.status} status />{result.checked_at &&
      <time dateTime={result.checked_at}>{dateTime.format(new Date(result.checked_at)).replace(',', '')}</time>}</span>
    {messages[result.status] && <p>{messages[result.status]}</p>}
    {result.checks && <dl className="cortex-connection-checks">
      <div><dt>Metin Üretimi</dt><dd><Semantic field={result.checks.completion} status /></dd></div>
      <div><dt>Embedding</dt><dd><Semantic field={result.checks.embedding} status /></dd></div>
    </dl>}
  </div>
}

function FormActions({ busy, dirty, writable, onTest }: {
  busy: 'save' | 'test' | undefined; dirty: boolean; writable: boolean; onTest: () => void
}) {
  return <div className="cortex-settings-actions">
    <Button htmlType="submit" type="primary" icon={<Save size={16} />} loading={busy === 'save'}
      disabled={!dirty || busy === 'test' || !writable}>Kaydet</Button>
    <Button htmlType="button" icon={<FlaskConical size={16} />} loading={busy === 'test'}
      disabled={dirty || busy === 'save'} onClick={onTest}>Bağlantıyı Test Et</Button>
    {dirty && <small>Test için değişiklikleri kaydedin.</small>}
  </div>
}

function useConnectionAction(kind: 'litellm' | 'bitbucket', refresh: () => Promise<void>) {
  const { message } = App.useApp()
  const [busy, setBusy] = useState<'save' | 'test'>()
  const [notice, setNotice] = useState<string>()
  const [result, setResult] = useState<Check>()
  async function run(action: 'save' | 'test', body?: Record<string, unknown>) {
    setBusy(action)
    setNotice(undefined)
    try {
      const result = await api<Check>(`/settings/${kind}${action === 'test' ? '/test' : ''}`, {
        method: action === 'test' ? 'POST' : 'PUT', body: body ? JSON.stringify(body) : undefined,
      })
      if (action === 'test') {
        setResult(result)
        await refresh()
        return true
      }
      if (result.status === 'SAVED' || result.status === 'NO_CHANGES') {
        setResult(undefined)
        void message.success(result.status === 'SAVED' ? 'Ayarlar kaydedildi.' : 'Değişiklik yok.', 7)
        await refresh()
        return true
      }
      setNotice(messages[result.status] ?? 'Ayarlar kaydedilemedi.')
    } catch (error) {
      setNotice(error instanceof Error ? error.message : 'İşlem tamamlanamadı.')
    } finally {
      setBusy(undefined)
    }
    return false
  }
  return { run, busy, notice, result }
}

function LiteSettings({ config, writable, refresh, discover, probe, loading, catalog }: {
  config: LiteLLM; writable: boolean; refresh: () => Promise<void>; discover: () => Promise<void>;
  probe: (alias: string, operation: string) => Promise<void>; loading: boolean; catalog?: ModelSettings
}) {
  const [form] = Form.useForm<LiteForm>()
  const [dirty, setDirty] = useState(false)
  const { run, busy, notice, result } = useConnectionAction('litellm', refresh)
  const urlOverride = config.override_fields?.includes('base_url')
  useEffect(() => {
    if (!dirty) form.setFieldsValue({ base_url: config.base_url ?? '' })
  }, [config, form, dirty])

  async function save(values: LiteForm) {
    const payload: Record<string, unknown> = {}
    if (!urlOverride && values.base_url?.trim() !== (config.base_url ?? '')) payload.base_url = values.base_url?.trim()
    if (values.secret) payload.secret = values.secret
    const saved = await run('save', payload)
    form.setFieldValue('secret', undefined)
    if (saved) setDirty(false)
  }

  return <section className="cortex-settings-section" aria-label="LiteLLM">
    <ConnectionStatus result={result ?? config} label="LiteLLM Bağlantı Durumu" />
    <Form<LiteForm> name="litellm" form={form} layout="vertical" initialValues={{ base_url: config.base_url ?? '' }}
      onValuesChange={() => setDirty(true)} onFinish={save}>
      <Form.Item name="base_url" label="Gateway URL" extra={urlOverride ? messages.PROCESS_OVERRIDE : undefined}>
        <Input inputMode="url" autoComplete="off" disabled={!writable || urlOverride} />
      </Form.Item>
      <Form.Item name="secret" label="Management API Key" extra={config.credential_override ? messages.PROCESS_OVERRIDE :
        config.credential_configured ? 'Tanımlı. Değiştirmek için yeni anahtarı girin.' : undefined}>
        <Input.Password autoComplete="new-password" visibilityToggle={false} disabled={!writable || config.credential_override} />
      </Form.Item>
      {notice && <Alert type="error" title={notice} role="alert" />}
      <div className="cortex-settings-actions">
        <Button htmlType="submit" type="primary" icon={<Save size={16} />} loading={busy === 'save'}
          disabled={!dirty || !writable || loading}>Kaydet</Button>
        <Button icon={<RefreshCw size={16} />} loading={loading} disabled={dirty || busy === 'save'}
          onClick={() => void discover()}>{catalog?.checked_at ? 'Modelleri Yenile' : 'Modelleri Getir'}</Button>
        {dirty && <small>Model keşfinden önce bağlantıyı kaydedin.</small>}
      </div>
    </Form>
    {catalog?.checked_at && <p className="muted">Son kontrol · {formatDateTime(catalog.checked_at)}</p>}
    {catalog?.checked_at && catalog.metadata_status !== 'AVAILABLE' && <Alert type="info"
      title={catalog.metadata_status === 'STALE' ? 'Bağlantı değişti. Modelleri yeniden getirin.' :
        'Model üst verileri geçitten alınamadı veya boş döndü.'} />}
    <DataGrid label="LiteLLM Modelleri" keys={['model_alias', 'model_capability', 'status']}
      detailKeys={['model_alias', 'model_capability', 'status', 'declared_input_limit', 'model_output_limit',
        'model_dimensions', 'model_revision', 'model_input_price', 'model_output_price', 'model_efforts']}
      emptyText="Model kataloğu boş." loading={loading}
      actions={row => {
        const model = catalog?.models.find(item => item.alias === row.id)
        if (!model || ['BLOCKED', 'VERIFIED'].includes(model.status)) return undefined
        return <>
          {model.operation !== 'embedding' && <Button loading={loading} onClick={() => void probe(model.alias, 'completion')}>
            Metin Üretimini Sına
          </Button>}
          {model.operation !== 'completion' && <Button loading={loading} onClick={() => void probe(model.alias, 'embedding')}>
            Embedding'i Sına
          </Button>}
        </>
      }}
      rows={(catalog?.models ?? []).map(model => ({
        id: model.alias, model_alias: model.alias, status: model.status,
        model_capability: model.operation === 'completion' ? 'Metin Üretimi' : model.operation === 'embedding' ? 'Embedding' : null,
        declared_input_limit: model.input_limit, model_output_limit: model.output_limit,
        model_dimensions: model.dimensions, model_revision: model.revision,
        model_input_price: model.prices[0] == null ? null : (model.prices[0] / 1000).toLocaleString('tr-TR'),
        model_output_price: model.prices[1] == null ? null : (model.prices[1] / 1000).toLocaleString('tr-TR'),
        model_efforts: model.efforts.join(', ') || null,
      }))} />
  </section>
}

function RoleDialog({ role, catalog, close, saved }: {
  role: Role; catalog: ModelSettings; close: () => void; saved: (catalog: ModelSettings) => void
}) {
  const [form] = Form.useForm<Assignment>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const alias = Form.useWatch('alias', form) ?? catalog.roles[role].alias
  const current = catalog.models.find(model => model.alias === alias)
  const options = catalog.models.filter(model => ['METADATA', 'VERIFIED'].includes(model.status) &&
    (role === 'embedding' ? model.operation === 'embedding' && model.dimensions != null : model.operation === 'completion'))
  async function submit(values: Assignment) {
    setError('')
    setBusy(true)
    try {
      const result = await api<ModelSettings>('/settings/models/roles/' + role, {
        method: 'PUT', body: JSON.stringify({ alias: values.alias, effort: values.effort || null }),
      })
      saved(result)
    } catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }
  return <Modal open title={roles.find(item => item.name === role)?.label} onCancel={close}
    onOk={() => form.submit()} okText="Kaydet" cancelText="Vazgeç" confirmLoading={busy}>
    {error && <Alert type="error" title={error} role="alert" />}
    <Form form={form} layout="vertical" initialValues={catalog.roles[role]} onFinish={submit}>
      <Form.Item label="Model" name="alias" rules={[{ required: true }]}>
        <Select showSearch options={options.map(model => ({ value: model.alias, label: model.alias }))}
          onChange={() => form.setFieldValue('effort', null)} />
      </Form.Item>
      {role !== 'embedding' && Boolean(current?.efforts.length) && <Form.Item label="Efor" name="effort">
        <Select placeholder="Otomatik" allowClear options={current?.efforts.map(value => ({ value, label: effortLabel(value) }))} />
      </Form.Item>}
    </Form>
  </Modal>
}

function effortLabel(effort: string | null) {
  return ({ minimal: 'En Düşük', low: 'Düşük', medium: 'Orta', high: 'Yüksek', xhigh: 'Çok Yüksek' } as Record<string, string>)[effort ?? ''] ?? 'Otomatik'
}

function RoleSettings({ catalog, saved }: { catalog: ModelSettings; saved: (catalog: ModelSettings) => void }) {
  const [selected, setSelected] = useState<Role>()
  return <section className="cortex-settings-section" aria-label="Ajanlar ve Görevler">
    <DataGrid label="Görev Atamaları" keys={['task_role', 'model_alias', 'model_effort', 'status']}
      rows={roles.map(role => {
        const choice = catalog.roles[role.name]
        const model = catalog.models.find(item => item.alias === choice.alias)
        return { id: role.name, task_role: role.label, model_alias: choice.alias,
          model_effort: role.name === 'embedding' ? null : effortLabel(choice.effort), status: model?.status ?? 'MISSING' }
      })}
      rowAction={row => <Button onClick={() => setSelected(row.id as Role)}>Düzenle</Button>} />
    {selected && <RoleDialog role={selected} catalog={catalog} close={() => setSelected(undefined)}
      saved={value => { saved(value); setSelected(undefined) }} />}
  </section>
}

function initialBitbucket(config: Bitbucket): BitbucketForm {
  return { base_url: config.base_url ?? '', username: config.username ?? '', authentication: config.authentication ?? 'user_token' }
}

function BitbucketSettings({ config, writable, refresh }: { config: Bitbucket; writable: boolean; refresh: () => Promise<void> }) {
  const [form] = Form.useForm<BitbucketForm>()
  const [dirty, setDirty] = useState(false)
  const { run, busy, notice, result } = useConnectionAction('bitbucket', refresh)
  const overrides = new Set(config.override_fields)
  const initial = initialBitbucket(config)
  const authentication = Form.useWatch('authentication', form) ?? initial.authentication
  const secretOverride = authentication && config.credential_override_methods?.includes(authentication)
  useEffect(() => {
    if (!dirty) form.setFieldsValue(initialBitbucket(config))
  }, [config, form, dirty])

  async function save(values: BitbucketForm) {
    const payload: Record<string, unknown> = {}
    if (!overrides.has('base_url') && values.base_url?.trim() !== initial.base_url) payload.base_url = values.base_url?.trim()
    if (!overrides.has('username') && values.username?.trim() !== initial.username) payload.username = values.username?.trim()
    if (!overrides.has('authentication') && values.authentication !== initial.authentication) payload.authentication = values.authentication
    if (values.secret) payload.secret = values.secret
    const saved = await run('save', payload)
    form.setFieldValue('secret', undefined)
    if (saved) setDirty(false)
  }

  return <section className="cortex-settings-section" aria-labelledby="settings-bitbucket">
    <header><h2 id="settings-bitbucket"><Semantic field="bitbucket" /></h2></header>
    <ConnectionStatus result={result ?? config} label="Bitbucket Bağlantı Durumu" />
    <Form<BitbucketForm> name="bitbucket" form={form} layout="vertical" initialValues={initial}
      onValuesChange={changed => {
        if ('authentication' in changed) form.setFieldValue('secret', undefined)
        setDirty(true)
      }} onFinish={save}>
      <Form.Item name="base_url" label="Bitbucket Adresi" extra={overrides.has('base_url') ? messages.PROCESS_OVERRIDE : undefined}>
        <Input inputMode="url" autoComplete="off" disabled={!writable || overrides.has('base_url')} />
      </Form.Item>
      <Form.Item name="authentication" label="Kimlik Doğrulama" extra={overrides.has('authentication') ? messages.PROCESS_OVERRIDE : undefined}>
        <Select options={authenticationOptions} disabled={!writable || overrides.has('authentication')} />
      </Form.Item>
      {(authentication === 'user_password' || config.username) && <Form.Item name="username" label="Kullanıcı Adı"
        extra={overrides.has('username') ? messages.PROCESS_OVERRIDE : undefined}>
        <Input autoComplete="off" disabled={!writable || overrides.has('username') || authentication !== 'user_password'} />
      </Form.Item>}
      <Form.Item name="secret" label={authentication === 'user_password' ? 'Parola' : 'Erişim Tokenı'}
        extra={secretOverride ? messages.PROCESS_OVERRIDE : config.credential_configured && authentication === config.authentication
          ? 'Tanımlı. Değiştirmek için yeni kimlik bilgisi girin.' : 'Kimlik bilgisi girin.'}>
        <Input.Password autoComplete="new-password" visibilityToggle={false} disabled={!writable || secretOverride} />
      </Form.Item>
      {notice && <Alert type="error" showIcon message={notice} />}
      <FormActions busy={busy} dirty={dirty} writable={writable} onTest={() => void run('test')} />
    </Form>
  </section>
}

export function BitbucketConnection({ close }: { close: () => void }) {
  const [settings, setSettings] = useState<Settings>()
  const [error, setError] = useState('')
  const load = useCallback(async () => {
    try { setSettings(await api<Settings>('/settings/connections')); setError('') }
    catch (failure) { setError((failure as Error).message) }
  }, [])
  useEffect(() => { void load() }, [load])
  return <Modal open title="Bitbucket Bağlantısı" footer={null} onCancel={close} centered>
    {error ? <Alert type="error" title={error} role="alert" /> : settings
      ? <BitbucketSettings config={settings.bitbucket} writable={settings.local_write_available} refresh={load} />
      : <Spin />}
  </Modal>
}

export function SettingsPage() {
  const [settings, setSettings] = useState<Settings>()
  const [catalog, setCatalog] = useState<ModelSettings>()
  const [error, setError] = useState('')
  const [discoverError, setDiscoverError] = useState('')
  const [discovering, setDiscovering] = useState(false)
  const load = useCallback(async () => {
    try {
      const [connection, models] = await Promise.all([api<Settings>('/settings/connections'),
        api<ModelSettings>('/settings/models')])
      setSettings(connection)
      setCatalog(models)
      setError('')
    } catch (failure) { setError((failure as Error).message) }
  }, [])
  useEffect(() => { void load() }, [load])
  async function discover() {
    setDiscovering(true)
    setDiscoverError('')
    try {
      setCatalog(await api<ModelSettings>('/settings/models/refresh', { method: 'POST' }))
    } catch (failure) { setDiscoverError((failure as Error).message) }
    finally { setDiscovering(false) }
  }

  async function probe(alias: string, operation: string) {
    setDiscovering(true)
    setDiscoverError('')
    try {
      setCatalog(await api<ModelSettings>('/settings/models/probe', { method: 'POST',
        body: JSON.stringify({ alias, operation }) }))
    } catch (failure) { setDiscoverError((failure as Error).message) }
    finally { setDiscovering(false) }
  }

  if (error) return <Alert type="error" title={error} role="alert" />
  if (!settings || !catalog) return <Spin aria-label="Ayarlar yükleniyor" />
  return <>
    {discoverError && <Alert type="error" title={discoverError} role="alert" />}
    <Tabs items={[
      { key: 'litellm', label: <Semantic field="litellm" />, children:
        <LiteSettings config={settings.litellm} writable={settings.local_write_available} refresh={load}
          discover={discover} probe={probe} loading={discovering} catalog={catalog} /> },
      { key: 'agents', label: <Semantic field="agents" />, children: <RoleSettings catalog={catalog} saved={setCatalog} /> },
    ]} />
  </>
}
