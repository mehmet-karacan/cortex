import { text, numberFormatter } from './i18n'
import { ChevronRight } from 'lucide-react'
import { useId, useLayoutEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { fields, Semantic, statuses } from './semantic'
import './graphs.css'

export const countFormat = numberFormatter()
const relationLabels: Record<string, string> = {
  get contains() { return text("cortex.graph.contains") }, get declares() { return text("cortex.graph.defines") }, get depends_on() { return text("cortex.graph.dependsOn") }, get reads() { return text("cortex.graph.reads") }, get writes() { return text("cortex.graph.writes") },
  get routes_to() { return text("cortex.graph.routesTo") }, get calls() { return text("cortex.graph.calls") }, get maps() { return text("cortex.graph.maps") }, get consumes_api() { return text("cortex.graph.usesApi") },
  get joins() { return text("cortex.graph.joins") }, get transforms() { return text("cortex.graph.transforms") }, get implements() { return text("cortex.graph.implements") }, get imports_type() { return text("cortex.graph.importsType") },
  get transforms_to() { return text("cortex.graph.transforms") }, get maps_to() { return text("cortex.graph.maps") }, get joins_column() { return text("cortex.graph.joinsColumn") },
  get filters_column() { return text("cortex.graph.filtersByColumn") }, get reads_column() { return text("cortex.graph.readsColumn") }, get writes_column() { return text("cortex.graph.writesToColumn") },
  get indexes_column() { return text("cortex.graph.indexesColumn") }, get logs_column() { return text("cortex.graph.logsColumn") },
  get reads_physical() { return text("cortex.graph.readsPhysicalSource") }, get writes_physical() { return text("cortex.graph.writesToPhysicalSource") }, get stages_in() { return text("cortex.graph.stagesInIntermediateSchema") },
  get used_in_condition() { return text("cortex.graph.usedInCondition") }, get uses_condition() { return text("cortex.graph.usesCondition") }, get uses_expression() { return text("cortex.graph.usesExpression") },
}
export const relationLabel = (kind: string) => relationLabels[kind] ?? kind.replaceAll('_', ' ')
export const objectField = (kind: string) => kind === 'view' ? 'database_view' : kind
export const objectLabel = (kind: string) => fields[objectField(kind)]?.label ?? kind.replaceAll('_', ' ')

export type GraphNode = { id: string; label: string; field: string; subtitle?: string; detail?: ReactNode }
export type GraphEdge = { id: string; from: string; to: string; status: 'VERIFIED' | 'CANDIDATE'; label: string }
type Box = { x: number; y: number; width: number; height: number }

export function isDrawableStatus(status: string): status is GraphEdge['status'] {
  return status === 'VERIFIED' || status === 'CANDIDATE'
}

export function graphColumns(nodeIds: string[], edges: GraphEdge[], focus: string) {
  const left: string[] = [], right: string[] = []
  for (const id of nodeIds) {
    if (id === focus) continue
    const incoming = edges.some(edge => edge.from === id && edge.to === focus)
    const outgoing = edges.some(edge => edge.from === focus && edge.to === id)
    const column = incoming === outgoing ? (left.length <= right.length ? left : right) : (incoming ? left : right)
    column.push(id)
  }
  return [left, [focus], right].filter(column => column.length)
}

function geometry(from: Box, to: Box, offset: number) {
  if (from === to) {
    const x = from.x + Math.sign(offset) * Math.min(from.width * .3, 43), y = from.y - from.height / 2
    const reach = 32 + Math.abs(offset) * .6
    return { d: `M ${x - 19} ${y} C ${x - 44} ${y - reach} ${x + 44} ${y - reach} ${x + 19} ${y - 3}`,
      x: x + Math.sign(offset) * 10, y: y - reach * .76 }
  }
  if (from.x === to.x) {
    const down = Math.sign(to.y - from.y)
    const x1 = from.x + from.width / 2, y1 = from.y + down * from.height * .24
    const x2 = to.x + to.width / 2 + 3, y2 = to.y - down * to.height * .24
    const side = Math.max(x1, x2) + 30 + offset * .35
    return { d: `M ${x1} ${y1} C ${side} ${y1} ${side} ${y2} ${x2} ${y2}`,
      x: side - 4, y: (y1 + y2) / 2 }
  }
  const forward = Math.sign(to.x - from.x)
  const x1 = from.x + forward * from.width / 2, x2 = to.x - forward * (to.width / 2 + 3)
  const lane = (x2 - x1) * .45
  const y1 = from.y + offset * .28, y2 = to.y + offset * .28
  return { d: `M ${x1} ${y1} C ${x1 + lane} ${y1 + offset} ${x2 - lane} ${y2 + offset} ${x2} ${y2}`,
    x: (x1 + x2) / 2, y: (y1 + y2) / 2 + offset * .75 }
}

export function GraphCanvas({ nodes, edges, focus, activeNode = focus, activeEdge, onNode, onEdge, label, variant }: {
  nodes: GraphNode[]; edges: GraphEdge[]; focus: string; activeNode?: string; activeEdge?: string; onNode: (id: string) => void;
  onEdge: (id: string) => void; label: string; variant: 'architecture' | 'knowledge';
}) {
  const marker = useId()
  const scroll = useRef<HTMLDivElement>(null)
  const [available, setAvailable] = useState(0)
  const columns = graphColumns(nodes.map(node => node.id), edges, focus)
  const nodeHeight = variant === 'architecture' ? 102 : 58
  const rowHeight = variant === 'architecture' ? 150 : 94
  const minWidth = columns.length === 1 ? 236 : columns.length * 210
  const width = Math.max(minWidth, available)
  const columnWidth = width / columns.length
  const nodeWidth = Math.min(variant === 'architecture' ? 184 : 158, columnWidth - 58)
  const height = Math.max(variant === 'architecture' ? 254 : 190, Math.max(...columns.map(column => column.length)) * rowHeight + 38)
  const byId = new Map(nodes.map(node => [node.id, node]))
  const boxes = new Map<string, Box>()
  columns.forEach((column, index) => column.forEach((id, row) => {
    boxes.set(id, { width: nodeWidth, height: nodeHeight,
      x: (index + .5) * columnWidth, y: (height - (column.length - 1) * rowHeight) / 2 + row * rowHeight })
  }))
  const focusX = boxes.get(focus)?.x ?? width / 2
  useLayoutEffect(() => {
    const element = scroll.current
    if (!element) return
    const observer = new ResizeObserver(() => setAvailable(element.clientWidth))
    observer.observe(element)
    setAvailable(element.clientWidth)
    return () => observer.disconnect()
  }, [])
  useLayoutEffect(() => {
    if (scroll.current) scroll.current.scrollLeft = focusX - available / 2
  }, [focus, focusX, available])

  const pairs = new Map<string, GraphEdge[]>()
  for (const edge of edges) {
    if (!boxes.has(edge.from) || !boxes.has(edge.to)) continue
    const pair = JSON.stringify([edge.from, edge.to].sort())
    const group = pairs.get(pair) ?? []
    group.push(edge)
    pairs.set(pair, group)
  }
  const drawn = [...pairs.values()].flatMap(group => group.map((edge, index) => ({ ...edge,
    ...geometry(boxes.get(edge.from)!, boxes.get(edge.to)!, (index - (group.length - 1) / 2) * 27),
  })))

  return <div className="graph-viewport" ref={scroll} tabIndex={0} role="group" aria-label={label}>
    <div className="graph-board" style={{ width, height }} data-graph={variant}>
      <svg aria-hidden="true" width={width} height={height} className="graph-connections">
        <defs>{(['VERIFIED', 'CANDIDATE'] as const).map(status => <marker key={status} id={`${marker}-${status}`}
          viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
          <path className="graph-arrow" data-state={status} d="M 0 0 L 10 5 L 0 10 z" />
        </marker>)}</defs>
        {drawn.map(edge => <g key={edge.id} data-edge-state={edge.status}>
          <path d={edge.d} className="graph-line" data-state={edge.status} data-selected={activeEdge === edge.id}
            markerEnd={`url(#${marker}-${edge.status})`} />
          <path d={edge.d} className="graph-line-hit" onClick={() => onEdge(edge.id)} />
        </g>)}
      </svg>
      {[...boxes].map(([id, box]) => {
        const node = byId.get(id)!
        const accessibleName = [node.label, node.subtitle].filter(Boolean).join(' · ')
        return <button type="button" key={id} className="graph-node" aria-pressed={id === activeNode} title={accessibleName}
          aria-label={accessibleName} onClick={() => onNode(id)} style={{ left: box.x, top: box.y, width: box.width, height: box.height }}>
          <span className="graph-node-title"><Semantic field={node.field} label={node.label} /></span>
          {node.subtitle && <span className="graph-node-subtitle">{node.subtitle}</span>}
          {node.detail}
        </button>
      })}
      {drawn.map(edge => <button type="button" key={edge.id} className="graph-edge-control" data-state={edge.status}
        aria-pressed={edge.id === activeEdge} style={{ left: edge.x, top: edge.y }} onClick={() => onEdge(edge.id)}
        aria-label={`${byId.get(edge.from)?.label} → ${byId.get(edge.to)?.label} · ${edge.label} · ${statuses[edge.status].label}`}>
        {edge.label}<ChevronRight size={13} aria-hidden="true" />
      </button>)}
    </div>
  </div>
}

export function GraphLegend() {
  return <ul className="graph-legend" aria-label={text("cortex.graph.relationshipStatuses")}>
    {(['VERIFIED', 'CANDIDATE'] as const).map(status => <li key={status}>
      <span className="graph-legend-line" data-state={status} aria-hidden="true" /><Semantic field={status} status />
    </li>)}
  </ul>
}
