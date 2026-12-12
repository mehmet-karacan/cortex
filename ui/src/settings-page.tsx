import { Alert, App, Button, Form, Input, InputNumber, Select, Spin } from 'antd'
import { FlaskConical, Pencil, Plus, Save } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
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
  { name: 'discovery', label: 'Keşif' }, { name: 'specialist', label: 'Uzman İncelemesi' },
  { name: 'synthesis', label: 'Sentez' }, { name: 'verification', label: 'Bağımsız Doğrulama' },
] as const
type Role = typeof roles[number]['name']
type LiteForm = Partial<Record<Role, string>> & {
  base_url?: string
  secret?: string
  budget?: number | null
  maximum_requests?: number | null
  analysis_workers?: number | null
  revision?: string
  encoding?: 'float' | 'base64'
}
type Policy = Omit<LiteForm, 'base_url' | 'secret' | 'budget' | 'revision'> & {
  maximum_nano_usd?: number | null
  revision?: string | null
}
type LiteLLM = Connection & {
  credential_override?: boolean
  policy_status?: string
  policy?: Policy
  budget_ceilings?: { maximum_nano_usd: number; maximum_requests: number } | null
  models?: { alias: string; operation: 'completion' | 'embedding'; enabled: boolean; available: boolean | null }[]
}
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
  POLICY_REQUIRED: 'Model destekli derleme için görev atamalarını, bütçeyi, istek sınırını ve sürümü kaydedin.',
  POLICY_INVALID: 'Bütçeyi, istek sınırını ve model sürümünü kontrol edin.',
  BUDGET_CEILINGS_INVALID: 'Yönetim sürecindeki teknik bütçe ve istek sınırlarını kontrol edin.',
  BUDGET_CEILING_EXCEEDED: 'Derleme bütçesi ve istek sayısı gösterilen teknik sınırlar içinde olmalıdır.',
  ROLE_INVALID: 'İzinli modelleri seçin. Sentez ve bağımsız doğrulama farklı modeller kullanır.',
  PROFILE_INVALID: 'Kurulumdaki model profilini ve fiyat ayarlarını kontrol edin.',
  INPUT_INVALID: 'Girdi biçimini ve boş alanları kontrol edin.',
  RESPONSE_REJECTED: 'Sunucunun beklenen API yanıtını verdiğini kontrol edin.',
  MODEL_UNAVAILABLE: 'Atanan modelin adresini ve Management API Key erişimini kontrol edin.',
  BUDGET_EXCEEDED: 'Derleme bütçesini ve bağlantının geçit kotasını kontrol edin.',
  RATE_LIMIT: 'Geçidin istek sınırını kontrol edip daha sonra tekrar deneyin.',
  SERVICE_UNAVAILABLE: 'Hizmetin durumunu kontrol edip daha sonra tekrar deneyin.',
}

const dateTime = new Intl.DateTimeFormat('tr-TR', {
  day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit',
})
const formatCeiling = new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 9 })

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

function initialLite(config: LiteLLM): LiteForm {
  const { maximum_nano_usd, revision, ...policy } = config.policy ?? {}
  return { ...policy, base_url: config.base_url ?? '', budget: maximum_nano_usd ? maximum_nano_usd / 1e9 : null,
    revision: revision ?? '', encoding: policy.encoding ?? 'float' }
}

function LiteSettings({ config, writable, refresh }: { config: LiteLLM; writable: boolean; refresh: () => Promise<void> }) {
  const [form] = Form.useForm<LiteForm>()
  const [dirty, setDirty] = useState(false)
  const { run, busy, notice, result } = useConnectionAction('litellm', refresh)
  const overrides = new Set(config.override_fields)
  const models = config.models ?? []
  const embedding = models.find(model => model.operation === 'embedding')
  const options = models.filter(model => model.enabled && model.operation === 'completion').map(model => ({
    value: model.alias, label: model.alias,
  }))
  const current = result ?? config
  const initial = initialLite(config)
  const maximumBudget = config.budget_ceilings ? config.budget_ceilings.maximum_nano_usd / 1e9 : undefined
  const maximumRequests = config.budget_ceilings?.maximum_requests
  useEffect(() => {
    if (!dirty) form.setFieldsValue(initialLite(config))
  }, [config, form, dirty])

  async function save(values: LiteForm) {
    const payload: Record<string, unknown> = {}
    if (values.base_url?.trim() !== initial.base_url && !overrides.has('base_url')) payload.base_url = values.base_url?.trim()
    if (values.secret) payload.secret = values.secret
    const modelFields = ['budget', 'maximum_requests', 'analysis_workers', 'revision', 'encoding', ...roles.map(role => role.name)] as const
    if (modelFields.some(key => values[key] !== initial[key])) {
      const policy: Record<string, unknown> = {}
      for (const key of modelFields) {
        const serverKey = key === 'budget' ? 'maximum_nano_usd' : key
        if (!overrides.has(serverKey)) policy[serverKey] = key === 'budget' && typeof values.budget === 'number'
          ? Math.round(values.budget * 1e9) : values[key]
      }
      payload.policy = policy
    }
    const saved = await run('save', payload)
    form.setFieldValue('secret', undefined)
    if (saved) setDirty(false)
  }

  return <section className="cortex-settings-section" aria-labelledby="settings-litellm">
    <header><h2 id="settings-litellm"><Semantic field="litellm" /></h2></header>
    <ConnectionStatus result={current} label="LiteLLM Bağlantı Durumu" />
    <Form<LiteForm> name="litellm" form={form} layout="vertical" initialValues={initial}
      onValuesChange={() => setDirty(true)} onFinish={save}>
      <Form.Item name="base_url" label="Gateway URL" extra={overrides.has('base_url') ? messages.PROCESS_OVERRIDE : undefined}>
        <Input inputMode="url" autoComplete="off" disabled={!writable || overrides.has('base_url')} />
      </Form.Item>
      <Form.Item name="secret" label="Management API Key" extra={config.credential_override ? messages.PROCESS_OVERRIDE :
        config.credential_configured ? 'Tanımlı. Değiştirmek için yeni anahtar girin.' : 'Anahtar tanımlı değil.'}>
        <Input.Password autoComplete="new-password" visibilityToggle={false} disabled={!writable || config.credential_override} />
      </Form.Item>
      <div className="cortex-settings-policy">
        <h3>Derleme Modeli Ayarları</h3>
        {config.policy_status && config.policy_status !== 'READY' && <Alert showIcon type="warning"
          message={messages[config.policy_status]} />}
        <div className="cortex-settings-fields">
          {roles.map(({ name, label }) => <Form.Item key={name} name={name} label={label}
            extra={overrides.has(name) ? messages.PROCESS_OVERRIDE : undefined}>
            <Select options={options} disabled={!writable || overrides.has(name)} popupMatchSelectWidth />
          </Form.Item>)}
          <Form.Item label="Embedding Modeli" htmlFor="embedding-model">
            <Input id="embedding-model" readOnly value={embedding?.alias ?? ''} />
          </Form.Item>
          <Form.Item name="encoding" label="Vektör Biçimi" extra={overrides.has('encoding') ? messages.PROCESS_OVERRIDE : undefined}>
            <Select disabled={!writable || overrides.has('encoding')}
              options={[{ value: 'float', label: 'Ondalıklı sayı' }, { value: 'base64', label: 'Base64' }]} />
          </Form.Item>
          <Form.Item name="budget" label="Derleme Bütçesi (USD)"
            extra={overrides.has('maximum_nano_usd') ? messages.PROCESS_OVERRIDE :
              maximumBudget == null ? undefined : `Kurulum sınırı ${formatCeiling.format(maximumBudget)} USD`}>
            <InputNumber min={0.000000001} max={maximumBudget} step={0.01}
              disabled={!writable || maximumBudget == null || overrides.has('maximum_nano_usd')} />
          </Form.Item>
          <Form.Item name="maximum_requests" label="Derleme Başına İstek Sınırı"
            extra={overrides.has('maximum_requests') ? messages.PROCESS_OVERRIDE :
              maximumRequests == null ? undefined : `Kurulum sınırı ${formatCeiling.format(maximumRequests)} istek`}>
            <InputNumber min={5} max={maximumRequests} precision={0}
              disabled={!writable || maximumRequests == null || overrides.has('maximum_requests')} />
          </Form.Item>
          <Form.Item name="analysis_workers" label="Eşzamanlı Uzman Sayısı"
            extra={overrides.has('analysis_workers') ? messages.PROCESS_OVERRIDE : undefined}>
            <InputNumber min={1} max={8} precision={0} disabled={!writable || overrides.has('analysis_workers')} />
          </Form.Item>
          <Form.Item name="revision" label="Model Sürümü" className="cortex-settings-full-field"
            extra={overrides.has('revision') ? messages.PROCESS_OVERRIDE : 'Geçitte kullanılan model dağıtımının sürüm etiketi.'}>
            <Input maxLength={80} disabled={!writable || overrides.has('revision')} />
          </Form.Item>
        </div>
      </div>
      {notice && <Alert type="error" showIcon message={notice} />}
      <FormActions busy={busy} dirty={dirty} writable={writable} onTest={() => void run('test')} />
    </Form>
    {models.length > 0 && <details className="cortex-settings-models" open={config.listing_status === 'PASS' || undefined}>
      <summary>Modeller ve Geçit Erişimi</summary>
      {config.listing_status && config.listing_status !== 'PASS' && <p className="muted">Geçit model listesi alınamadı.</p>}
      <ul>{models.map(model => <li key={model.alias}><span>{model.alias}</span>
        <Semantic field={!model.enabled ? 'MISSING' : model.available === null ? 'NOT_RUN' : model.available ? 'AVAILABLE' : 'LIST_UNAVAILABLE'}
          label={!model.enabled ? 'Profilde Engelli' : undefined} status />
      </li>)}</ul>
    </details>}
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

export function SettingsPage({ onAddProject, onEditProject }: { onAddProject: () => void; onEditProject?: () => void }) {
  const [settings, setSettings] = useState<Settings>()
  const [error, setError] = useState<string>()
  const load = useCallback(async () => {
    setError(undefined)
    try {
      setSettings(await api<Settings>('/settings/connections'))
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : 'Ayarlar yüklenemedi.')
    }
  }, [])
  useEffect(() => { void load() }, [load])

  return <div className="cortex-settings-grid">
    {error && <Alert className="cortex-settings-wide" showIcon type="error" message={error} />}
    {!settings && !error && <div className="cortex-settings-wide" role="status"><Spin /> Ayarlar yükleniyor.</div>}
    {settings && <>
      {!settings.local_write_available && <Alert className="cortex-settings-wide" showIcon type="warning"
        message="Yerel ayar dosyasına güvenli yazma kullanılamıyor. Kurulum yöneticisi ayarları kullanıcıya özel %LOCALAPPDATA%/cortex/.env dosyasından veya süreç ortamından düzenleyebilir." />}
      <LiteSettings config={settings.litellm} writable={settings.local_write_available} refresh={load} />
      <BitbucketSettings config={settings.bitbucket} writable={settings.local_write_available} refresh={load} />
    </>}
    <section className="cortex-settings-section cortex-settings-wide" aria-labelledby="settings-project">
      <header><h2 id="settings-project"><Semantic field="project_settings" /></h2></header>
      <div className="cortex-settings-actions">
        <Button icon={<Plus size={16} />} onClick={onAddProject}>Proje Ekle</Button>
        {onEditProject && <Button icon={<Pencil size={16} />} onClick={onEditProject}>Seçili Projeyi Düzenle</Button>}
      </div>
    </section>
  </div>
}
