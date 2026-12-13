import { Alert, Button, Empty, Input, Select, Space } from 'antd'
import { Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, queryPath, type Listing } from './api'
import { objectLabel } from './graph'
import type { Row } from './grid'
import { KnowledgeGraph, proofLocation, type KnowledgeNode, type KnowledgeRelation } from './knowledge-graph'
import { Semantic } from './semantic'
import { useList } from './use-list'

type Inventory = { kinds?: { kind: string; component_id: string }[] }
type Relations = { items: KnowledgeRelation[]; nodes?: KnowledgeNode[]; partial: boolean }
const categories = [
  { key: 'database', label: 'Veritabanı', pattern: /^(table|column|schema|package|routine|view|sequence|constraint|index|trigger|synonym|database)$/ },
  { key: 'application', label: 'Uygulama', pattern: /^(backend_|frontend_|endpoint|api|service)/ },
  { key: 'odi', label: 'ODI', pattern: /^odi_/ },
  { key: 'rules', label: 'İş Kuralları', pattern: /rule|transformation/ },
  { key: 'document', label: 'Belge', pattern: /^(document|report|jrxml)/ },
]

export function CatalogPage({ project, jobId, initialComponent, initialKind, initialEntity, fullContext }: {
  project: string; jobId: string; initialComponent: string; initialKind: string; initialEntity: string; fullContext: () => void
}) {
  const [inventory, setInventory] = useState<Inventory>()
  const [query, setQuery] = useState(initialEntity)
  const [draft, setDraft] = useState('')
  const [component, setComponent] = useState(initialComponent)
  const [kind, setKind] = useState(initialKind)
  const [selection, setSelection] = useState<string>()
  const context = { project_id: project, ...(jobId ? { job_id: jobId } : {}) }
  useEffect(() => {
    const controller = new AbortController()
    api<Inventory>(queryPath('/catalog/overview', { project_id: project, ...(jobId ? { job_id: jobId } : {}) }),
      { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setInventory(value) })
      .catch(() => {})
    return () => controller.abort()
  }, [project, jobId])
  const known = [...new Set(inventory?.kinds?.map(item => item.kind) ?? [])].sort()
  const kinds = categories.find(item => 'group:' + item.key === kind)?.pattern
  const kindFilter = kinds ? known.filter(name => kinds.test(name)).slice(0, 32).join(',') : kind
  const records = useList(queryPath('/catalog', { ...context, query, component, kind: kindFilter }), 0)
  const items = records.data?.items ?? []
  const selected = items.find(item => item.entity_id === selection) ?? items[0]
  const components = [...new Set(inventory?.kinds?.map(item => item.component_id) ?? (component ? [component] : []))].sort()
  return <>
    <header className="page-title"><h1><Semantic field="catalog" /></h1></header>
    <section className="filters" aria-label="Arama ve Filtreler">
      <form onSubmit={event => { event.preventDefault(); setQuery(draft.trim()); setSelection(undefined) }}>
        <Input aria-label="Arama Metni" prefix={<Search size={17} />} value={draft}
          placeholder="Nesne adı veya terim" allowClear onChange={event => setDraft(event.target.value)} />
        <Select aria-label="Nesne Türü" value={kind} onChange={value => { setKind(value); setSelection(undefined) }}
          options={[{ value: '', label: 'Tüm Türler' }, ...categories.filter(item => known.some(name => item.pattern.test(name)))
            .map(item => ({ value: 'group:' + item.key, label: item.label })), ...known.map(name => ({ value: name, label: objectLabel(name) }))]} />
        <Select aria-label="Kaynak Bileşeni" value={component} onChange={value => { setComponent(value); setSelection(undefined) }}
          options={[{ value: '', label: 'Tüm Bileşenler' }, ...components.map(name => ({ value: name, label: name }))]} />
        <Button type="primary" htmlType="submit">Sorgula</Button>
      </form>
    </section>
    {records.error && <Alert type="error" title={records.error} role="alert" />}
    {jobId && <Alert type="info" title={records.data?.source_scope === 'partial' ? 'Seçili kısmi tarama' : 'Seçili taramanın sonucu'}
      description={records.data?.source_scope === 'partial' ? 'Yalnız bu tarama işinin kapsadığı kaynaklar gösteriliyor.' : undefined}
      action={<Button onClick={fullContext}>Projenin Tam Bağlamı</Button>} />}
    {records.data?.sources_changed && <Alert type="warning" title="Kaynaklar değişti. Yeni derleme gerekli." />}
    {records.data?.available === false && <Alert type="warning" title="İncelenebilir bilgi paketi bulunamadı." />}
    <div className="catalog-layout">
      <section className="overview-panel catalog-results" aria-label="Arama Sonuçları" aria-busy={records.loading}>
        <div className="overview-heading"><h2>Sonuçlar</h2><span role="status">{items.length.toLocaleString('tr-TR')} gösterilen sonuç</span></div>
        <ul>{items.map(row => <li key={String(row.entity_id)}>
          <button type="button" aria-pressed={row === selected} onClick={() => setSelection(String(row.entity_id))}>
            <Semantic field={String(row.kind)} label={String(row.qualified_name ?? row.display_name)} />
            <small>{objectLabel(String(row.kind))} · {String(row.component_id ?? 'Bilinmiyor')}</small>
          </button>
        </li>)}</ul>
        {records.data?.next_cursor && <Button loading={records.loading} onClick={records.more}>Daha Fazla Sonuç</Button>}
        {records.data?.partial && !records.data.next_cursor && <p className="muted">Aramayı daraltarak diğer sonuçlara ulaşabilirsiniz.</p>}
        {!items.length && !records.loading && <Empty description="Görünür sonuç bulunamadı." />}
      </section>
      {selected && <ObjectDetail key={String(selected.entity_id)} row={selected} project={project} jobId={jobId} />}
    </div>
  </>
}

function ObjectDetail({ row, project, jobId }: { row: Row; project: string; jobId: string }) {
  const [relations, setRelations] = useState<Relations>()
  const [proofs, setProofs] = useState<Row[]>()
  const [sourceOpen, setSourceOpen] = useState(false)
  const [error, setError] = useState('')
  const [proofError, setProofError] = useState('')
  const [direction, setDirection] = useState('both')
  const [depth, setDepth] = useState('1')
  const entity = String(row.entity_id)
  const ids = Array.isArray(row.evidence_ids) ? row.evidence_ids.join(',') : ''
  useEffect(() => {
    const controller = new AbortController()
    setRelations(undefined)
    setError('')
    api<Relations>(queryPath('/catalog/relations', { project_id: project, entity_id: entity, direction, depth,
      ...(jobId ? { job_id: jobId } : {}) }), { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setRelations(value) })
      .catch(reason => { if (!controller.signal.aborted) setError((reason as Error).message) })
    return () => controller.abort()
  }, [project, jobId, entity, direction, depth])
  useEffect(() => {
    if (!sourceOpen || !ids) return
    const controller = new AbortController()
    api<Listing>(queryPath('/catalog/evidence', { project_id: project, ids, ...(jobId ? { job_id: jobId } : {}) }),
      { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setProofs(value.items) })
      .catch(reason => { if (!controller.signal.aborted) setProofError((reason as Error).message) })
    return () => controller.abort()
  }, [project, jobId, sourceOpen, ids])
  return <article className="overview-panel catalog-detail" aria-label="Seçili Nesne">
    <header><h2><Semantic field={String(row.kind)} label={String(row.qualified_name)} /></h2>
      <Space wrap><span>{objectLabel(String(row.kind))}</span><span>{String(row.component_id ?? 'Bilinmiyor')}</span>
        <Semantic field={String(row.verification_status)} status /></Space></header>
    {typeof row.candidate_summary === 'string' && <Alert type="info" title="Aday Model Açıklaması" description={row.candidate_summary} />}
    <section aria-label={depth === '1' ? 'Doğrudan ilişkiler' : 'Dolaylı ilişkiler'}>
      <div className="overview-heading">
        <h3>{depth === '1' ? 'Doğrudan İlişkiler' : 'İlişki ve Lineage'}</h3>
        <Space wrap><Select aria-label="İlişki Yönü" value={direction} onChange={setDirection} options={[
          { value: 'both', label: 'Her İki Yön' }, { value: 'incoming', label: 'Gelen' }, { value: 'outgoing', label: 'Giden' },
        ]} /><Select aria-label="İlişki Derinliği" value={depth} onChange={setDepth}
          options={['1', '2', '3'].map(value => ({ value, label: value + ' Adım' }))} /></Space>
      </div>
      {error ? <Alert type="error" title={error} /> : <KnowledgeGraph project={project} jobId={jobId || undefined}
        focus={{ id: entity, label: String(row.qualified_name), kind: String(row.kind) }}
        relations={relations?.items} nodes={relations?.nodes} partial={relations?.partial} />}
    </section>
    {ids && <details onToggle={event => setSourceOpen(event.currentTarget.open)}>
      <summary>Kaynak Kanıtları</summary>
      {proofError && <Alert type="warning" title={proofError} />}
      {(proofs ?? []).map(proof => <div className="proof" key={String(proof.evidence_id)}>
        <Semantic field="evidence" label={proofLocation(proof)} /><pre>{String(proof.excerpt)}</pre>
      </div>)}
    </details>}
  </article>
}
