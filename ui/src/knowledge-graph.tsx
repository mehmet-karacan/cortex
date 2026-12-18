import { text, displayMessage } from './i18n'
import { Alert, Button, Modal, Spin } from 'antd'
import { ArrowRight, ChevronLeft, ChevronRight } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, queryPath } from './api'
import { GraphCanvas, GraphLegend, countFormat, isDrawableStatus, objectField, objectLabel, relationLabel } from './graph'
import type { GraphEdge } from './graph'
import { Semantic } from './semantic'

export type KnowledgeNode = { id: string; label: string; kind: string }
export type KnowledgeRelation = {
  id: string; origin: string; target: string; origin_id: string; target_id: string; kind: string;
  verification_status: string; evidence_ids?: string[];
}
type Evidence = { evidence_id: string; relative_path: string; excerpt: string; line_start?: number; line_end?: number; pdf_page?: number
  json_pointer?: string; xml_class?: string; xml_field?: string; kind?: string; verification_status?: string }
type RelationGroup = GraphEdge & { items: KnowledgeRelation[] }

export function proofLocation(row: { relative_path?: unknown; line_start?: unknown; line_end?: unknown; pdf_page?: unknown
  json_pointer?: unknown; xml_class?: unknown; xml_field?: unknown }) {
  if (typeof row.pdf_page === 'number') return text("cortex.knowledgegraph.valuePageValue", { p1: row.relative_path, p2: row.pdf_page })
  if (typeof row.json_pointer === 'string') return text("cortex.knowledgegraph.valueJsonLocationValue", { p1: row.relative_path, p2: row.json_pointer })
  if (typeof row.xml_class === 'string') return text("cortex.knowledgegraph.valueXmlValuevalue", { p1: row.relative_path, p2: row.xml_class, p3: typeof row.xml_field === 'string' ? ' / ' + row.xml_field : '' })
  if (typeof row.line_start !== 'number') return String(row.relative_path)
  const end = typeof row.line_end === 'number' && row.line_end > row.line_start ? `–${row.line_end}` : ''
  return text("cortex.knowledgegraph.valueLineValuevalue", { p1: row.relative_path, p2: row.line_start, p3: end })
}

function groupRelations(relations: KnowledgeRelation[]) {
  const groups = new Map<string, RelationGroup>()
  for (const row of relations) {
    if (!isDrawableStatus(row.verification_status) || !row.origin_id || !row.target_id) continue
    const id = JSON.stringify([row.origin_id, row.target_id, row.verification_status])
    const group = groups.get(id)
    if (group) {
      group.items.push(row)
      group.label = text("cortex.knowledgegraph.valueRelationships", { p1: countFormat.format(group.items.length) })
    } else {
      groups.set(id, { id, from: row.origin_id, to: row.target_id, status: row.verification_status,
        label: relationLabel(row.kind), items: [row] })
    }
  }
  return [...groups.values()]
}

export function SourceEvidence({ project, jobId, proofIds, title }: {
  project: string; jobId?: string; proofIds: string[]; title: string;
}) {
  const [open, setOpen] = useState(false)
  const [index, select] = useState(0)
  const [result, setResult] = useState<{ proofs?: Evidence[]; error?: string }>()
  const ids = proofIds.slice(0, 8).join(',')
  useEffect(() => {
    if (!open || !ids) return
    const controller = new AbortController()
    api<{ items: Evidence[] }>(queryPath('/catalog/evidence', { project_id: project, ids, ...(jobId ? { job_id: jobId } : {}) }),
      { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setResult({ proofs: value.items }) })
      .catch((error: Error) => { if (!controller.signal.aborted) setResult({ error: error.message }) })
    return () => controller.abort()
  }, [project, jobId, ids, open])
  const proofs = result?.proofs ?? []
  const proof = proofs[index]
  const label = (item: Evidence) => item.kind === 'Oracle DDL Tanımı'
    ? item.kind + ' · ' + proofLocation(item) : proofLocation(item)
  if (!ids) return <p className="muted">{text("cortex.knowledgegraph.noViewableSourceEvidence")}</p>
  return <>
    <Button onClick={() => { setResult(undefined); select(0); setOpen(true) }}>
      <Semantic field="evidence" label={title} />
    </Button>
    <Modal open={open} onCancel={() => setOpen(false)} title={title} width={860} footer={null}>
      {result?.error && <Alert type="error" title={displayMessage(result.error)} role="alert" />}
      {!result && <Spin aria-label={text("cortex.knowledgegraph.loadingSourceEvidence")} />}
      {result?.proofs?.length === 0 && <p className="muted">{text("cortex.knowledgegraph.noViewableSourceEvidence")}</p>}
      {proof && <div className="evidence-browser">
        <ul aria-label={text("cortex.knowledgegraph.evidenceLocations")}>{proofs.map((item, position) => <li key={item.evidence_id}>
          <Button aria-pressed={position === index} onClick={() => select(position)}>{label(item)}</Button>
        </li>)}</ul>
        <section aria-label={text("cortex.knowledgegraph.selectedEvidence")}>
          <h3><Semantic field="evidence" label={label(proof)} /></h3>
          {proof.kind && <p>{proof.kind}</p>}
          {proof.verification_status && <Semantic field={proof.verification_status} status />}
          <pre tabIndex={0}>{proof.excerpt}</pre>
        </section>
        <div className="graph-pager">
          <Button icon={<ChevronLeft size={16} />} aria-label={text("cortex.knowledgegraph.previousEvidence")} disabled={index === 0} onClick={() => select(index - 1)} />
          <span role="status">{index + 1} / {proofs.length}</span>
          <Button icon={<ChevronRight size={16} />} aria-label={text("cortex.knowledgegraph.nextEvidence")} disabled={index + 1 === proofs.length}
            onClick={() => select(index + 1)} />
        </div>
      </div>}
    </Modal>
  </>
}

const edgesPerPage = 6

export function KnowledgeGraph({ project, jobId, focus, nodes, relations, partial, initialRelation }: {
  project: string; jobId?: string; focus: KnowledgeNode; nodes?: KnowledgeNode[]; relations?: KnowledgeRelation[]; partial?: boolean; initialRelation?: string;
}) {
  if (!relations) return <Spin aria-label={text("cortex.knowledgegraph.loadingRelationshipGraph")} />
  return <KnowledgeView key={JSON.stringify([project, jobId, focus.id, relations.map(row => row.id)])}
    project={project} jobId={jobId} focus={focus} nodes={nodes ?? []} relations={relations} partial={partial} initialRelation={initialRelation} />
}

function KnowledgeView({ project, jobId, focus, nodes, relations, partial, initialRelation }: {
  project: string; jobId?: string; focus: KnowledgeNode; nodes: KnowledgeNode[]; relations: KnowledgeRelation[]; partial?: boolean; initialRelation?: string;
}) {
  const [page, setPage] = useState(0)
  const [selectedNode, selectNode] = useState(focus.id)
  const [selectedGroup, selectGroup] = useState<string | undefined>(() => {
    const link = relations.find(row => row.id === initialRelation)
    return link ? JSON.stringify([link.origin_id, link.target_id, link.verification_status]) : undefined
  })
  const [selectedRelation, selectRelation] = useState<string | undefined>(initialRelation)
  const known = new Map(nodes.map(node => [node.id, node]))
  known.set(focus.id, focus)
  for (const relation of relations) {
    if (!known.has(relation.origin_id)) known.set(relation.origin_id, { id: relation.origin_id, label: relation.origin, kind: 'catalog' })
    if (!known.has(relation.target_id)) known.set(relation.target_id, { id: relation.target_id, label: relation.target, kind: 'catalog' })
  }
  const groups = groupRelations(relations)
  const pageCount = Math.ceil(groups.length / edgesPerPage)
  const visible = groups.slice(page * edgesPerPage, (page + 1) * edgesPerPage)
  const nodeIds = [...new Set([focus.id, ...visible.flatMap(group => [group.from, group.to])])]
  const graphNodes = nodeIds.map(id => {
    const node = known.get(id)!
    return { id, label: node.label, field: objectField(node.kind), subtitle: node.kind === 'catalog' ? undefined : objectLabel(node.kind) }
  })
  const group = visible.find(item => item.id === selectedGroup)
  const relation = group?.items.find(item => item.id === selectedRelation) ?? group?.items[0]
  const node = known.get(selectedNode) ?? focus
  const openGroup = (id: string) => { selectGroup(id); selectRelation(undefined) }
  const openNode = (id: string) => { selectNode(id); selectGroup(undefined) }
  const changePage = (next: number) => { setPage(next); selectGroup(undefined); selectNode(focus.id) }

  return <div className="knowledge-graph">
    {groups.length > 0 && <GraphLegend />}
    <GraphCanvas nodes={graphNodes} edges={visible} focus={focus.id} activeNode={group ? undefined : node.id} activeEdge={group?.id}
      onNode={openNode} onEdge={openGroup} label={text("cortex.knowledgegraph.dependencyAndDataFlowGraph")} variant="knowledge" />
    {pageCount > 1 && <div className="graph-pager">
      <Button icon={<ChevronLeft size={16} />} aria-label={text("cortex.knowledgegraph.previousConnections")} disabled={page === 0} onClick={() => changePage(page - 1)} />
      <span role="status">{page + 1} / {pageCount}</span>
      <Button icon={<ChevronRight size={16} />} aria-label={text("cortex.knowledgegraph.nextConnections")} disabled={page + 1 === pageCount} onClick={() => changePage(page + 1)} />
    </div>}
    {partial && <p className="muted">{text("cortex.knowledgegraph.theGraphShowsUpTo25RelationshipsReturnedBy")}</p>}
    {!groups.length && <p className="muted">{text("cortex.knowledgegraph.noVisibleRelationshipsForThisSelection")}</p>}
    {relation && group && <section className="graph-selection" aria-label={text("cortex.knowledgegraph.selectedRelationship")}>
      <div className="graph-route"><strong>{relation.origin}</strong><ArrowRight size={16} aria-label="hedefine" /><strong>{relation.target}</strong></div>
      <Semantic field={group.status} status />
      {group.items.length > 1 ? <div className="graph-relation-buttons" aria-label={text("cortex.knowledgegraph.relationshipTypes")}>
        {group.items.map(item => <button type="button" key={item.id} aria-pressed={item.id === relation.id}
          onClick={() => selectRelation(item.id)}>{relationLabel(item.kind)}</button>)}
      </div> : <p><Semantic field="relation" label={relationLabel(relation.kind)} /></p>}
      <SourceEvidence key={JSON.stringify([relation.id, relation.evidence_ids])} project={project} jobId={jobId}
        proofIds={relation.evidence_ids ?? []} title={text("cortex.knowledgegraph.relationshipSourceEvidence")} />
    </section>}
    {!group && node.id !== focus.id && <div className="graph-selection" aria-live="polite">
      <Semantic field={objectField(node.kind)} label={node.label} />
      {node.kind !== 'catalog' && <span className="muted">{objectLabel(node.kind)}</span>}
    </div>}
    {visible.length > 0 && <details className="graph-alternative">
      <summary>{text("cortex.knowledgegraph.connectionList")}</summary>
      <ul>{visible.map(item => <li key={item.id}>
        <button type="button" aria-pressed={group?.id === item.id} onClick={() => openGroup(item.id)}>
          <span className="graph-route">{known.get(item.from)?.label}<ArrowRight size={15} aria-label="hedefine" />{known.get(item.to)?.label}</span>
          <span>{item.label} · <Semantic field={item.status} status /></span>
        </button>
      </li>)}</ul>
    </details>}
  </div>
}
