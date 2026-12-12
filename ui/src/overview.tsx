import { Alert, Button, Empty, Select, Spin } from 'antd'
import { ArrowRight, ArrowUpRight } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { api, queryPath } from './api'
import { GraphCanvas, GraphLegend, countFormat as number, isDrawableStatus, objectLabel, relationLabel } from './graph'
import type { GraphEdge } from './graph'
import { formatDateTime } from './grid'
import { Semantic, sourceKinds } from './semantic'

type Source = { source_key: string; component_id: string; kind: string; status: string; inspected_count: number | null;
  parsed_files: number; unresolved_count: number | null }
type Kind = { component_id: string; kind: string; count: number }
type Technology = { component_id: string; language: string; parser: string; count: number }
type Declaration = { component_id: string; technology: string; count: number }
type Link = { origin: string; target: string; kind: string; verification_status: string; count: number }
type Readiness = { candidate_summaries: number | null; reviewed_claims: number | null; vector_chunks: number | null; visible_chunks: number | null }
type OverviewData = { data_status: string; active_available: boolean; updated_at?: string; sources_changed?: boolean;
  source_scope?: 'full' | 'partial' | null; partial_available?: boolean; readiness?: Readiness;
  sources?: Source[]; kinds?: Kind[]; technologies?: Technology[]; declared_technologies?: Declaration[]; links?: Link[] }
type OverviewProps = { project: string; jobId?: string; showSources: () => void;
  showJobs: () => void; discover: (component: string, kind?: string) => void }
type CountEntry = { kind: string; count: number }
type Component = { id: string; kinds: Kind[]; technologies: Technology[]; declarations: Declaration[]; count: number }
type LinkGroup = GraphEdge & { items: Link[]; count: number }

const diagramLinkLimit = 12
const diagramComponentLimit = 7
const chartColors = ['info', 'teal', 'violet', 'warning', 'pink', 'soft']
const percent = new Intl.NumberFormat('tr-TR', { style: 'percent', maximumFractionDigits: 1 })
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
  if (rest > 0) items.push({ name: 'Diğer', kind: '', count: rest })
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
    {!total ? <p className="muted">Görünür {unit} yok.</p> : <div className="overview-chart-body">
      <div className="overview-chart-ring" style={{ background: `conic-gradient(${slices.map(slice => slice.range).join(', ')})` }}>
        <span><strong>{number.format(total)}</strong><small>{unit}</small></span>
      </div>
      <ul className="chart-legend">{slices.map(slice => <li key={slice.kind}>
        <i style={{ background: slice.color }} aria-hidden="true" />
        <span>{slice.name} <b>{number.format(slice.count)}</b></span><small>{percent.format(slice.count / total)}</small>
      </li>)}</ul>
    </div>}
    {rest > 0 && <details className="graph-alternative"><summary>Diğer Türler</summary>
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
    const name = group.items.length === 1 ? relationLabel(group.items[0].kind) : `${number.format(group.items.length)} tür`
    group.label = `${name} · ${number.format(group.count)}`
  }
  return { components: [...components.values()].sort((a, b) => b.count - a.count || a.id.localeCompare(b.id, 'tr')),
    groups: [...groups.values()].sort((a, b) => b.count - a.count) }
}

function ArchitectureMap({ sources, kinds, technologies, declarations, links, discover }: {
  sources: Source[]; kinds: Kind[]; technologies: Technology[]; declarations: Declaration[]; links: Link[]; discover: OverviewProps['discover'];
}) {
  const [selection, select] = useState('')
  const [selectedLink, selectLink] = useState('')
  const { components, groups } = useMemo(() => architecture(sources, kinds, technologies, declarations, links),
    [sources, kinds, technologies, declarations, links])
  const focused = components.find(row => row.id === selection) ?? components[0]
  if (!focused) return <section className="overview-panel" aria-label="Mimari Harita">
    <h2>Mimari Harita</h2><p className="muted">Bu kapsamda görünür bileşen yok.</p>
  </section>

  const touchesFocus = (group: LinkGroup) => group.from === focused.id || group.to === focused.id
  const connected = groups.filter(touchesFocus)
  const nearby = new Set([focused.id, ...connected.flatMap(group => [group.from, group.to]), ...components.map(row => row.id)])
  const visibleIds = new Set([...nearby].slice(0, diagramComponentLimit))
  const nodes = components.filter(row => visibleIds.has(row.id)).map(row => {
    const tech = distribution(row.technologies.filter(item => item.language && item.language !== 'unknown')
      .map(item => ({ kind: item.language, count: item.count }))).slice(0, 3).map(item => item.kind).join(' · ')
    return { id: row.id, label: row.id, field: 'component_id', subtitle: tech || undefined,
      detail: <span className="graph-node-kinds">{row.kinds.slice(0, 2).map(kind => <span key={kind.kind} title={objectLabel(kind.kind)}>
        <Semantic field={kind.kind} label={objectLabel(kind.kind)} /><b>{number.format(kind.count)}</b>
      </span>)}</span> }
  })
  const shown = [...connected, ...groups.filter(group => !touchesFocus(group))]
    .filter(group => visibleIds.has(group.from) && visibleIds.has(group.to)).slice(0, diagramLinkLimit)
  const chosen = groups.find(group => group.id === selectedLink)
  const focus = (id: string) => { select(id); selectLink('') }
  return <section className="overview-panel overview-architecture" aria-label="Mimari Harita">
    <div className="graph-heading"><h2>Mimari Harita</h2>
      {components.length > 1 && <Select aria-label="Bileşeni seç" showSearch value={focused.id} onChange={focus}
        options={components.map(row => ({ value: row.id, label: row.id }))} />}
    </div>
    {groups.length > 0 && <GraphLegend />}
    <GraphCanvas nodes={nodes} edges={shown} focus={focused.id} activeEdge={chosen?.id} onNode={focus}
      onEdge={selectLink} label="Bileşen mimarisi grafiği" variant="architecture" />
    {(components.length > nodes.length || groups.length > shown.length) && <p className="graph-subset muted" role="status">
      {number.format(nodes.length)} / {number.format(components.length)} bileşen · {number.format(shown.length)} / {number.format(groups.length)} bağlantı grubu</p>}
    {chosen ? <div className="graph-selection" aria-live="polite">
      <div className="graph-route"><strong>{chosen.from}</strong><ArrowRight size={16} aria-label="hedefine" /><strong>{chosen.to}</strong>
        <Semantic field={chosen.status} status /></div>
      <ul className="graph-edge-kinds">{chosen.items.map(link => <li key={link.kind}>
        <Semantic field="relation" label={relationLabel(link.kind)} /><b>{number.format(link.count)}</b>
      </li>)}</ul>
    </div> : <div className="graph-selection" aria-live="polite">
      <div className="graph-heading"><h3><Semantic field="component_id" label={focused.id} /></h3>
        <Button onClick={() => discover(focused.id)} icon={<ArrowUpRight size={16} aria-hidden="true" />}>Bilgi Keşfinde Aç</Button></div>
      {focused.technologies.length > 0 && <details className="graph-alternative"><summary>Ayrıştırıcı Ayrıntıları</summary>
        <p className="muted overview-technologies">
          {focused.technologies.map(row => `${row.language || 'Bilinmiyor'} · ${row.parser === 'none' ? 'Ayrıştırıcı yok' : row.parser}`).join(' / ')}</p>
      </details>}
      {focused.declarations.length > 0 && <p className="muted">Manifestte belirtilen teknolojiler · {focused.declarations.map(row => row.technology).join(', ')}</p>}
      {focused.kinds.length > 0 && <details className="graph-alternative"><summary>Nesne Türleri</summary>
        <div className="graph-relation-buttons">{focused.kinds.map(row => <button type="button" key={row.kind}
          onClick={() => discover(focused.id, row.kind)}><Semantic field={row.kind} label={objectLabel(row.kind)} /> <b>{number.format(row.count)}</b></button>)}</div>
      </details>}
    </div>}
    {connected.length > 0 && <details className="graph-alternative">
      <summary>Bağlantı Listesi</summary>
      <ul>{connected.map(group => <li key={group.id}>
        <button type="button" aria-pressed={chosen?.id === group.id} onClick={() => selectLink(group.id)}>
          <span className="graph-route">{group.from}<ArrowRight size={15} aria-label="hedefine" />{group.to}</span>
          <span>{group.label} · <Semantic field={group.status} status /></span>
        </button>
      </li>)}</ul>
    </details>}
  </section>
}

function StructuralCoverage({ sources }: { sources: Source[] }) {
  const known = sources.length > 0 && sources.every(source => typeof source.inspected_count === 'number')
  const inspected = sources.reduce((sum, source) => sum + (source.inspected_count ?? 0), 0)
  const parsed = sources.reduce((sum, source) => sum + source.parsed_files, 0)
  return <section className="overview-panel overview-coverage" aria-label="Kaynak Kapsamı">
    <h2>Kaynak Kapsamı</h2>
    <p className="muted">Ayrıştırılan veya kısmen ayrıştırılan dosyalar / incelenen dosyalar</p>
    {known && inspected > 0 ? <>
      <progress max={inspected} value={parsed} aria-label="Yapısal ayrıştırma kapsamı" />
      <strong>{number.format(parsed)} / {number.format(inspected)} dosya</strong>
    </> : <p>{known ? 'İncelenen dosya yok.' : 'Dosya kapsamı bilinmiyor.'}</p>}
    {sources.length > 0 && <details className="graph-alternative"><summary>Kaynak Ayrıntıları</summary>
      <ul className="coverage-bars">{sources.map(source => <li key={source.source_key}>
        <div><span>{source.component_id} · {sourceKinds[source.kind] ?? source.kind}</span><Semantic field={source.status} status /></div>
        {source.inspected_count != null && source.inspected_count > 0 ? <>
          <progress max={source.inspected_count} value={source.parsed_files} aria-label={`${source.component_id} ayrıştırma kapsamı`} />
          <small>{number.format(source.parsed_files)} / {number.format(source.inspected_count)} dosya</small>
        </> : <small>{source.inspected_count == null ? 'Dosya kapsamı bilinmiyor.' : 'İncelenen dosya yok.'}</small>}
      </li>)}</ul>
    </details>}
  </section>
}

function KnowledgeReadiness({ record, showJobs }: { record: OverviewData; showJobs: () => void }) {
  const readiness = record.readiness
  const modelSummaries = readiness?.candidate_summaries
  const indexed = readiness?.vector_chunks
  const chunks = readiness?.visible_chunks
  return <section className="overview-panel overview-readiness" aria-label="Bilgi Hazırlığı">
    <div className="graph-heading"><h2>Bilgi Hazırlığı</h2><Button type="link" onClick={showJobs}>Derlemeleri Aç</Button></div>
    <dl>
      <div><dt><Semantic field="jobs" label="AI Analizi" /></dt><dd>{modelSummaries == null ? 'Bilinmiyor' : `${number.format(modelSummaries)} aday açıklama`}</dd></div>
      <div><dt><Semantic field="verification_status" label="Bağımsız Doğrulama" /></dt>
        <dd>{readiness?.reviewed_claims == null ? 'Bilinmiyor' : `${number.format(readiness.reviewed_claims)} desteklenen iddia`}</dd></div>
      <div><dt><Semantic field="usage" label="Embedding İndeksi" /></dt><dd>{indexed == null || chunks == null ? 'Bilinmiyor'
        : `${number.format(indexed)} / ${number.format(chunks)} görünür bilgi parçası`}</dd></div>
    </dl>
  </section>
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
  if (error) return <Alert title={error} type="error" role="alert" />
  if (!record) return <Spin aria-label="Paket özeti yükleniyor" />
  if (record.data_status === 'empty') return <section className="overview-panel" aria-label="Bilgi Paketi">
    <Empty description={jobId ? 'Bu iş için incelenebilir bir bilgi paketi bulunamadı.' : record.partial_available
      ? 'Tam proje paketi henüz hazır değil. Kısmi tarama sonuçlarını Derlemeler ekranından açabilirsiniz.'
      : 'Proje için incelenebilir bir bilgi paketi henüz hazır değil.'}>
      <div className="overview-actions"><Button onClick={showSources}>Kaynakları Aç</Button>
        <Button type="primary" onClick={showJobs}>Derlemeleri Aç</Button></div>
    </Empty>
  </section>

  const { sources = [], kinds = [], technologies = [], declared_technologies: declarations = [], links = [] } = record
  const objectCount = kinds.reduce((sum, row) => sum + row.count, 0)
  const linkCount = links.reduce((sum, row) => sum + row.count, 0)
  const status = record.data_status === 'candidate' ? 'CANDIDATE' : record.data_status === 'active' ? 'ACTIVATED' : 'UNKNOWN'
  const statusLabel = record.data_status === 'candidate' ? 'Aday Paket' : record.data_status === 'active' ? 'Etkin Paket' : 'Paket Durumu Bilinmiyor'
  return <div className="project-overview">
    <section className="overview-panel overview-summary" aria-label="Paket toplamları">
      <div className="overview-summary-status"><Semantic field={status} label={statusLabel} status />
        {record.source_scope === 'partial' && <Semantic field="PARTIAL" label="Kısmi Kaynak Kapsamı" status />}
        {record.updated_at && <time dateTime={record.updated_at}>{formatDateTime(record.updated_at)}</time>}
        {record.data_status === 'candidate' && record.active_available && <small>Etkin paket de mevcut</small>}
      </div>
      <dl><div><dt><Semantic field="catalog" label="Nesneler" /></dt><dd>{number.format(objectCount)}</dd></div>
        <div><dt><Semantic field="relation" label="İlişkiler" /></dt><dd>{number.format(linkCount)}</dd></div>
        <div><dt><Semantic field="sources" /></dt><dd>{number.format(sources.length)}</dd></div></dl>
    </section>
    {record.sources_changed && <Alert type="warning" role="status" title="Paket güncel değil. Son derlemeden sonra kaynak tanımları değişti." />}
    {record.source_scope === 'partial' && <Alert type="warning" role="status" title="Bu görünüm yalnız bu işte taranan kaynakları kapsar." />}
    <div className="overview-main-grid">
      <ArchitectureMap sources={sources} kinds={kinds} technologies={technologies} declarations={declarations} links={links} discover={discover} />
      <aside className="overview-panel overview-distributions" aria-label="Paket Dağılımları">
        <Donut title="İlişki Dağılımı" rows={links} label={relationLabel} unit="ilişki" />
        <Donut title="Nesne Türü Dağılımı" rows={kinds} label={objectLabel} unit="nesne" />
      </aside>
      <StructuralCoverage sources={sources} />
      <KnowledgeReadiness record={record} showJobs={showJobs} />
    </div>
  </div>
}
