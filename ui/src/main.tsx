import { text, useCortexLanguage, setCortexLanguage, numberFormatter, locale, displayMessage } from './i18n'
import { WorkspaceShell, NavigationRail, WorkspaceLauncher, LoginScreen, LanguageSwitcher, CommandCenter, useUIStrings, translate, type Language, type WorkspaceItem, type CommandItem, UIProvider, PageHeader, Surface, MetricGrid, FilterSection, PanelGrid } from '@cortex/ui'
import '@cortex/ui/styles.css'
import { Alert, App as AntApp, Button, Drawer, Dropdown, Form, Input, Modal, Select, Space, Spin, Tabs } from 'antd'
import type { MenuProps } from 'antd'
import { ChevronDown, Home, Search, Moon, RefreshCw, Sun, LogOut } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, queryPath } from './api'
import { DataGrid, formatDateTime, type Row } from './grid'
import { JobProgress, type JobProgressUpdate } from './job-progress'
import { JobAnalysis, JobOutcome } from './job-analysis'
import { Overview } from './overview'
import { CatalogPage } from './catalog-page'
import { Semantic, SemanticMetric, jobStages, fields } from './semantic'
import { SettingsPage } from './settings-page'
import { SourcesPage } from './sources-page'
import { useList } from './use-list'
import './styles.css'

const pages = ['home', 'overview', 'sources', 'jobs', 'usage', 'catalog', 'settings', 'agents'] as const
const modules = [
  { id: 'overview', labelKey: 'nav.overview', descriptionKey: 'workspace.overviewDescription' },
  { id: 'sources', labelKey: 'nav.sources', descriptionKey: 'workspace.sourcesDescription' },
  { id: 'jobs', labelKey: 'nav.jobs', descriptionKey: 'workspace.jobsDescription' },
  { id: 'settings', labelKey: 'nav.settings', descriptionKey: 'workspace.settingsDescription' },
] as const
const buildTabs = ['jobs', 'usage'] as const
type Page = typeof pages[number]
type PackageDifference = { available: boolean; baseline_at?: string; added?: number; updated?: number; removed?: number }
const titles = {
  jobs: ['created_at', 'source_scope_label', 'duration_ms', 'status', 'sqlite_status'],
  usage: ['model_alias', 'task_role', 'operation', 'attempt_no', 'status', 'input_tokens', 'output_tokens', 'cached_input_tokens', 'reasoning_tokens',
    'cost_nano_usd', 'usage_status', 'cost_status', 'duration_ms', 'started_at', 'finished_at'],
}
type Navigation = (page: Page, component?: string, kind?: string, job?: string, entity?: string, relation?: string) => void

type IncrementalReport = {
  status: string; previous_job?: string; added?: number; updated?: number; removed?: number
  affected?: number; unchanged?: number; parsed_files?: number; reused_parses?: number; reused_vectors?: number
}

function IncrementalResult({ result, openPrevious }: { result: IncrementalReport; openPrevious: (id: string) => void }) {
  const status: Record<string, string> = {
    NO_CHANGE: text("cortex.main.sourceAndJobPolicyAreUnchangedThePreviousPackage"),
    BASELINE_REQUIRED: text("cortex.main.theFirstSqliteFileForThisProjectIsBeing"),
    BASELINE_UNAVAILABLE: text("cortex.main.thePreviousSqliteFileCouldNotBeVerified"),
    PARTIAL_INPUT: text("cortex.main.impactScopeIsPartialBecauseSourcesAreMissing"),
    COMPILER_CHANGED: text("cortex.main.compilerVersionChanged"),
    MODEL_POLICY_CHANGED: text("cortex.main.modelOrInstructionSettingsChanged"),
    IMPACT_LIMIT: text("cortex.main.relationshipChangesExceededTheIncrementalComparisonLimit"),
  }
  const metrics = [
    ['added', text("cortex.main.added"), result.added], ['updated', text("cortex.main.updated"), result.updated], ['removed', text("cortex.main.removed"), result.removed],
    ['entity', text("cortex.main.affectedObject"), result.affected], ['parser', text("cortex.main.reusedParsing"), result.reused_parses],
    ['vectorize', text("cortex.main.reusedVector"), result.reused_vectors],
  ] as const
  return <Surface className="overview-panel" label={text("cortex.main.incrementalUpdate")}>
    <h2>{text("cortex.main.incrementalUpdate")}</h2>
    {status[result.status] && <p role="status">{status[result.status]}</p>}
    {metrics.some(([, , amount]) => amount !== undefined) &&
      <ul className="job-source-list">{metrics.map(([field, label, amount]) => amount !== undefined &&
        <li key={field}><Semantic field={field} label={label} /> <strong>{amount.toLocaleString(locale())}</strong></li>)}</ul>}
    {result.status === 'NO_CHANGE' && result.previous_job &&
      <Button onClick={() => openPrevious(result.previous_job!)}>{text("cortex.main.reviewPreviousPackage")}</Button>}
  </Surface>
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
  return <Modal open title={record ? text("cortex.fields.edit_project") : text("cortex.fields.add_project")} onCancel={close} onOk={() => form.submit()}
    okText={text("common.save")} cancelText={text("common.cancel")} confirmLoading={saving}>
    {error && <Alert type="error" title={displayMessage(error)} role="alert" />}
    <Form form={form} layout="vertical" initialValues={record} onFinish={submit}>
      <Form.Item name="display_name" label={text("cortex.main.projectName")} rules={[{ required: true, whitespace: true, max: 128 }]}><Input /></Form.Item>
      <Form.Item name="code" label={text("cortex.main.projectCode")} rules={[{ required: true, pattern: /^[a-z][a-z0-9-]{1,31}$/ }]}>
        <Input disabled={Boolean(record)} />
      </Form.Item>
    </Form>
  </Modal>
}

function BuildTotals({ counts }: { counts: Record<string, number> }) {
  const values = [
    ['jobs', text("cortex.main.total"), Object.values(counts).reduce((sum, value) => sum + value, 0)],
    ['SUCCEEDED', text("cortex.status.PASS"), counts.SUCCEEDED ?? 0],
    ['RUNNING', text("cortex.main.inProgress"), (counts.QUEUED ?? 0) + (counts.RUNNING ?? 0) + (counts.CANCELLING ?? 0)],
    ['FAILED', text("cortex.main.failedOrInterrupted"), (counts.FAILED ?? 0) + (counts.INTERRUPTED ?? 0)],
    ['CANCELLED', text("cortex.main.cancelled"), counts.CANCELLED ?? 0],
  ] as const
  return <MetricGrid label={text("cortex.main.scanSummary")}>
    {values.map(([field, label, value]) => <SemanticMetric key={label} field={field} status={field !== 'jobs'} label={label} value={value} />)}
  </MetricGrid>
}

function BuildHistoryBars({ data, field, heading }: { data: Row[]; field: 'duration_ms' | 'cost_nano_usd'; heading: string }) {
  const points = data.flatMap(row => typeof row[field] === 'number' && row[field] >= 0
    ? [{ id: String(row.id), date: String(row.created_at), value: row[field] }] : [])
  if (points.length < 2) return null
  const max = Math.max(...points.map(point => point.value), 1)
  const seconds = field === 'duration_ms'
  const number = numberFormatter({ maximumFractionDigits: seconds ? 2 : 9 })
  return <Surface className="overview-panel" label={heading}>
    <h2>{heading}</h2>
    <p className="muted">{seconds ? text("cortex.main.secondsFromStartToCompletion") : text("cortex.main.usdCalculatedFromReportedUsage")}</p>
    <ul className="coverage-bars">{points.map(point => <li key={point.id}>
      <div><time dateTime={point.date}>{formatDateTime(point.date)}</time>
        <b>{number.format(point.value / (seconds ? 1000 : 1e9))}</b></div>
      <progress value={point.value} max={max} aria-label={`${heading} · ${formatDateTime(point.date)}`} />
    </li>)}</ul>
  </Surface>
}

function Screen({ page, project, navigate, jobId }: { page: 'jobs' | 'usage';
  project: string; navigate: Navigation; jobId: string }) {
  const [filter, setFilter] = useState('')
  const [query, setQuery] = useState('')
  const [filtersOpen, setFiltersOpen] = useState(true)
  const [reload, setReload] = useState(0)
  const [selectedJobId, setSelectedJobId] = useState('')
  const [trackedJob, setTrackedJob] = useState<Row>()
  const [jobProgress, setJobProgress] = useState<JobProgressUpdate>()
  const [streamRun, setStreamRun] = useState(0)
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
          setActionError(text("cortex.main.thisJobDoesNotBelongToTheSelectedProject"))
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
    : queryPath('/jobs', {
      project_id: project, limit: '100',
    })
  const list = useList(path, reload)
  const buildMetrics = useList(page === 'jobs' ? queryPath('/build-metrics', { project_id: project }) : undefined, reload)
  const rows = list.data?.items.map(row => {
    if (page === 'jobs') row = { ...row, source_scope_label: row.source_scope === 'partial' ? text("cortex.jobanalysis.partialScan") :
      row.source_scope === 'full' ? text("cortex.jobanalysis.fullProject") : null,
      sqlite_status: row.current_sqlite ? text("cortex.status.UNCHANGED") : row.sqlite_available ? text("cortex.main.archive") : null }
    if (page === 'jobs' && jobProgress && row.id === jobProgress.jobId &&
      jobProgress.eventId > Number(row.last_event_id ?? 0)) return {
        ...row, stage: jobProgress.stage ?? row.stage, status: jobProgress.status ?? row.status,
        completed_units: jobProgress.completed_units ?? row.completed_units,
        total_units: jobProgress.total_units === undefined ? row.total_units : jobProgress.total_units,
      }
    return row
  }).filter(row => !query || titles[page].some(
    field => String(row[field] ?? '').toLocaleLowerCase(locale()).includes(query.toLocaleLowerCase(locale())),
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
    <Button onClick={() => { close(); navigate('jobs', '', '', String(row.id)) }}>{text("cortex.main.trackProgress")}</Button>
    {row.sqlite_available === true && <Button href={'/api/v1/jobs/' + encodeURIComponent(String(row.id)) + '/sqlite'}>{text("cortex.main.downloadSqlite")}</Button>}
    {row.current_sqlite === true && <Semantic field="SUCCEEDED" label={text("cortex.main.currentSqlite")} status />}
    {row.package_id ? <Button onClick={() => { close(); navigate('catalog', '', '', String(row.id)) }}>{text("cortex.jobanalysis.reviewGeneratedKnowledge")}</Button> : null}
    {['QUEUED', 'RUNNING'].includes(String(row.status)) && <Button danger onClick={() => change('/jobs/' + row.id + '/cancel', close, true)}>{text("cortex.main.cancel")}</Button>}
    {['FAILED', 'INTERRUPTED'].includes(String(row.status)) && <Button onClick={() => change('/jobs/' + row.id + '/resume', close, true)}>{text("cortex.main.resume")}</Button>}
  </>
  function openRecord(row: Row) {
    setActionError('')
    if (page !== 'jobs' || !row.package_id) return
    const controller = new AbortController()
    setDetailController(controller)
    api<PackageDifference>('/packages/' + encodeURIComponent(String(row.package_id)) + '/difference', { signal: controller.signal })
      .then(result => { if (!controller.signal.aborted) setDifference(result) })
      .catch(reason => { if (!controller.signal.aborted) setActionError((reason as Error).message) })
  }
  const alert = list.error || jobOptions.error
  const usageEmpty = !selectedJob ? jobId || jobOptions.loading ? undefined : text("cortex.main.noBuildJobWasFoundForThisProject")
    : list.data?.items.length === 0 ? text("cortex.main.noModelCallsWereRecordedForThisJob") : undefined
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
  return <>
    <PageHeader title={<Semantic field="jobs" />} actions={page === 'jobs' && <Button type="primary" onClick={() => navigate('sources')}><Semantic field="scan" label={text("cortex.main.startScan")} /></Button>} />
    <Tabs activeKey={page} onChange={key => navigate(key as Page, '', '', key === 'usage' ? String(activeJob?.id ?? jobId) : '')} items={buildTabs.map(key => ({
      key, label: <Semantic field={key} label={key === 'jobs' ? text("cortex.main.scanHistory") : undefined} />,
    }))} />
    <FilterSection className="filters" open={filtersOpen} onOpenChange={setFiltersOpen}
      actions={<Button type="text" onClick={reset} icon={<RefreshCw size={16} />}>{text("cortex.main.refresh")}</Button>}>
      <form onSubmit={event => { event.preventDefault(); setQuery(filter.trim()) }}>
        {page === 'usage' && <Select aria-label={text("cortex.main.buildJob")} placeholder={text("cortex.main.buildJob")} value={selectedJob || undefined}
          onChange={setSelectedJobId} options={usageJobs.map(row => ({
            label: `${formatDateTime(String(row.created_at))} · ${jobStages[String(row.stage)] ?? row.stage}`,
            value: String(row.id),
          }))} />}
        <Input aria-label={text("cortex.catalogpage.searchText")} value={filter} onChange={event => setFilter(event.target.value)}
          allowClear placeholder={text("cortex.main.searchRecords")} />
        <Button type="primary" htmlType="submit">{text("cortex.catalogpage.search")}</Button>
      </form>
    </FilterSection>
    {(alert || (page === 'jobs' || page === 'usage') && actionError) &&
      <Alert type="error" title={displayMessage(alert || actionError)} role="alert" />}
    {page === 'jobs' && buildMetrics.data?.job_counts && <BuildTotals counts={buildMetrics.data.job_counts} />}
    {page === 'jobs' && activeJob && Array.isArray(activeJob.source_names) && activeJob.source_names.length > 0 &&
      <section className="overview-panel" aria-label={text("cortex.main.selectedScan")}>
        <div className="overview-heading">
          <h2>{activeJob.source_scope === 'partial' ? text("cortex.jobanalysis.partialScan") : text("cortex.main.scan")}</h2>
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
    {page === 'jobs' && buildMetrics.data && <PanelGrid>
      <BuildHistoryBars data={buildMetrics.data.items} field="duration_ms" heading={text("cortex.main.scanDurations")} />
      <BuildHistoryBars data={buildMetrics.data.items} field="cost_nano_usd" heading={text("cortex.main.modelCost")} />
    </PanelGrid>}
    {page === 'usage' && usageEmpty && <Alert type="info" title={usageEmpty} role="status" />}
    {page === 'usage' ? rows.length > 0 && <details className="overview-panel" onToggle={event => setTechnicalDetails(event.currentTarget.open)}>
      <summary>{text("cortex.main.technicalAttemptDetails")}</summary>
      {technicalDetails && <DataGrid rows={rows} keys={titles.usage} label={text("cortex.main.modelAttempts")} loading={list.loading} />}
    </details> :
    <DataGrid key={page} rows={rows} keys={titles[page]}
      detailKeys={page === 'jobs' ? [] : titles[page]} detailWidth={page === 'jobs' ? 820 : undefined}
      loading={list.loading}
      onOpen={openRecord}
      onClose={() => { setDetailController(null); setDifference(undefined); setActionError('') }}
      detailContent={row => <>
        {actionError && <Alert title={displayMessage(actionError)} type="error" role="alert" />}
        {page === 'jobs' && <>
          <JobOutcome key={String(row.id)} row={row} project={project}
            openKnowledge={() => navigate('catalog', '', '', String(row.id))}
            openUsage={() => navigate('usage', '', '', String(row.id))} />
          <JobAnalysis project={project} job={String(row.id)} usageOnly={false} reload={reload} />
        </>}
        {difference && <section aria-label={text("cortex.main.packageDifference")}><h3>{text("cortex.main.packageDifference")}</h3>
          {difference.available ? <>
            {difference.baseline_at && <p className="muted">{text("cortex.main.previousSuccessfulPackage") + ' '}{formatDateTime(difference.baseline_at)}</p>}
            <ul className="coverage-bars">{(['added', 'updated', 'removed'] as const).map(key => {
              const amount = difference[key] ?? 0
              return <li key={key}><Semantic field={key} label={key === 'added' ? text("cortex.main.added") : key === 'updated' ? text("cortex.main.updated") : text("cortex.main.removed")} />
                <progress aria-label={text("cortex.main.valueObjectCount", { p1: key === 'added' ? text("cortex.main.added") : key === 'updated' ? text("cortex.main.updated") : text("cortex.main.removed") })}
                  value={amount} max={Math.max(1, difference.added ?? 0, difference.updated ?? 0, difference.removed ?? 0)} />
                <small>{amount.toLocaleString(locale())}{' ' + text("cortex.main.objects")}</small>
              </li>
            })}</ul>
          </> : <p className="muted">{text("cortex.main.noPreviousPackageToCompare")}</p>}
        </section>}
      </>}
      actions={(row, close) => jobActions(row, close)}
    />}
    {list.data?.next_cursor && <Button onClick={list.more} loading={list.loading}>{text("cortex.main.loadMore")}</Button>}
  </>
}

function readLocation() {
  const [fragment, search] = window.location.hash.slice(1).split('?', 2)
  const filters = new URLSearchParams(search)
  const next = fragment === 'settings/agents' ? 'agents' : fragment === 'jobs/usage' ? 'usage' : fragment === 'overview' && filters.has('detail') ? 'catalog' : fragment
  const page = pages.find(value => value === next) ?? 'home'
  return { page, component: filters.get('component') ?? '', kind: filters.get('kind') ?? '', jobId: filters.get('job') ?? '', entity: filters.get('entity') ?? '', relation: filters.get('relation') ?? '' }
}

function Cortex() {
  const [dark, setDark] = useState(false)
  const language = useCortexLanguage()
  const setLanguage = setCortexLanguage
  useEffect(() => {
    const appearance = dark ? 'dark' : 'light'
    document.documentElement.dataset.theme = appearance
    document.documentElement.dataset.cuiAppearance = appearance
    document.documentElement.dataset.cuiBrand = 'cortex'
    document.documentElement.lang = language
  }, [dark, language])
  return <UIProvider appearance={dark ? 'dark' : 'light'} brand="cortex" language={language}>
    <AntApp><Workspace dark={dark} setDark={setDark} language={language} setLanguage={setLanguage} /></AntApp>
  </UIProvider>
}

function Workspace({ dark, setDark, language, setLanguage }: {
  dark: boolean; setDark: (dark: boolean) => void; language: Language; setLanguage: (language: Language) => void
}) {
  const { t } = useUIStrings()
  const [{ page, component, kind, jobId, entity, relation }, setLocation] = useState(readLocation)
  const [entered, setEntered] = useState(() => readLocation().page !== 'home' || sessionStorage.getItem('cortex.entered') === '1')
  const [commandOpen, setCommandOpen] = useState(false)
  const [sourceAddRequested, requestSourceAdd] = useState(false)
  const [catalogQuery, setCatalogQuery] = useState('')
  const [recent, setRecent] = useState<string>()
  const [project, setProject] = useState('')
  const [projectVersion, setProjectVersion] = useState(0)
  const [projectDialog, setProjectDialog] = useState<'add' | 'edit'>()
  const [projectMenuOpen, setProjectMenuOpen] = useState(false)
  const main = useRef<HTMLElement>(null)
  const projects = useList('/projects', projectVersion)
  const projectRecord = project ? projects.data?.items.find(row => row.id === project) : projects.data?.items[0]
  const availableProject = projectRecord?.id
  useEffect(() => {
    const sync = () => {
      const legacy = window.location.hash
      if (legacy === '#usage') history.replaceState(null, '', '#jobs/' + legacy.slice(1))
      const current = readLocation()
      if (current.page !== 'home') setEntered(true)
      if (current.page !== 'catalog') setCatalogQuery('')
      setLocation(current)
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
    if (next === 'catalog') params.set('detail', '1')
    const fragment = next === 'agents' ? 'settings/agents' : next === 'usage' ? 'jobs/usage' : next === 'catalog' ? 'overview' : next
    setCatalogQuery('')
    if (next !== 'home') {
      setEntered(true)
      sessionStorage.setItem('cortex.entered', '1')
      setRecent(next === 'usage' ? 'jobs' : next === 'catalog' ? 'overview' : next === 'agents' ? 'settings' : next)
    }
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
  function selectProject(next: string) {
    if (!projects.data?.items.some(row=>String(row.id)===next) || next === availableProject) return
    if (component || kind || jobId || entity || relation || catalogQuery) navigate(page)
    setProjectDialog(undefined)
    setProject(next)
  }
  const onProjectAction: MenuProps['onClick'] = ({ key }) => {
    setProjectMenuOpen(false)
    if (key === 'add' || key === 'edit') {
      if (canManageProjects) setProjectDialog(key)
      return
    }
    if (key.startsWith('project:')) selectProject(key.slice('project:'.length))
  }

  const brand = <div className="brand"><img src="/brand/innova-logo.svg" alt="İnnova" /><b>Cortex</b></div>
  const themeControl = <Button icon={dark ? <Sun size={18} /> : <Moon size={18} />}
    aria-label={t(dark ? 'theme.light' : 'theme.dark')} onClick={() => setDark(!dark)} />
  const languageControl = <LanguageSwitcher language={language} onChange={setLanguage} />
  function enter() {
    setEntered(true)
    sessionStorage.setItem('cortex.entered', '1')
    navigate('home')
  }
  function returnToEntry() {
    setCommandOpen(false)
    navigate('home')
    sessionStorage.removeItem('cortex.entered')
    setEntered(false)
  }
  const activeId = page === 'usage' ? 'jobs' : page === 'catalog' ? 'overview' : page === 'agents' ? 'settings' : page
  const moduleItems: WorkspaceItem[] = modules.map(({ id, labelKey, descriptionKey }) => {
    const Icon = fields[id].Icon
    return { id, href: '#' + id, labelKey, descriptionKey, icon: <Icon strokeWidth={1.8} />, onSelect: () => navigate(id) }
  })
  const homeItem: WorkspaceItem = { id: 'home', href: '#home', labelKey: 'nav.home', icon: <Home />, onSelect: () => navigate('home') }
  const projectsForLauncher = (projects.data?.items ?? []).map(row => ({
    id: String(row.id), name: String(row.display_name), selected: row.id === availableProject, onSelect: () => { selectProject(String(row.id)); navigate('overview') },
  }))
  const projectPicker = <Dropdown trigger={['click']} open={projectMenuOpen} onOpenChange={setProjectMenuOpen} menu={{
    items: projectItems, onClick: onProjectAction, selectable: true,
    selectedKeys: availableProject ? ['project:' + String(availableProject)] : [],
  }} placement="bottomRight" disabled={!projectItems.length}>
    <Button className="project-picker" aria-label={t('common.selectProject')} aria-haspopup="menu"
      aria-expanded={projectMenuOpen} icon={<ChevronDown size={16} />} iconPlacement="end">
      <span>{projectRecord?.display_name ? String(projectRecord.display_name) : t('common.selectProject')}</span>
    </Button>
  </Dropdown>
  const routeCommands: CommandItem[] = [homeItem, ...moduleItems].map(item => ({
    ...item, categoryKey: 'search.screen',
    keywords: item.labelKey ? [translate('tr', item.labelKey), translate('en', item.labelKey)] : [],
  }))
  const commands: CommandItem[] = [
    ...routeCommands,
    { id:'usage', labelKey:'nav.usage', keywords:[translate('tr','nav.usage'),translate('en','nav.usage')], categoryKey:'search.screen', onSelect:() => navigate('usage', '', '', jobId), disabled:!availableProject },
    { id:'agents', labelKey:'nav.agents', keywords:[translate('tr','nav.agents'),translate('en','nav.agents')], categoryKey:'search.screen', onSelect:() => navigate('agents') },
    { id:'catalog', labelKey:'common.objectSearch', keywords:[translate('tr','common.objectSearch'),translate('en','common.objectSearch')], categoryKey:'search.action', onSelect:() => navigate('catalog'), disabled:!availableProject },
    { id:'source-add', labelKey:'common.addSource', keywords:[translate('tr','common.addSource'),translate('en','common.addSource')], categoryKey:'search.action', onSelect:() => { navigate('sources'); requestSourceAdd(true) }, disabled:!availableProject },
    ...projectsForLauncher.map(project => ({ id:'project:'+project.id, label:project.name, categoryKey:'common.project' as const, onSelect:project.onSelect })),
  ]
  if (canManageProjects) {
    commands.push({id:'project-add',label:text("cortex.fields.add_project"),categoryKey:'search.action',onSelect:()=>setProjectDialog('add')})
    if (availableProject) commands.push({id:'project-edit',label:text("cortex.fields.edit_project"),categoryKey:'search.action',onSelect:()=>setProjectDialog('edit')})
  }
  if (!entered) return <LoginScreen mode="local" brand={brand} onEnter={enter} toolbar={<Space wrap>{languageControl}{themeControl}</Space>} />
  return <>
    <WorkspaceShell mainRef={main} brand={brand} home={page === 'home'}
      navigation={<NavigationRail items={[homeItem,...moduleItems]} activeId={activeId} />}
      projectPicker={projectPicker}
      search={<Button icon={<Search size={18} />} aria-label={t('search.open')} onClick={()=>setCommandOpen(true)}><span className="workspace-search-label">{t('search.open')}</span><kbd>Ctrl+K</kbd></Button>}
      languageControl={languageControl} themeControl={themeControl}
      profile={<Button icon={<LogOut size={18} />} aria-label={text("cortex.main.returnToStart")} title={text("cortex.main.returnToStart")} onClick={returnToEntry} />}>
          {page === 'home' ? <>
            {projects.error && <Alert type="error" title={displayMessage(projects.error)} />}
            <WorkspaceLauncher items={moduleItems} projects={projectsForLauncher} recentId={recent}
              projectActions={canManageProjects && <Space wrap>
                {Boolean(availableProject) && <Button onClick={()=>setProjectDialog('edit')}><Semantic field="edit_project" /></Button>}
                <Button type="primary" onClick={()=>setProjectDialog('add')}><Semantic field="add_project" /></Button>
              </Space>} />
          </> : projects.error ? <Alert type="error" title={displayMessage(projects.error)} role="alert" /> : projects.loading ? <Spin /> :
            (page === 'settings' || page === 'agents') ? <>
              <PageHeader title={<Semantic field="settings" />} />
              <SettingsPage active={page === 'agents' ? 'agents' : 'litellm'} onTabChange={key=>navigate(key === 'agents' ? 'agents' : 'settings')} key={String(availableProject ?? '')} project={availableProject ? String(availableProject) : undefined} />
            </> : availableProject ? (page === 'sources'
              ? <SourcesPage key={String(availableProject)} project={String(availableProject)} addRequested={sourceAddRequested} onAddOpened={()=>requestSourceAdd(false)}
                openJob={row => navigate('jobs', '', '', String(row.id))} />
              : page === 'overview' || page === 'catalog' ? <>
                <PageHeader title={<Semantic field="overview" />} actions={<Button onClick={() => navigate('catalog')}><Semantic field="catalog" label={text("common.objectSearch")} /></Button>} />
                <Overview project={String(availableProject)} showSources={() => navigate('sources')} showJobs={() => navigate('jobs')}
                  discover={(component, kind, entity, relation) => navigate('catalog', component, kind, '', entity, relation)} />
                <Drawer title={jobId ? text("cortex.jobanalysis.scanResult") : text("cortex.main.objectsAndRelationships")} open={page === 'catalog'}
                  onClose={() => navigate('overview')} size="large" width="min(980px, 100vw)" destroyOnHidden>
                  <CatalogPage key={JSON.stringify([availableProject, component, kind, jobId, entity, relation, catalogQuery])}
                    project={String(availableProject)} initialComponent={component} initialKind={kind} initialEntity={entity}
                    initialRelation={relation} initialQuery={catalogQuery} jobId={jobId} fullContext={() => navigate('catalog')} />
                </Drawer>
              </> : <Screen key={JSON.stringify([availableProject, page, jobId])} page={page}
                project={String(availableProject)} navigate={navigate} jobId={jobId} />) :
              <Alert type="info" title={text("cortex.main.noProjectHasBeenCreatedYet")}
                action={<Button onClick={() => navigate('settings')}>{text("nav.settings")}</Button>} />}
          {canManageProjects && projectDialog && <ProjectDialog record={projectDialog === 'edit' ? projectRecord : undefined}
            close={() => setProjectDialog(undefined)} saved={row => {
              if (row.id !== availableProject && (component || kind || jobId || entity)) navigate(page)
              setProjectDialog(undefined)
              setProject(String(row.id))
              setProjectVersion(value => value + 1)
            }} />}
    </WorkspaceShell>
    <CommandCenter open={commandOpen} onOpenChange={setCommandOpen} items={commands}
      queryAction={availableProject ? query => ({id:'search-object-term',label:t('common.objectSearch')+' · '+query,categoryKey:'search.action',
        onSelect:()=>{navigate('catalog','','',page==='catalog'?jobId:'');setCatalogQuery(query)}}) : undefined} />
  </>
}

const root = document.getElementById('root')
if (root) createRoot(root).render(<Cortex />)
