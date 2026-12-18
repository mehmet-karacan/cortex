import { text, locale, displayMessage } from './i18n'
import { PageHeader, FilterSection, MetricGrid } from '@cortex/ui'
import { Alert, AutoComplete, Button, Form, Input, Modal, Popconfirm, Radio, Select, Space } from 'antd'
import { Plus, RefreshCw, Upload } from 'lucide-react'
import { useEffect, useRef, useState, type Key } from 'react'
import { api, queryPath } from './api'
import { audit, DataGrid, type Row } from './grid'
import { OracleSourceDialog } from './oracle-source'
import { BitbucketConnection } from './bitbucket-profile'
import { Semantic, SemanticMetric, sourceKinds } from './semantic'
import { useList } from './use-list'

const columns = ['source_name', 'source_category', 'acquisition', 'source_detail', 'freshness_status', 'last_scan_at']
const details = [...columns, 'last_scan_status', 'checked_at', 'next_check_at', ...audit]
const sourceOptions = [
  { value: 'git', get label() { return text("cortex.sourcespage.bitbucketRepository") } }, { value: 'ddl_export', get label() { return text("cortex.fields.database") } },
  { value: 'odi_export', get label() { return text("cortex.fields.odi") } }, { value: 'document', get label() { return text("cortex.fields.document") } },
  { value: 'local_folder', get label() { return text("cortex.fields.local_folder") } },
]
const sourceCategories = ['application', 'database', 'odi', 'document']
const intervals = [10, 15, 30, 60].map(value => ({ value, get label() { return value + " " + text("cortex.oraclesource.minutes") } }))
const checks: Record<string, string> = {
  get PASS() { return text("cortex.sourcespage.sourceAccessed") }, get AVAILABLE() { return text("cortex.sourcespage.sourceAccessed") }, get VALIDATED() { return text("cortex.sourcespage.sourceAccessed") },
  get MISSING_CREDENTIAL() { return text("cortex.sourcespage.bitbucketCredentialsAreMissingYouCanDefineASource") },
  get MISSING_CREDENTIALS() { return text("cortex.sourcespage.bitbucketCredentialsAreMissingYouCanDefineASource") },
  get NOT_TESTED() { return text("cortex.sourcespage.connectionHasNotBeenTested") },
  get AUTH_ERROR() { return text("cortex.sourcespage.bitbucketAuthenticationFailed") }, get PERMISSION_DENIED() { return text("cortex.sourcespage.sourceAccessDenied") },
  get AUTH_REJECTED() { return text("cortex.sourcespage.bitbucketCredentialsOrRepositoryAccessWereDenied") },
  get ORIGIN_REJECTED() { return text("cortex.sourcespage.serverAddressDoesNotMatchTheManagementAllowlist") },
  get ORIGIN_REQUIRED() { return text("cortex.sourcespage.aTrustedBitbucketServerAddressMustBeConfiguredIn") },
  get TLS_ERROR() { return text("cortex.sourcespage.theConnectionTlsCertificateCouldNotBeVerified") }, get NETWORK_ERROR() { return text("cortex.sourcespage.theBitbucketNetworkCouldNotBeReached") },
  get TLS_FAILED() { return text("cortex.sourcespage.theConnectionTlsCertificateCouldNotBeVerified") }, get NETWORK_FAILED() { return text("cortex.sourcespage.theBitbucketNetworkCouldNotBeReached") },
  get NOT_FOUND() { return text("cortex.sourcespage.repositoryBranchOrFolderNotFound") }, get ROOTS_REQUIRED() { return text("cortex.sourcespage.anAllowedWorkspaceRootForTheLocalFolderMust") },
  get PATH_NOT_FOUND() { return text("cortex.sourcespage.subfolderNotFoundInThisBranch") }, get OUTSIDE_ROOTS() { return text("cortex.sourcespage.folderIsOutsideTheAllowedWorkspaceRoots") },
  get INVALID_PATH() { return text("cortex.sourcespage.invalidFolderPath") }, get INVALID_BRANCH() { return text("cortex.sourcespage.invalidBranchName") },
  get INVALID_REPOSITORY() { return text("cortex.sourcespage.invalidRepositoryAddress") }, get UNREADABLE() { return text("cortex.sourcespage.folderCouldNotBeRead") },
  get ENTRY_REJECTED() { return text("cortex.sourcespage.theFolderContainsAProhibitedFileOrLink") }, get RATE_LIMITED() { return text("cortex.sourcespage.bitbucketRateLimitReached") },
  get NOT_BUILT() { return text("cortex.sourcespage.theSourceIsReadableAwaitingTheFirstScan") }, get UNCHANGED() { return text("cortex.sourcespage.theSourceHasNotChangedSinceTheLastScan") },
  get ORACLE_AUTH_REJECTED() { return text("cortex.api.oracleRejectedAuthentication") },
  get ORACLE_METADATA_DENIED() { return text("cortex.api.oracleDeniedMetadataReadPermission") },
  get ORACLE_TIMEOUT() { return text("cortex.api.oracleMetadataCheckTimedOut") },
  get ORACLE_SCOPE_EMPTY_OR_INACCESSIBLE() { return text("cortex.sourcespage.theSelectedOracleScopeIsEmptyOrInaccessible") },
  get ORACLE_CONNECTION_FAILED() { return text("cortex.sourcespage.theApprovedOracleConnectionCouldNotBeEstablished") },
  get ORACLE_NETWORK_ENCRYPTION_REQUIRED() { return text("cortex.sourcespage.theOracleTargetRequiresNativeNetworkEncryptionUnsupportedBy") },
  get UNKNOWN() { return text("cortex.sourcespage.oracleInventoryWasVerifiedContentEqualityRemainsUnconfirmed") },
  get POSSIBLY_CHANGED() { return text("cortex.sourcespage.oracleInventoryMayHaveChangedYouCanStartA") },
  get CHANGED() { return text("cortex.sourcespage.theSourceChangedANewScanIsRequired") }, get UNAVAILABLE() { return text("cortex.sourcespage.sourceAccessCouldNotBeVerified") }, get CHECKING() { return text("cortex.sourcespage.checkingSource") },
  get CHECK_STALE() { return text("cortex.sourcespage.theSourceChangedDuringTheCheckCheckAgain") },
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
  return [row.default_branch || text("cortex.sourcespage.repositoryDefaultBranch"), row.subpath !== '.' && row.subpath].filter(Boolean).join(' / ')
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
      if (upload && !files.length && !edit?.input_handle) throw new Error(text("cortex.sourcespage.selectAtLeastOneSourceFile"))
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
    title={edit ? text("cortex.sourcespage.editSource") : text("common.addSource")} okText={text("common.save")} cancelText={text("common.cancel")}
    onOk={() => form.submit()} onCancel={busy ? undefined : close} confirmLoading={busy} closable={!busy}
    mask={{ closable: false }} destroyOnHidden cancelButtonProps={{ disabled: busy }}>
    {error && <Alert type="error" title={displayMessage(error)} role="alert" />}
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
      <Form.Item name="kind" label={text("cortex.fields.source_category")} rules={[{ required: true }]}>
        <Select disabled={Boolean(edit)} options={sourceOptions} virtual={false} />
      </Form.Item>
      <Form.Item name="display_name" label={text("cortex.sourcespage.sourceNameOptional")} rules={[{ max: 128 }]}>
        <Input disabled={files.length > 1} placeholder={text("cortex.sourcespage.theFileOrRepositoryNameIsUsed")} />
      </Form.Item>
      {kind === 'ddl_export' && <>
        <Form.Item label={text("cortex.sourcespage.databaseEngine")}><Input value="Oracle" readOnly /></Form.Item>
        {!edit && <Form.Item name="acquisition" label={text("cortex.sourcespage.ddlSource")}>
          <Radio.Group onChange={event => { if (event.target.value === 'oracle') openOracle() }} options={[
            { value: 'file', label: text("cortex.sourcespage.fileOrArchive") }, { value: 'git', label: text("cortex.sourcespage.bitbucketRepository2") },
            { value: 'oracle', label: text("cortex.fields.oracle_metadata") },
          ]} />
        </Form.Item>}
      </>}
      {(kind === 'git' || folder) && <Form.Item name="source_category" label={text("cortex.sourcespage.sourceContent")}>
        <Select options={[{ value: 'application', label: text("cortex.fields.application") }, { value: 'database', label: text("cortex.sourcespage.databaseDdl") }]} />
      </Form.Item>}
      {git ? <>
        <Form.Item name="connection_profile_id" label={text("cortex.fields.label")}>
          <Select placeholder={text("cortex.sourcespage.defaultBitbucketConnection")} allowClear disabled={listingRepos}
            options={profileOptions.map(row => ({ value: String(row.id), label: String(row.label) }))} />
        </Form.Item>
        <Space className="source-controls" wrap>
          <Button onClick={() => setConnectionOpen(true)}>{text("cortex.oraclesource.addConnectionProfile")}</Button>
          {connectionId && <Button loading={listingRepos} onClick={() => void listRepos()}>{text("cortex.sourcespage.getRepositories")}</Button>}
          {repositories?.next_cursor && <Button loading={listingRepos} onClick={() => void listRepos(true)}>{text("cortex.sourcespage.moreRepositories")}</Button>}
        </Space>
        {connections.error && <Alert type="warning" title={displayMessage(connections.error)} />}
        <Form.Item name="repository_ref" label={text("cortex.sourcespage.repositoryProjectRepositoryOrHttpsUrl")} rules={[{ required: true, whitespace: true, message: text("cortex.sourcespage.enterTheRepositoryAddress") }]}>
          <AutoComplete placeholder={text("cortex.sourcespage.projectRepository")} options={repositories?.items.map(row => ({ value: row.reference }))}
            filterOption={(input, option) => String(option?.value).toLocaleLowerCase(locale()).includes(input.toLocaleLowerCase(locale()))} />
        </Form.Item>
        <Form.Item name="default_branch" label={text("cortex.sourcespage.branchOptional")}>
          <AutoComplete placeholder={text("cortex.sourcespage.repositoryDefaultBranch")} options={preview?.items?.map(row => ({ value: row.name }))} />
        </Form.Item>
        <Form.Item name="directory_mode" label={text("cortex.sourcespage.scanScope")}>
          <Radio.Group options={[{ value: 'whole', label: text("cortex.sourcespage.entireRepository") }, { value: 'subpath', label: text("cortex.sourcespage.specificSubfolder") }]} />
        </Form.Item>
        {directory === 'subpath' && <Form.Item name="subpath" label={text("cortex.sourcespage.repositorySubfolder")} rules={[{ required: true, whitespace: true }]}>
          <Input placeholder="src/main" />
        </Form.Item>}
      </> : folder ? <Form.Item name="folder_path" label={text("cortex.sourcespage.localFolderPath")} rules={[{ required: true, whitespace: true }]}>
        <Input />
      </Form.Item> : <>
        <label className="upload"><Upload size={17} />{text("cortex.sourcespage.sourceFile")}<input type="file" multiple={!edit} accept={kind === 'ddl_export' ? '.zip,.sql,.ddl' : kind === 'odi_export' ? '.xml,.zip,.7z' : '.zip,.sql,.xml,.jrxml,.txt,.md,.json,.py,.docx,.pdf'}
            disabled={busy} onChange={event => setFiles(Array.from(event.target.files ?? []))} />
        </label>
        {kind === 'odi_export' && <p className="muted">{text("cortex.sourcespage.selectXmlZipOr7zForTheOdi11g")}</p>}
        {files.length > 0 && <ul className="source-files">{files.map((file, index) => <li key={index}>{file.name}</li>)}</ul>}
        {edit && !files.length && <p className="muted">{text("cortex.sourcespage.currentFile") + ' '}{String(edit.source_name)}</p>}
      </>}
      {(git || folder) && <Space wrap className="source-controls">
        <Button loading={checking} onClick={() => check()}>{git ? text("cortex.sourcespage.checkRepositoryAndBranches") : text("cortex.sourcespage.checkFolder")}</Button>
        {git && preview?.next_cursor && <Button onClick={() => check(true)} loading={checking}>{text("cortex.sourcespage.moreBranches")}</Button>}
      </Space>}
      {preview ? <Alert type={successful.has(preview.status) ? 'success' : 'warning'}
        title={checks[preview.status] ?? text("cortex.sourcespage.connectionCouldNotBeVerified")} role="status"
        description={preview.items?.length ? text("cortex.sourcespage.valueBranchesDefaultValue", { p1: preview.items.length, p2: preview.default_branch ?? text("common.unknown") }) :
          typeof preview.file_count === 'number' ? text("cortex.sourcespage.valueFiles", { p1: preview.file_count }) : undefined} /> :
        git && <p className="muted">{text("cortex.sourcespage.repositoryAccessHasNotBeenVerifiedYet")}</p>}
      <Form.Item name="check_minutes" label={text("cortex.oraclesource.updateCheck")}>
        <Select options={[{ value: 'manual', label: text("cortex.oraclesource.manual") }, ...intervals]} />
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

export function SourcesPage({ project, openJob, addRequested, onAddOpened }: { project: string; openJob: (row: Row) => void; addRequested: boolean; onAddOpened: () => void }) {
  const [reload, setReload] = useState(0)
  const [selected, setSelected] = useState<Key[]>([])
  const [draft, setDraft] = useState('')
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState(false)
  const [dialog, setDialog] = useState<'add' | 'oracle' | Row>()
  useEffect(() => { if (addRequested) { setDialog('add'); onAddOpened() } }, [addRequested, onAddOpened])
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ text: string; error?: boolean }>()
  const pending = useRef<{ fingerprint: string; key: string } | undefined>(undefined)
  const watch = useRef(false)
  const mounted = useRef(true)
  useEffect(() => { mounted.current = true; return () => { mounted.current = false } }, [])
  const list = useList(queryPath('/sources', { project_id: project, limit: '100' }), reload)
  const rows = (list.data?.items ?? []).map(row => ({
    ...row, source_detail: sourceLocation(row),
    acquisition: row.kind === 'oracle_metadata' ? 'oracle_metadata' : row.kind === 'git' ? 'bitbucket' : row.kind === 'local_folder' ? 'local_folder' : text("cortex.sourcespage.fileOrArchive2"),
    freshness_status: (row.freshness as { status?: string } | null)?.status ?? 'UNKNOWN',
    checked_at: (row.freshness as { checked_at?: string } | null)?.checked_at,
    next_check_at: (row.freshness as { next_check_at?: string } | null)?.next_check_at,
    last_scan_status: !row.last_scan_status || row.last_scan_status === 'IDLE' ? 'NOT_SCANNED' : row.last_scan_status,
  } as Row)).filter(row => !query || [row.source_name, row.source_detail, sourceKinds[String(row.kind)]].some(
    value => String(value ?? '').toLocaleLowerCase(locale()).includes(query.toLocaleLowerCase(locale())),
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
        setMessage({ text: checks[result.status] ?? text("cortex.sourcespage.sourceStatusCouldNotBeVerified") })
        refresh()
      }
    } catch (error) { setMessage({ text: (error as Error).message, error: true }) }
  }
  return <>
    <PageHeader title={<Semantic field="sources" />} actions={<Space wrap>
        <Button disabled={!list.data?.items.length || busy} onClick={() => scan()}><Semantic field="scan" label={text("cortex.main.startScan")} /></Button>
        <Button type="primary" icon={<Plus size={17} />} onClick={() => setDialog('add')}>{text("common.addSource")}</Button>
      </Space>} />
    <FilterSection className="filters" open={filter} onOpenChange={setFilter} actions={<Space wrap>
          {selected.length > 0 && <Button disabled={busy} onClick={() => scan(selected.map(String))}>
            <Semantic field="scan" label={text("cortex.sourcespage.scanSelectedValue", { p1: selected.length })} />
          </Button>}
          <Button type="text" onClick={refresh} icon={<RefreshCw size={16} />}>{text("cortex.main.refresh")}</Button>
        </Space>}>
      <form onSubmit={event => { event.preventDefault(); setQuery(draft.trim()) }}>
        <Input aria-label={text("cortex.catalogpage.searchText")} value={draft} allowClear onChange={event => setDraft(event.target.value)} />
        <Button htmlType="submit">{text("cortex.catalogpage.search")}</Button>
      </form>
    </FilterSection>
    {(list.error || message) && <Alert type={list.error || message?.error ? 'error' : 'info'}
      title={displayMessage(list.error || message?.text)} role={list.error || message?.error ? 'alert' : 'status'} />}
    {list.data?.source_counts && <MetricGrid label={text("cortex.sourcespage.sourceDistribution")}>
      <SemanticMetric field="sources" label={text("cortex.sourcespage.totalSources")} value={Object.values(list.data.source_counts).reduce((sum, n) => sum + n, 0)} />
      {sourceCategories.filter(key => key !== 'document' || list.data?.source_counts?.[key]).map(key =>
        <SemanticMetric key={key} field={key} value={list.data?.source_counts?.[key] ?? 0} />)}
    </MetricGrid>}
    <DataGrid rows={rows} keys={columns} detailKeys={details} loading={list.loading}
      selectedKeys={selected} onSelectionChange={setSelected} label={text("cortex.sourcespage.projectSources")}
      rowAction={row => <Button type="text" disabled={busy} onClick={() => scan([String(row.id)])}>
        <Semantic field="scan" />
      </Button>}
      onOpen={() => setMessage(undefined)}
      detailContent={() => message && <Alert type={message.error ? 'error' : 'info'} title={displayMessage(message.text)} />}
      actions={(row, close) => <Space wrap>
        <Button onClick={() => { close(); setDialog(row) }}>{text("cortex.settingspage.edit")}</Button>
        <Button onClick={() => sourceAction(row)}>{text("cortex.sourcespage.checkForChanges")}</Button>
        <Popconfirm title={text("cortex.sourcespage.removeThisSourceFromFutureScans")} okText={text("cortex.sourcespage.remove")} cancelText={text("common.cancel")}
          onConfirm={() => sourceAction(row, close)}><Button danger>{text("cortex.sourcespage.remove")}</Button></Popconfirm>
      </Space>} />
    {list.data?.next_cursor && <Button onClick={list.more} loading={list.loading}>{text("cortex.main.loadMore")}</Button>}
    {dialog === 'oracle' || typeof dialog === 'object' && dialog.kind === 'oracle_metadata'
      ? <OracleSourceDialog project={project} edit={dialog === 'oracle' ? undefined : dialog} changed={() => { refresh(); setDialog(undefined) }}
        close={() => setDialog(dialog === 'oracle' ? 'add' : undefined)} />
      : dialog && <SourceDialog project={project} edit={dialog === 'add' ? undefined : dialog} changed={refresh}
        openOracle={() => setDialog('oracle')} close={() => setDialog(undefined)} />}
  </>
}
