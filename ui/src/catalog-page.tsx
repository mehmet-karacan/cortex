import { text, locale, displayMessage } from './i18n'
import { Alert, Button, Empty, Input, Select, Space, Spin } from 'antd'
import { Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, queryPath } from './api'
import { objectField, objectLabel } from './graph'
import type { Row } from './grid'
import { KnowledgeGraph, SourceEvidence, type KnowledgeNode, type KnowledgeRelation } from './knowledge-graph'
import { Semantic } from './semantic'
import { useList } from './use-list'

type Inventory = { kinds?: { kind: string; component_id: string }[]; component_labels?: Record<string, string> }
type Relations = { items: KnowledgeRelation[]; nodes?: KnowledgeNode[]; partial: boolean }
const categories = [
  { key: 'database', get label() { return text("cortex.fields.database") }, pattern: /^(table|column|schema|package|routine|view|sequence|constraint|index|trigger|synonym|database)$/ },
  { key: 'application', get label() { return text("cortex.catalogpage.application") }, pattern: /^(backend_|frontend_|endpoint|api|service)/ },
  { key: 'odi', get label() { return text("cortex.fields.odi") }, pattern: /^odi_/ },
  { key: 'rules', get label() { return text("cortex.catalogpage.businessRules") }, pattern: /rule|transformation/ },
  { key: 'document', get label() { return text("cortex.fields.document") }, pattern: /^(document|report|jrxml)/ },
]

export function CatalogPage({ project, jobId, initialComponent, initialKind, initialEntity, initialRelation, initialQuery = '', fullContext }: {
  project: string; jobId: string; initialComponent: string; initialKind: string; initialEntity: string; initialRelation: string; initialQuery?: string; fullContext: () => void
}) {
  const [inventory, setInventory] = useState<Inventory>()
  const [filterError, setFilterError] = useState('')
  const [query, setQuery] = useState(initialQuery || initialEntity)
  const [draft, setDraft] = useState<string | undefined>(initialQuery || undefined)
  const [component, setComponent] = useState(initialComponent)
  const [kind, setKind] = useState(initialKind)
  const [selection, setSelection] = useState<string>()
  const context = { project_id: project, ...(jobId ? { job_id: jobId } : {}) }
  useEffect(() => {
    const controller = new AbortController()
    api<Inventory>(queryPath('/catalog/overview', { project_id: project, ...(jobId ? { job_id: jobId } : {}) }),
      { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setInventory(value) })
      .catch((reason: Error) => { if (!controller.signal.aborted) setFilterError(reason.message) })
    return () => controller.abort()
  }, [project, jobId])
  const known = [...new Set(inventory?.kinds?.filter(item => !component || item.component_id === component)
    .map(item => item.kind) ?? [])].sort()
  const group = categories.find(item => 'group:' + item.key === kind)
  const kindFilter = group ? known.filter(name => group.pattern.test(name)).join(',') : kind
  const records = useList(group && !kindFilter ? undefined :
    queryPath('/catalog', { ...context, query, component, kind: kindFilter }), 0)
  const items = records.data?.items ?? []
  const linked = query === initialEntity && initialEntity ? items.find(item => item.entity_id === initialEntity) : undefined
  const selected = items.find(item => item.entity_id === selection) ?? linked ?? items[0]
  const draftValue = draft ?? (linked ? String(linked.qualified_name) : '')
  const components = [...new Set(inventory?.kinds?.map(item => item.component_id) ?? (component ? [component] : []))].sort()
  return <>
    <section className="filters" aria-label={text("cortex.catalogpage.searchAndFilters")}>
      <form onSubmit={event => { event.preventDefault(); setDraft(draftValue); setQuery(draftValue.trim()); setSelection(undefined) }}>
        <Input aria-label={text("cortex.catalogpage.searchText")} prefix={<Search size={17} />} value={draftValue}
          placeholder={text("cortex.catalogpage.objectNameOrTerm")} allowClear onChange={event => setDraft(event.target.value)} />
        <Select aria-label={text("cortex.catalogpage.objectType")} value={kind} onChange={value => { setKind(value); setSelection(undefined) }}
          options={[{ value: '', label: text("cortex.catalogpage.allTypes") }, ...categories.filter(item => known.some(name => item.pattern.test(name)))
            .map(item => ({ value: 'group:' + item.key, label: item.label })), ...known.map(name => ({ value: name, label: objectLabel(name) }))]} />
        <Select aria-label={text("cortex.catalogpage.sourceComponent")} value={component} onChange={value => { setComponent(value); setSelection(undefined) }}
          options={[{ value: '', label: text("cortex.catalogpage.allComponents") }, ...components.map(name => ({ value: name, label: inventory?.component_labels?.[name] ?? name }))]} />
        <Button type="primary" htmlType="submit">{text("cortex.catalogpage.search")}</Button>
      </form>
    </section>
    {(records.error || filterError) && <Alert type="error" title={displayMessage(records.error || filterError)} role="alert" />}
    {jobId && <Alert type="info" title={records.data?.source_scope === 'partial' ? text("cortex.catalogpage.selectedPartialScan") : text("cortex.catalogpage.selectedScanResult")}
      description={records.data?.source_scope === 'partial' ? text("cortex.catalogpage.showingOnlySourcesCoveredByThisScanJob") : undefined}
      action={<Button onClick={fullContext}>{text("cortex.catalogpage.fullProjectContext")}</Button>} />}
    {records.data?.sources_changed && <Alert type="warning" title={text("cortex.catalogpage.sourcesChangedANewBuildIsRequired")} />}
    {records.data?.available === false && <Alert type="warning" title={text("cortex.catalogpage.noReviewableKnowledgePackageWasFound")} />}
    <div className="catalog-layout">
      <section className="overview-panel catalog-results" aria-label={text("search.results")} aria-busy={records.loading}>
        <div className="overview-heading"><h2>{text("cortex.catalogpage.results")}</h2><span role="status">{items.length.toLocaleString(locale())}{' ' + text("cortex.catalogpage.resultsShown")}</span></div>
        <ul>{items.map(row => <li key={String(row.entity_id)}>
          <button type="button" aria-pressed={row === selected} onClick={() => setSelection(String(row.entity_id))}>
            <Semantic field={objectField(String(row.kind))} label={String(row.qualified_name ?? row.display_name)} />
            <small>{objectLabel(String(row.kind))} · {String(row.component_label ?? row.component_id ?? text("common.unknown"))}</small>
          </button>
        </li>)}</ul>
        {records.data?.next_cursor && <Button loading={records.loading} onClick={records.more}>{text("cortex.catalogpage.moreResults")}</Button>}
        {records.data?.partial && !records.data.next_cursor && <p className="muted">{text("cortex.catalogpage.refineTheSearchToAccessOtherResults")}</p>}
        {!items.length && !records.loading && !records.error && !filterError && (!group || inventory) &&
          <Empty description={text("cortex.catalogpage.noVisibleResultsFound")} />}
        {group && !inventory && !filterError && <Spin aria-label={text("cortex.catalogpage.loadingObjectTypes")} />}
      </section>
      {selected && <ObjectDetail key={String(selected.entity_id)} row={selected} project={project} jobId={jobId}
        initialRelation={selected === linked ? initialRelation : ''} />}
    </div>
  </>
}

function ObjectDetail({ row, project, jobId, initialRelation }: { row: Row; project: string; jobId: string; initialRelation: string }) {
  const [relations, setRelations] = useState<Relations>()
  const [error, setError] = useState('')
  const [direction, setDirection] = useState('both')
  const [depth, setDepth] = useState('1')
  const entity = String(row.entity_id)
  const proofIds = Array.isArray(row.evidence_ids) ? row.evidence_ids.map(String) : []
  useEffect(() => {
    const controller = new AbortController()
    setRelations(undefined)
    setError('')
    api<Relations>(queryPath('/catalog/relations', { project_id: project, entity_id: entity, direction, depth,
      ...(jobId ? { job_id: jobId } : {}), ...(initialRelation ? { relation_id: initialRelation } : {}) }), { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setRelations(value) })
      .catch(reason => { if (!controller.signal.aborted) setError((reason as Error).message) })
    return () => controller.abort()
  }, [project, jobId, entity, direction, depth, initialRelation])
  return <article className="overview-panel catalog-detail" aria-label={text("cortex.catalogpage.selectedObject")}>
    <header><h2><Semantic field={objectField(String(row.kind))} label={String(row.qualified_name)} /></h2>
      <Space wrap><span>{objectLabel(String(row.kind))}</span><span>{String(row.component_label ?? row.component_id ?? text("common.unknown"))}</span>
        <Semantic field={String(row.verification_status)} status /></Space></header>
    <dl className="catalog-summary">
      <div><dt><Semantic field="relation" label={text("cortex.catalogpage.visibleRelationship")} /></dt><dd>{relations?.items.length ?? '–'}</dd></div>
      <div><dt><Semantic field="business_rule" label={text("cortex.catalogpage.visibleRelatedBusinessRule")} /></dt>
        <dd>{relations?.nodes?.filter(node => node.id !== entity && node.kind === 'business_rule').length ?? '–'}</dd></div>
      {proofIds.length > 0 && <div><dt><Semantic field="evidence" label={text("cortex.catalogpage.selectableObjectEvidence")} /></dt><dd>{proofIds.length}</dd></div>}
    </dl>
    {typeof row.candidate_summary === 'string' && <details className="graph-alternative">
      <summary>{text("cortex.catalogpage.candidateModelExplanation")}</summary><p>{row.candidate_summary}</p>
    </details>}
    <section aria-label={depth === '1' ? text("cortex.catalogpage.directRelationships") : text("cortex.catalogpage.indirectRelationships")}>
      <div className="overview-heading">
        <h3>{depth === '1' ? text("cortex.catalogpage.directRelationships2") : text("cortex.catalogpage.relationshipsAndLineage")}</h3>
        <Space wrap><Select aria-label={text("cortex.catalogpage.relationshipDirection")} value={direction} onChange={setDirection} options={[
          { value: 'both', label: text("cortex.catalogpage.bothDirections") }, { value: 'incoming', label: text("cortex.catalogpage.incoming") }, { value: 'outgoing', label: text("cortex.catalogpage.outgoing") },
        ]} /><Select aria-label={text("cortex.catalogpage.relationshipDepth")} value={depth} onChange={setDepth}
          options={['1', '2', '3'].map(value => ({ value, label: value + " " + text("cortex.catalogpage.step") }))} /></Space>
      </div>
      {error ? <Alert type="error" title={displayMessage(error)} /> : <KnowledgeGraph project={project} jobId={jobId || undefined}
        focus={{ id: entity, label: String(row.qualified_name), kind: String(row.kind) }}
        relations={relations?.items} nodes={relations?.nodes} partial={relations?.partial} initialRelation={initialRelation} />}
    </section>
    {proofIds.length > 0 ? <SourceEvidence project={project} jobId={jobId} proofIds={proofIds}
      title={text("cortex.catalogpage.sourceEvidence")} /> : <p className="muted">{text("cortex.catalogpage.noViewableObjectEvidence")}</p>}
  </article>
}
