import { text, numberFormatter, useCortexLanguage, displayMessage } from './i18n'
import { MetricGrid, Surface, PanelGrid } from '@cortex/ui'
import { Alert, Button, Empty, Modal, Select, Spin } from 'antd'
import { ArrowRight, ArrowUpRight, Maximize2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { api, queryPath } from './api'
import { GraphCanvas, GraphLegend, countFormat as number, isDrawableStatus, objectField, objectLabel, relationLabel } from './graph'
import type { GraphEdge } from './graph'
import { formatDateTime } from './grid'
import { Semantic, SemanticMetric, sourceKinds } from './semantic'

type Source = { source_key: string; component_id: string; component_label?: string; kind: string; status: string; inspected_count: number | null;
  oracle_coverage?: { discovered: number; selected: number; acquired: number; unavailable: number; excluded: number }
  parsed_files: number; fully_parsed_files?: number; partially_parsed_files?: number; unresolved_count: number | null }
type Kind = { component_id: string; kind: string; count: number }
type Technology = { component_id: string; language: string; parser: string; count: number }
type Declaration = { component_id: string; technology: string; count: number }
type Link = { origin: string; target: string; kind: string; verification_status: string; count: number; sample_entity?: string; sample_relation?: string }
type OverviewData = { data_status: string; sqlite_job_id?: string; catalog_warnings?: string[]; analysis_applied?: boolean;
  updated_at?: string; sources_changed?: boolean;
  source_scope?: 'full' | 'partial' | null; partial_available?: boolean;
  sources?: Source[]; component_labels?: Record<string, string>; kinds?: Kind[]; technologies?: Technology[]; declared_technologies?: Declaration[]; links?: Link[] }
type OverviewProps = { project: string; jobId?: string; showSources: () => void;
  showJobs: () => void; discover: (component: string, kind?: string, entity?: string, relation?: string) => void }
type CountEntry = { kind: string; count: number }
type Component = { id: string; kinds: Kind[]; technologies: Technology[]; declarations: Declaration[]; count: number }
type LinkGroup = GraphEdge & { items: Link[]; count: number }

const diagramLinkLimit = 12
const diagramComponentLimit = 7
const chartColors = ['info', 'teal', 'violet', 'warning', 'pink', 'soft']
const percent = numberFormatter({ style: 'percent', maximumFractionDigits: 1 })
const descending = (a: CountEntry, b: CountEntry) => b.count - a.count || a.kind.localeCompare(b.kind, 'tr')

function distribution(rows: CountEntry[]) {
  const totals = new Map<string, number>()
  for (const { kind, count } of rows) totals.set(kind, (totals.get(kind) ?? 0) + count)
  return [...totals].map(([kind, count]) => ({ kind, count })).filter(row => row.count > 0).sort(descending)
}

function Donut({ title, rows, label, unit }: { title: string; rows: CountEntry[]; label: (kind: string) => string; unit: string }) {
  const sorted = distribution(rows)
  const total = sorted.reduce((sum, row) => sum + row.count, 0)
  const lead = sorted.slice(0, 5)
  const rest = sorted.slice(5).reduce((sum, row) => sum + row.count, 0)
  const items = lead.map(row => ({ name: label(row.kind), ...row }))
  if (rest > 0) items.push({ name: text("cortex.overview.other"), kind: '', count: rest })
  let degrees = 0
  const slices = items.map((row, index) => {
    const color = `var(--color-${chartColors[index]})`
    const end = degrees + row.count * 360 / total
    const range = `${color} ${degrees}deg ${end}deg`
    degrees = end
    return { ...row, color, range }
  })
  return <section className="overview-distribution" aria-label={title}>
    <h2>{title}</h2>
    {!total ? <p className="muted">{text("cortex.overview.visible") + ' '}{unit}{' ' + text("cortex.overview.notAvailable")}</p> : <div className="overview-chart-body">
      <div className="overview-chart-ring" style={{ background: `conic-gradient(${slices.map(slice => slice.range).join(', ')})` }}>
        <span><strong>{number.format(total)}</strong><small>{unit}</small></span>
      </div>
      <ul className="chart-legend">{slices.map(slice => <li key={slice.kind}>
        <i style={{ background: slice.color }} aria-hidden="true" />
        <span>{slice.name} <b>{number.format(slice.count)}</b></span><small>{percent.format(slice.count / total)}</small>
      </li>)}</ul>
    </div>}
    {rest > 0 && <details className="graph-alternative"><summary>{text("cortex.overview.otherTypes")}</summary>
      <ul className="overview-other-kinds">{sorted.slice(5).map(row => <li key={row.kind}>
        <span>{label(row.kind)}</span><b>{number.format(row.count)}</b><small>{percent.format(row.count / total)}</small>
      </li>)}</ul>
    </details>}
  </section>
}

function architecture(sources: Source[], kinds: Kind[], technologies: Technology[], declarations: Declaration[], links: Link[]) {
  const components = new Map<string, Component>()
  const component = (id: string) => {
    const value = components.get(id) ?? { id, kinds: [], technologies: [], declarations: [], count: 0 }
    components.set(id, value)
    return value
  }
  for (const source of sources) component(source.component_id)
  for (const kind of kinds) {
    const value = component(kind.component_id)
    value.kinds.push(kind)
    value.count += kind.count
  }
  for (const technology of technologies) component(technology.component_id).technologies.push(technology)
  for (const declaration of declarations) component(declaration.component_id).declarations.push(declaration)
  const groups = new Map<string, LinkGroup>()
  for (const link of links) {
    if (!isDrawableStatus(link.verification_status) || link.count <= 0) continue
    component(link.origin)
    component(link.target)
    const id = JSON.stringify([link.origin, link.target, link.verification_status])
    const group = groups.get(id) ?? { id, from: link.origin, to: link.target, status: link.verification_status, items: [], count: 0, label: '' }
    group.items.push(link)
    group.count += link.count
    groups.set(id, group)
  }
  for (const value of components.values()) value.kinds.sort(descending)
  for (const group of groups.values()) {
    group.items.sort(descending)
    const name = group.items.length === 1 ? relationLabel(group.items[0].kind) : text("cortex.overview.valueTypes", { p1: number.format(group.items.length) })
    group.label = `${name} · ${number.format(group.count)}`
  }
  return { components: [...components.values()].sort((a, b) => b.count - a.count || a.id.localeCompare(b.id, 'tr')),
    groups: [...groups.values()].sort((a, b) => b.count - a.count) }
}

function ArchitectureMap({ sources, labels, kinds, technologies, declarations, links, discover }: {
  sources: Source[]; labels: Record<string, string>; kinds: Kind[]; technologies: Technology[]; declarations: Declaration[]; links: Link[]; discover: OverviewProps['discover'];
}) {
  const language = useCortexLanguage()
  const [selection, select] = useState('')
  const [selectedLink, selectLink] = useState('')
  const [expanded, setExpanded] = useState(false)
  const { components, groups } = useMemo(() => architecture(sources, kinds, technologies, declarations, links),
    [sources, kinds, technologies, declarations, links, language])
  const focused = components.find(row => row.id === selection) ?? components[0]
  if (!focused) return <Surface className="overview-panel" label={text("cortex.overview.architectureMap")}>
    <h2>{text("cortex.overview.architectureMap")}</h2><p className="muted">{text("cortex.overview.noVisibleComponentsInThisScope")}</p>
  </Surface>

  const touchesFocus = (group: LinkGroup) => group.from === focused.id || group.to === focused.id
  const connected = groups.filter(touchesFocus)
  const nearby = new Set([focused.id, ...connected.flatMap(group => [group.from, group.to]), ...components.map(row => row.id)])
  const visibleIds = new Set([...nearby].slice(0, diagramComponentLimit))
  const nodes = components.filter(row => visibleIds.has(row.id)).map(row => {
    const tech = distribution(row.technologies.filter(item => item.language && item.language !== 'unknown')
      .map(item => ({ kind: item.language, count: item.count }))).slice(0, 3).map(item => item.kind).join(' · ')
    return { id: row.id, label: labels[row.id] ?? row.id, field: 'component_id', subtitle: tech || undefined,
      detail: <span className="graph-node-kinds">{row.kinds.slice(0, 2).map(kind => <span key={kind.kind} title={objectLabel(kind.kind)}>
        <Semantic field={objectField(kind.kind)} label={objectLabel(kind.kind)} /><b>{number.format(kind.count)}</b>
      </span>)}</span> }
  })
  const shown = [...connected, ...groups.filter(group => !touchesFocus(group))]
    .filter(group => visibleIds.has(group.from) && visibleIds.has(group.to)).slice(0, diagramLinkLimit)
  const chosen = groups.find(group => group.id === selectedLink)
  const focus = (id: string) => { select(id); selectLink('') }
  const openDetail: OverviewProps['discover'] = (component, kind, entity, relation) => {
    setExpanded(false)
    discover(component, kind, entity, relation)
  }
  const openConnection = (id: string) => {
    selectLink(id)
    const group = groups.find(item => item.id === id)
    const sample = group?.items.find(item => item.sample_entity)
    if (group) openDetail(group.from, undefined, sample?.sample_entity, sample?.sample_relation)
  }
  const content = <>
    {components.length > 1 && <Select aria-label={text("cortex.overview.selectComponent")} showSearch value={focused.id} onChange={focus}
      options={components.map(row => ({ value: row.id, label: labels[row.id] ?? row.id }))} />}
    {groups.length > 0 && <GraphLegend />}
    <GraphCanvas nodes={nodes} edges={shown} focus={focused.id} activeEdge={chosen?.id}
      onNode={id => { focus(id); openDetail(id) }} onEdge={openConnection}
      label={text("cortex.overview.componentArchitectureGraph")} variant="architecture" />
    {(components.length > nodes.length || groups.length > shown.length) && <p className="graph-subset muted" role="status">
      {number.format(nodes.length)} / {number.format(components.length)}{' ' + text("cortex.overview.components") + ' '}{number.format(shown.length)} / {number.format(groups.length)}{' ' + text("cortex.overview.connectionGroups")}</p>}
    {chosen ? <div className="graph-selection" aria-live="polite">
      <div className="graph-route"><strong>{labels[chosen.from] ?? chosen.from}</strong><ArrowRight size={16} aria-label="hedefine" /><strong>{labels[chosen.to] ?? chosen.to}</strong>
        <Semantic field={chosen.status} status /></div>
      <ul className="graph-edge-kinds">{chosen.items.map(link => <li key={link.kind}>
        <Semantic field="relation" label={relationLabel(link.kind)} /><b>{number.format(link.count)}</b>
      </li>)}</ul>
      {chosen.items[0]?.sample_entity && <Button type="link"
        onClick={() => openConnection(chosen.id)}>{text("cortex.overview.reviewEvidence")}</Button>}
    </div> : <div className="graph-selection" aria-live="polite">
      <div className="graph-heading"><h3><Semantic field="component_id" label={labels[focused.id] ?? focused.id} /></h3>
        <Button onClick={() => openDetail(focused.id)} icon={<ArrowUpRight size={16} aria-hidden="true" />}>{text("cortex.overview.reviewComponent")}</Button></div>
      {focused.technologies.length > 0 && <details className="graph-alternative"><summary>{text("cortex.overview.parserDetails")}</summary>
        <p className="muted overview-technologies">
          {focused.technologies.map(row => `${row.language || text("common.unknown")} · ${row.parser === 'none' ? text("cortex.overview.noParser") : row.parser}`).join(' / ')}</p>
      </details>}
      {focused.declarations.length > 0 && <p className="muted">{text("cortex.overview.technologiesDeclaredInManifest") + ' '}{focused.declarations.map(row => row.technology).join(', ')}</p>}
      {focused.kinds.length > 0 && <details className="graph-alternative"><summary>{text("cortex.overview.objectTypes")}</summary>
        <div className="graph-relation-buttons">{focused.kinds.map(row => <button type="button" key={row.kind}
          onClick={() => openDetail(focused.id, row.kind)}><Semantic field={objectField(row.kind)} label={objectLabel(row.kind)} /> <b>{number.format(row.count)}</b></button>)}</div>
      </details>}
    </div>}
    {connected.length > 0 && <details className="graph-alternative">
      <summary>{text("cortex.knowledgegraph.connectionList")}</summary>
      <ul>{connected.map(group => <li key={group.id}>
        <button type="button" aria-pressed={chosen?.id === group.id} onClick={() => openConnection(group.id)}>
          <span className="graph-route">{labels[group.from] ?? group.from}<ArrowRight size={15} aria-label="hedefine" />{labels[group.to] ?? group.to}</span>
          <span>{group.label} · <Semantic field={group.status} status /></span>
        </button>
      </li>)}</ul>
    </details>}
  </>
  return <Surface className="overview-panel overview-architecture" label={text("cortex.overview.architectureMap")}>
    <div className="graph-heading"><h2>{text("cortex.overview.architectureMap")}</h2>
      <Button icon={<Maximize2 size={16} />} onClick={() => setExpanded(true)}>{text("cortex.overview.expandMap")}</Button>
    </div>
    {!expanded && content}
    <Modal open={expanded} title={text("cortex.overview.architectureMap")} width={1180} footer={null} onCancel={() => setExpanded(false)}>
      {expanded && <div className="expanded-architecture">{content}</div>}
    </Modal>
  </Surface>
}

function ObjectKinds({ kinds }: { kinds: Kind[] }) {
  const entries = distribution(kinds)
  const shown = entries.slice(0, 8)
  const max = Math.max(1, ...shown.map(item => item.count))
  return <Surface className="overview-panel" label={text("cortex.overview.objectTypeDistribution")}>
    <h2>{text("cortex.overview.objectTypeDistribution")}</h2>
    <ul className="coverage-bars">{shown.map(item => <li key={item.kind}>
      <div><Semantic field={objectField(item.kind)} label={objectLabel(item.kind)} /><b>{number.format(item.count)}</b></div>
      <progress max={max} value={item.count} aria-label={objectLabel(item.kind)} />
    </li>)}</ul>
    {entries.length > shown.length && <details><summary>{text("cortex.overview.otherTypes")}</summary>
      <ul className="overview-links">{entries.slice(shown.length).map(item => <li key={item.kind}>
        <Semantic field={objectField(item.kind)} label={objectLabel(item.kind)} /><b>{number.format(item.count)}</b>
      </li>)}</ul>
    </details>}
  </Surface>
}

export function Overview(props: OverviewProps) {
  return <ProjectOverview key={JSON.stringify([props.project, props.jobId])} {...props} />
}

function ProjectOverview({ project, jobId, showSources, showJobs, discover }: OverviewProps) {
  const [record, setRecord] = useState<OverviewData>()
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    api<OverviewData>(queryPath('/catalog/overview', { project_id: project, ...(jobId ? { job_id: jobId } : {}) }),
      { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setRecord(value) })
      .catch((reason: Error) => { if (!controller.signal.aborted) setError(reason.message) })
    return () => controller.abort()
  }, [project, jobId])
  if (error) return <Alert title={displayMessage(error)} type="error" role="alert" />
  if (!record) return <Spin aria-label={text("cortex.overview.loadingPackageSummary")} />
  if (record.data_status === 'empty') return <Surface className="overview-panel" label={text("cortex.overview.knowledgePackage")}>
    <Empty description={jobId ? text("cortex.overview.noReviewableKnowledgePackageWasFoundForThisJob") : record.partial_available
      ? text("cortex.overview.theFullProjectPackageIsNotReadyPartialScan")
      : text("cortex.overview.aReviewableKnowledgePackageIsNotReadyForThis")}>
      <div className="overview-actions"><Button onClick={showSources}>{text("cortex.overview.openSources")}</Button>
        <Button type="primary" onClick={showJobs}>{text("cortex.overview.openScans")}</Button></div>
    </Empty>
  </Surface>

  const { sources = [], kinds = [], technologies = [], declared_technologies: declarations = [], links = [] } = record
  const objectCount = kinds.reduce((sum, row) => sum + row.count, 0)
  const linkCount = links.reduce((sum, row) => sum + row.count, 0)
  const candidateLinks = links.filter(row => row.verification_status === 'CANDIDATE').reduce((sum, row) => sum + row.count, 0)
  const rules = kinds.filter(row => row.kind === 'business_rule').reduce((sum, row) => sum + row.count, 0)
  const sourceDistribution = distribution(sources.map(row => ({ kind: row.kind, count: 1 })))
  return <div className="project-overview">
    <section className="overview-summary" aria-label={text("cortex.overview.packageTotals")}>
      <Surface className="overview-panel overview-summary-status"><Semantic field="SUCCEEDED"
        label={record.sqlite_job_id ? jobId ? text("cortex.overview.archivedSqlite") : text("cortex.main.currentSqlite") : text("cortex.overview.catalogSummary")} status />
        {record.source_scope === 'partial' && <Semantic field="PARTIAL" label={text("cortex.overview.partialSourceScope")} status />}
        {record.updated_at && <time dateTime={record.updated_at}>{formatDateTime(record.updated_at)}</time>}
        {record.sqlite_job_id && <Button href={'/api/v1/jobs/' + encodeURIComponent(record.sqlite_job_id) + '/sqlite'}>{text("cortex.main.downloadSqlite")}</Button>}
      </Surface>
      <MetricGrid label={text("cortex.overview.knowledgePackageSummary")}>
        <SemanticMetric field="sources" value={sources.length} />
        <SemanticMetric field="catalog" label={text("cortex.jobanalysis.technicalObjects")} value={objectCount} />
        <SemanticMetric field="relation" label={text("cortex.overview.technicalRelationships")} value={linkCount}
          detail={candidateLinks > 0 ? number.format(candidateLinks) + " " + text("cortex.overview.candidateRelationships") : undefined} />
        <SemanticMetric field="verification_status" label={text("cortex.catalogpage.businessRules")}
          value={record.analysis_applied === false && !rules ? null : rules}
          detail={record.analysis_applied === false && !rules ? text("cortex.overview.expertScanRequired") : undefined} />
      </MetricGrid>
    </section>
    {record.sources_changed && <Alert type="warning" role="status" title={text("cortex.overview.packageIsOutOfDateSourceDefinitionsChangedAfter")} />}
    {record.source_scope === 'partial' && <Alert type="warning" role="status" title={text("cortex.overview.someProjectSourcesHaveNotBeenScannedYet")} />}
    {!!record.catalog_warnings?.length && <details className="overview-panel">
      <summary>{text("cortex.overview.sourceAndAnalysisWarnings")}</summary>
      <ul>{record.catalog_warnings.map(code => <li key={code}>{
        code === 'ANALYSIS_INCOMPLETE' ? text("cortex.overview.someExpertWorkUnitsRemainOpenReviewDetailsIn") :
        code.startsWith('ODI_') ? text("cortex.overview.someOdiReferencesOrDataFlowsCouldNotBe") :
        code === 'SECRET_EXCLUDED' ? text("cortex.overview.sourceFragmentsContainingSensitiveContentWereExcluded") :
        code === 'REQUIRED_SOURCE_MISSING' ? text("cortex.overview.someSourcesHaveNoScanResultsYet") :
        text("cortex.overview.someSourceRecordsHavePartialScope")
      } <small className="muted">({code})</small></li>)}</ul>
    </details>}
    <PanelGrid wideFirst>
      <ArchitectureMap sources={sources} labels={record.component_labels ?? {}} kinds={kinds} technologies={technologies} declarations={declarations} links={links} discover={discover} />
      <aside className="overview-side" aria-label={text("cortex.overview.catalogDistributions")}>
        <Surface className="overview-panel overview-distributions">
          <Donut title={text("cortex.overview.technologyDistribution")} rows={technologies.map(item => ({ kind: item.language, count: item.count }))}
            label={name => name === 'unknown' ? text("common.unknown") : name} unit={text("cortex.overview.files")} />
          <details className="job-diagnostics"><summary>{text("cortex.overview.relationshipTypes")}</summary>
            <Donut title={text("cortex.overview.relationshipDistribution")} rows={links} label={relationLabel} unit={text("cortex.overview.relationships")} />
          </details>
        </Surface>
        <ObjectKinds kinds={kinds} />
      </aside>
    </PanelGrid>
    <Surface title={text("cortex.overview.packageSourceScope")}>
      {sourceDistribution.length > 0 ? <ul className="coverage-bars">{sourceDistribution.map(row =>
        <li key={row.kind}>
          <div><Semantic field="source_key" label={sourceKinds[row.kind] ?? text("cortex.overview.otherSource")} />
            <b>{number.format(row.count)}</b></div>
          <progress value={row.count} max={sources.length} aria-label={sourceKinds[row.kind] ?? text("cortex.overview.otherSource")} />
        </li>)}</ul> : <p className="muted">{text("cortex.overview.noVisibleSourcesInThisScope")}</p>}
    </Surface>
  </div>
}
