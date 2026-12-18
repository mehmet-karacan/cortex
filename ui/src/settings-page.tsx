import { text, dateFormatter, locale, displayMessage } from './i18n'
import { Surface } from '@cortex/ui'
import { Alert, App, Button, Form, Input, Modal, Select, Switch, Spin, Tabs } from 'antd'
import { RefreshCw, Save } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
import { objectLabel } from './graph'
import { formatDateTime, DataGrid } from './grid'
import { InstructionsSettings, instructionRoles } from './instructions-settings'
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
const roles = [
  { name: 'discovery', get label() { return text("cortex.fields.discovery") } }, { name: 'specialist', get label() { return text("cortex.fields.analysis") } },
  { name: 'synthesis', get label() { return text("cortex.fields.synthesis") } }, { name: 'verification', get label() { return text("cortex.instructionssettings.independentVerification") } },
  { name: 'embedding', get label() { return text("cortex.jobprogress.embedding") } },
] as const
type Role = typeof roles[number]['name']
type LiteForm = { base_url?: string; secret?: string }
type LiteLLM = Connection & { credential_override?: boolean }
type Assignment = { alias: string; effort: string | null }
type Model = { alias: string; operation: 'completion' | 'embedding' | null; status: string;
  input_limit: number | null; output_limit: number | null; dimensions: number | null;
  prices: [number | null, number | null, number | null]; efforts: string[]; revision: string | null }
type ModelSettings = { models: Model[]; checked_at: string | null; metadata_status: string | null;
  roles: Record<string, Assignment>;
  specialist_profiles: Specialist[];
  specialist_selectors: { technologies: Record<string, string>; source_kinds: Record<string, string>;
    object_kinds: Record<string, string[]> } }
type Specialist = { key: string; revision: number; name: string; description: string; technology: string;
  source_kind: string | null; object_kind: string | null; enabled: boolean; alias: string | null;
  effort: string | null; instruction_role: string }
type Settings = { local_write_available: boolean; litellm: LiteLLM }

const messages: Record<string, string> = {
  get NOT_RUN() { return text("cortex.settingspage.testTheSavedConnection") },
  get MISSING_ADDRESS() { return text("cortex.settingspage.enterTheServerAddressForTheConnection") },
  get MISSING_CREDENTIAL() { return text("cortex.settingspage.configureCredentialsForTheConnection") },
  get MISSING_USERNAME() { return text("cortex.settingspage.enterTheUsernameForPasswordAuthentication") },
  get ORIGIN_REQUIRED() { return text("cortex.settingspage.theInstallationAdministratorMustAddTheServerToThe") },
  get ORIGIN_REJECTED() { return text("cortex.settingspage.verifyThatTheHttpsAddressMatchesTheServerApproved") },
  get AUTH_REJECTED() { return text("cortex.settingspage.checkTheCredentialsAndServerPermissions") },
  get AUTH_METHOD_INVALID() { return text("cortex.settingspage.selectAnAuthenticationMethod") },
  get TLS_FAILED() { return text("cortex.settingspage.checkTheInstalledCaChainAndServerCertificate") },
  get NETWORK_FAILED() { return text("cortex.settingspage.checkAccessToTheCorporateNetworkAndTheServer") },
  get NOT_FOUND() { return text("cortex.settingspage.checkTheServerAddressAndApiPath") },
  get NO_PROJECT_ACCESS() { return text("cortex.settingspage.noProjectsCouldBeListedWithTheseCredentialsTest") },
  get LOCAL_SETTINGS_UNAVAILABLE() { return text("cortex.settingspage.checkTheUserSpecificConfigurationFileAndAccessPermissions") },
  get PROCESS_OVERRIDE() { return text("cortex.settingspage.changeThisFieldInTheManagementAndBuildWorker") },
  get INPUT_INVALID() { return text("cortex.settingspage.checkInputFormatAndEmptyFields") },
  get RESPONSE_REJECTED() { return text("cortex.settingspage.checkThatTheServerReturnsTheExpectedApiResponse") },
  get MODEL_UNAVAILABLE() { return text("cortex.settingspage.checkTheAssignedModelAddressAndManagementApiKey") },
  get RATE_LIMIT() { return text("cortex.settingspage.checkTheGatewayRateLimitAndTryAgainLater") },
  get SERVICE_UNAVAILABLE() { return text("cortex.settingspage.checkTheServiceStatusAndTryAgainLater") },
}

const dateTime = dateFormatter({
  day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit',
})

function ConnectionStatus({ result, label }: { result: Check; label: string }) {
  return <div className="cortex-connection-status" role="status" aria-label={label}>
    <span><Semantic field={result.status} status />{result.checked_at &&
      <time dateTime={result.checked_at}>{dateTime.format(new Date(result.checked_at)).replace(',', '')}</time>}</span>
    {messages[result.status] && <p>{messages[result.status]}</p>}
    {result.checks && <dl className="cortex-connection-checks">
      <div><dt>{text("cortex.settingspage.textGeneration")}</dt><dd><Semantic field={result.checks.completion} status /></dd></div>
      <div><dt>{text("cortex.jobprogress.embedding")}</dt><dd><Semantic field={result.checks.embedding} status /></dd></div>
    </dl>}
  </div>
}

function useConnectionAction(refresh: () => Promise<void>) {
  const { message } = App.useApp()
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState<string>()
  async function run(body: Record<string, unknown>) {
    setBusy(true)
    setNotice(undefined)
    try {
      const result = await api<Check>('/settings/litellm', { method: 'PUT', body: JSON.stringify(body) })
      if (result.status === 'SAVED' || result.status === 'NO_CHANGES') {
        void message.success(result.status === 'SAVED' ? text("cortex.settingspage.settingsSaved") : text("cortex.settingspage.noChanges"), 7)
        await refresh()
        return true
      }
      setNotice(messages[result.status] ?? text("cortex.settingspage.settingsCouldNotBeSaved"))
    } catch (error) {
      setNotice(error instanceof Error ? error.message : text("cortex.api.theOperationCouldNotBeCompleted"))
    } finally {
      setBusy(false)
    }
    return false
  }
  return { run, busy, notice }
}

function LiteSettings({ config, writable, refresh, discover, probe, loading, catalog }: {
  config: LiteLLM; writable: boolean; refresh: () => Promise<void>; discover: () => Promise<void>;
  probe: (alias: string, operation: string) => Promise<void>; loading: boolean; catalog?: ModelSettings
}) {
  const [form] = Form.useForm<LiteForm>()
  const [dirty, setDirty] = useState(false)
  const { run, busy, notice } = useConnectionAction(refresh)
  const urlOverride = config.override_fields?.includes('base_url')
  useEffect(() => {
    if (!dirty) form.setFieldsValue({ base_url: config.base_url ?? '' })
  }, [config, form, dirty])

  async function save(values: LiteForm) {
    const payload: Record<string, unknown> = {}
    if (!urlOverride && values.base_url?.trim() !== (config.base_url ?? '')) payload.base_url = values.base_url?.trim()
    if (values.secret) payload.secret = values.secret
    const saved = await run(payload)
    form.setFieldValue('secret', undefined)
    if (saved) setDirty(false)
  }

  return <Surface className="cortex-settings-section" label={text("cortex.fields.litellm")}>
    <ConnectionStatus result={config} label={text("cortex.settingspage.litellmConnectionStatus")} />
    <Form<LiteForm> name="litellm" form={form} layout="vertical" initialValues={{ base_url: config.base_url ?? '' }}
      onValuesChange={() => setDirty(true)} onFinish={save}>
      <Form.Item name="base_url" label={text("cortex.settingspage.gatewayUrl")} extra={urlOverride ? messages.PROCESS_OVERRIDE : undefined}>
        <Input inputMode="url" autoComplete="off" disabled={!writable || urlOverride} />
      </Form.Item>
      <Form.Item name="secret" label={text("cortex.settingspage.managementApiKey")} extra={config.credential_override ? messages.PROCESS_OVERRIDE :
        config.credential_configured ? text("cortex.settingspage.configuredEnterANewKeyToChangeIt") : undefined}>
        <Input.Password autoComplete="new-password" visibilityToggle={false} disabled={!writable || config.credential_override} />
      </Form.Item>
      {notice && <Alert type="error" title={displayMessage(notice)} role="alert" />}
      <div className="cortex-settings-actions">
        <Button htmlType="submit" type="primary" icon={<Save size={16} />} loading={busy}
          disabled={!dirty || !writable || loading}>{text("common.save")}</Button>
        <Button icon={<RefreshCw size={16} />} loading={loading} disabled={dirty || busy}
          onClick={() => void discover()}>{catalog?.checked_at ? text("cortex.settingspage.refreshModels") : text("cortex.settingspage.fetchModels")}</Button>
        {dirty && <small>{text("cortex.settingspage.saveTheConnectionBeforeDiscoveringModels")}</small>}
      </div>
    </Form>
    {catalog?.checked_at && <p className="muted">{text("cortex.settingspage.lastCheck") + ' '}{formatDateTime(catalog.checked_at)}</p>}
    {catalog?.checked_at && catalog.metadata_status !== 'AVAILABLE' && <Alert type="info"
      title={catalog.metadata_status === 'STALE' ? text("cortex.settingspage.connectionChangedFetchModelsAgain") :
        text("cortex.settingspage.modelMetadataWasUnavailableOrEmptyFromTheGateway")} />}
    <DataGrid label={text("cortex.settingspage.litellmModels")} keys={['model_alias', 'model_capability', 'status']}
      detailKeys={['model_alias', 'model_capability', 'status', 'declared_input_limit', 'model_output_limit',
        'model_dimensions', 'model_revision', 'model_input_price', 'model_output_price', 'model_efforts']}
      emptyText={text("cortex.settingspage.modelCatalogIsEmpty")} loading={loading}
      actions={row => {
        const model = catalog?.models.find(item => item.alias === row.id)
        if (!model || ['BLOCKED', 'VERIFIED'].includes(model.status)) return undefined
        return <>
          {model.operation !== 'embedding' && <Button loading={loading} onClick={() => void probe(model.alias, 'completion')}>{text("cortex.settingspage.testTextGeneration")}</Button>}
          {model.operation !== 'completion' && <Button loading={loading} onClick={() => void probe(model.alias, 'embedding')}>{text("cortex.settingspage.testEmbedding")}</Button>}
        </>
      }}
      rows={(catalog?.models ?? []).map(model => ({
        id: model.alias, model_alias: model.alias, status: model.status,
        model_capability: model.operation === 'completion' ? text("cortex.settingspage.textGeneration") : model.operation === 'embedding' ? text("cortex.jobprogress.embedding") : null,
        declared_input_limit: model.input_limit, model_output_limit: model.output_limit,
        model_dimensions: model.dimensions, model_revision: model.revision,
        model_input_price: model.prices[0] == null ? null : (model.prices[0] / 1000).toLocaleString(locale()),
        model_output_price: model.prices[1] == null ? null : (model.prices[1] / 1000).toLocaleString(locale()),
        model_efforts: model.efforts.join(', ') || null,
      }))} />
  </Surface>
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
    onOk={() => form.submit()} okText={text("common.save")} cancelText={text("common.cancel")} confirmLoading={busy}>
    {error && <Alert type="error" title={displayMessage(error)} role="alert" />}
    <Form form={form} layout="vertical" initialValues={catalog.roles[role]} onFinish={submit}>
      <Form.Item label={text("cortex.fields.model_alias")} name="alias" rules={[{ required: true }]}>
        <Select showSearch options={options.map(model => ({ value: model.alias, label: model.alias }))}
          onChange={() => form.setFieldValue('effort', null)} />
      </Form.Item>
      {role !== 'embedding' && Boolean(current?.efforts.length) && <Form.Item label={text("cortex.fields.model_effort")} name="effort">
        <Select placeholder={text("cortex.settingspage.automatic")} allowClear options={current?.efforts.map(value => ({ value, label: effortLabel(value) }))} />
      </Form.Item>}
    </Form>
  </Modal>
}

function effortLabel(effort: string | null) {
  return ({ minimal: text("cortex.settingspage.lowest"), low: text("cortex.settingspage.low"), medium: text("cortex.settingspage.medium"), high: text("cortex.settingspage.high"), xhigh: text("cortex.settingspage.veryHigh") } as Record<string, string>)[effort ?? ''] ?? text("cortex.settingspage.automatic")
}

function SpecialistDialog({ profile, catalog, close, saved }: {
  profile?: Specialist; catalog: ModelSettings; close: () => void; saved: (catalog: ModelSettings) => void;
}) {
  const [form] = Form.useForm<Specialist>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const technology = Form.useWatch('technology', form) ?? profile?.technology
  const alias = Form.useWatch('alias', form)
  const models = catalog.models.filter(model => model.operation === 'completion' && ['METADATA', 'VERIFIED'].includes(model.status))
  const efforts = models.find(model => model.alias === alias)?.efforts ?? []
  const selectors = catalog.specialist_selectors
  const templates = Object.entries(selectors.technologies)
  const choices = (map: Record<string, string>) => Object.entries(map).map(([value, label]) => ({ value, label }))
  async function submit(values: Specialist) {
    setError('')
    setBusy(true)
    try {
      const body = { ...values, instruction_role: values.instruction_role || null,
        expected_revision: profile?.revision ?? 0 }
      const response = await api<ModelSettings>('/settings/models/specialists' + (profile ? '/' + profile.key : ''), {
        method: profile ? 'PUT' : 'POST', body: JSON.stringify(body),
      })
      saved(response)
    } catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }
  return <Modal open title={profile ? text("cortex.settingspage.editExpertProfile") : text("cortex.settingspage.newExpertProfile")} onCancel={close}
    onOk={() => form.submit()} okText={text("common.save")} cancelText={text("common.cancel")} confirmLoading={busy}>
    {error && <Alert type="error" title={displayMessage(error)} role="alert" />}
    <Form form={form} layout="vertical" initialValues={profile ? { ...profile,
      instruction_role: profile.instruction_role === profile.key ? null : profile.instruction_role } : { enabled: true }}
      onFinish={submit}>
      <Form.Item label={text("cortex.oraclesource.profileName")} name="name" rules={[{ required: true, whitespace: true }]}><Input maxLength={80} /></Form.Item>
      <Form.Item label={text("cortex.settingspage.description")} name="description"><Input.TextArea maxLength={400} autoSize={{ minRows: 2, maxRows: 4 }} /></Form.Item>
      <Form.Item label={text("cortex.settingspage.technology")} name="technology" rules={[{ required: true }]}>
        <Select virtual={false} aria-label={text("cortex.settingspage.technology")} options={choices(selectors.technologies)} onChange={() => form.setFieldValue('object_kind', null)} />
      </Form.Item>
      <Form.Item label={text("cortex.fields.source_category")} name="source_kind">
        <Select virtual={false} allowClear placeholder={text("cortex.settingspage.allEligibleSources")} options={choices(selectors.source_kinds)} />
      </Form.Item>
      <Form.Item label={text("cortex.catalogpage.objectType")} name="object_kind">
        <Select virtual={false} allowClear disabled={!technology} placeholder={text("cortex.settingspage.allEligibleObjects")}
          options={(selectors.object_kinds[technology ?? ''] ?? []).map(value => ({ value, label: objectLabel(value) }))} />
      </Form.Item>
      <Form.Item label={text("cortex.fields.model_alias")} name="alias">
        <Select allowClear showSearch placeholder={text("cortex.settingspage.generalExpertAssignment")} onChange={() => form.setFieldValue('effort', null)}
          options={models.map(model => ({ value: model.alias, label: model.alias }))} />
      </Form.Item>
      {efforts.length > 0 && <Form.Item label={text("cortex.fields.model_effort")} name="effort">
        <Select virtual={false} allowClear placeholder={text("cortex.settingspage.automatic")} options={efforts.map(value => ({ value, label: effortLabel(value) }))} />
      </Form.Item>}
      <Form.Item label={text("cortex.fields.instruction")} name="instruction_role">
        <Select virtual={false} allowClear placeholder={text("cortex.settingspage.instructionForThisProfile")}
          options={templates.map(([value, label]) => ({ value, label }))} />
      </Form.Item>
      <Form.Item label={text("cortex.fields.enabled")} name="enabled" valuePropName="checked"><Switch aria-label={text("cortex.fields.enabled")} /></Form.Item>
    </Form>
  </Modal>
}

function RoleSettings({ catalog, saved, onInstruction }: {
  catalog: ModelSettings; saved: (catalog: ModelSettings) => void; onInstruction: (role: string, profile?: string) => void
}) {
  const [selected, setSelected] = useState<Role>()
  const [specialist, setSpecialist] = useState<Specialist | 'new'>()
  const templates = catalog.specialist_selectors.technologies
  return <Surface className="cortex-settings-section" label={text("cortex.settingspage.agentsAndTasks")}>
    <DataGrid label={text("cortex.settingspage.taskAssignments")} keys={['task_role', 'model_alias', 'model_effort', 'instruction', 'status']}
      rows={roles.map(role => {
        const choice = catalog.roles[role.name]
        const model = catalog.models.find(item => item.alias === choice.alias)
        return { id: role.name, task_role: role.label, model_alias: choice.alias, instruction: instructionRoles[role.name] ?? '—',
          model_effort: role.name === 'embedding' ? null : effortLabel(choice.effort), status: model?.status ?? 'MISSING' }
      })}
      rowAction={row => <>
        <Button onClick={() => setSelected(row.id as Role)}>{text("cortex.settingspage.edit")}</Button>
        {row.id !== 'embedding' && <Button type="link" onClick={() => onInstruction(String(row.id))}>{text("cortex.fields.instruction")}</Button>}
      </>} />
    <div className="graph-heading"><h2>{text("cortex.settingspage.expertProfiles")}</h2>
      <Button type="primary" onClick={() => setSpecialist('new')}>{text("cortex.settingspage.addExpertProfile")}</Button>
    </div>
    <DataGrid label={text("cortex.settingspage.expertProfiles")} keys={['task_role', 'model_alias', 'model_effort', 'instruction', 'status']}
      rows={catalog.specialist_profiles.map(profile => {
        const choice = catalog.roles['specialist:' + profile.key]
        const model = catalog.models.find(item => item.alias === choice.alias)
        return { id: profile.key, task_role: profile.name, model_alias: choice.alias, model_effort: effortLabel(choice.effort),
          instruction: profile.instruction_role === profile.key ? profile.name : templates[profile.instruction_role],
          status: profile.enabled ? model?.status ?? 'MISSING' : 'INACTIVE' }
      })} rowAction={row => {
        const profile = catalog.specialist_profiles.find(item => item.key === row.id)!
        return <>
          <Button onClick={() => setSpecialist(profile)}>{text("cortex.settingspage.edit")}</Button>
          <Button type="link" onClick={() => onInstruction(profile.instruction_role, profile.enabled ? profile.key : undefined)}>{text("cortex.fields.instruction")}</Button>
        </>
      }} />
    {selected && <RoleDialog role={selected} catalog={catalog} close={() => setSelected(undefined)}
      saved={value => { saved(value); setSelected(undefined) }} />}
    {specialist && <SpecialistDialog profile={specialist === 'new' ? undefined : specialist} catalog={catalog}
      close={() => setSpecialist(undefined)} saved={value => { saved(value); setSpecialist(undefined) }} />}
  </Surface>
}

export function SettingsPage({ project, active, onTabChange }: { project?: string; active: string; onTabChange: (tab: string) => void }) {
  const [instructionRole, setInstructionRole] = useState('common')
  const [instructionProfile, setInstructionProfile] = useState<string>()
  const [instructionOpen, setInstructionOpen] = useState(false)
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

  if (error) return <Alert type="error" title={displayMessage(error)} role="alert" />
  if (!settings || !catalog) return <Spin aria-label={text("cortex.settingspage.loadingSettings")} />
  const instructionLabels = { ...instructionRoles, ...catalog.specialist_selectors.technologies,
    ...Object.fromEntries(catalog.specialist_profiles.filter(profile => profile.instruction_role === profile.key)
      .map(profile => [profile.key, profile.name])) }
  return <>
    {discoverError && <Alert type="error" title={displayMessage(discoverError)} role="alert" />}
    <Tabs activeKey={active} onChange={onTabChange} items={[
      { key: 'litellm', label: <Semantic field="litellm" />, children:
        <LiteSettings config={settings.litellm} writable={settings.local_write_available} refresh={load}
          discover={discover} probe={probe} loading={discovering} catalog={catalog} /> },
      { key: 'agents', label: <Semantic field="agents" />, children: <RoleSettings catalog={catalog} saved={setCatalog}
        onInstruction={(role, profile) => { setInstructionRole(role); setInstructionProfile(profile); setInstructionOpen(true) }} /> },
    ]} />
    <Modal open={instructionOpen} title={text("cortex.settingspage.expertInstructions")} footer={null} destroyOnHidden width={760}
      onCancel={() => setInstructionOpen(false)}>
      <InstructionsSettings project={project} role={instructionRole} labels={instructionLabels}
        profile={instructionProfile} onSelect={role => {
          setInstructionRole(role)
          setInstructionProfile(catalog.specialist_profiles.find(item => item.key === role && item.enabled)?.key)
        }} />
    </Modal>
  </>
}
