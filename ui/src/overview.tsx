import { Alert, Button, Empty, Spin } from 'antd'
import { ArrowRight, ArrowUpRight, Files } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, queryPath } from './api'
import { formatDateTime } from './grid'
import { fields, Semantic, sourceKinds } from './semantic'

type Source = { source_key: string; component_id: string; kind: string; status: string; inspected_count: number | null;
  parsed_files: number; unresolved_count: number | null }
type Kind = { component_id: string; kind: string; count: number }
type Technology = { component_id: string; language: string; parser: string; count: number }
type Declaration = { component_id: string; technology: string; count: number }
type Link = { origin: string; target: string; kind: string; verification_status: string; count: number }
type OverviewData = { data_status: string; active_available: boolean; updated_at?: string; sources_changed?: boolean;
  sources?: Source[]; kinds?: Kind[]; technologies?: Technology[]; declared_technologies?: Declaration[]; links?: Link[] }

const number = new Intl.NumberFormat('tr-TR')
const captions: Record<string, string> = {
  contains: 'İçerir', declares: 'Tanımlar', depends_on: 'Bağımlıdır', reads: 'Okur', writes: 'Yazar',
  routes_to: 'Yönlendirir', calls: 'Çağırır', maps: 'Eşler', consumes_api: 'API kullanır',
  joins: 'Birleştirir', transforms: 'Dönüştürür',
}
const colors = ['info', 'teal', 'violet', 'warning', 'pink', 'success', 'soft']
export const relationLabel = (key: string) => captions[key] ?? key.replaceAll('_', ' ')
const objectLabel = (key: string) => fields[key]?.label ?? key.replaceAll('_', ' ')

export function Overview({ project, showSources, showJobs, discover }: { project: string; showSources: () => void;
  showJobs: () => void; discover: (component: string, kind?: string) => void }) {
  const [record, setRecord] = useState<OverviewData>()
  const [error, setError] = useState('')
  const [selection, select] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    api<OverviewData>(queryPath('/catalog/overview', { project_id: project }), { signal: controller.signal })
      .then(setRecord).catch((reason: Error) => { if (!controller.signal.aborted) setError(reason.message) })
    return () => controller.abort()
  }, [project])
  if (error) return <Alert title={error} type="error" role="alert" />
  if (!record) return <Spin />
  if (record.data_status === 'empty') return <section className="overview-panel" aria-label="Bilgi Paketi">
    <Empty description="Proje için incelenebilir bir bilgi paketi henüz hazır değil.">
      <div className="overview-actions"><Button onClick={showSources}>Kaynakları Aç</Button>
        <Button type="primary" onClick={showJobs}>Derlemeleri Aç</Button></div>
    </Empty>
  </section>
  const { sources = [], kinds = [], technologies = [], declared_technologies: declarations = [], links = [] } = record
  const components = [...new Set(sources.map(source => source.component_id))]
  const focused = selection || components[0]
  const sourceDetails = sources.filter(source => source.component_id === focused)
  const objectCount = kinds.reduce((sum, entry) => sum + entry.count, 0)
  const linkCount = links.reduce((sum, entry) => sum + entry.count, 0)
  const files = sources.reduce((sum, entry) => sum + (entry.inspected_count ?? 0), 0)
  const distribution = new Map<string, number>()
  for (const link of links) distribution.set(link.kind, (distribution.get(link.kind) ?? 0) + link.count)
  let degrees = 0
  const slices = [...distribution].map(([kind, count], index) => {
    const color = 'var(--color-' + colors[index % colors.length] + ')'
    const end = degrees + count * 360 / linkCount
    const range = color + ' ' + degrees + 'deg ' + end + 'deg'
    degrees = end
    return { kind, count, color, range }
  })
  return <>
    <section className="overview-totals" aria-label="Paket toplamları">
      <div><Semantic field="catalog" label="Nesneler" /><strong>{number.format(objectCount)}</strong></div>
      <div><Semantic field="relation" label="İlişkiler" /><strong>{number.format(linkCount)}</strong></div>
      <div><Semantic field="sources" /><strong>{number.format(sources.length)}</strong></div>
      <div><span className="semantic"><Files size={17} aria-hidden /> Dosyalar</span>
        <strong>{sources.some(source => source.inspected_count === null) ? 'Bilinmiyor' : number.format(files)}</strong></div>
    </section>
    <div className="overview-layout">
      <section className="overview-panel" aria-labelledby="architecture">
        <h2 id="architecture">Mimari Harita</h2>
        {!components.length && <p className="muted">Bu kapsamda görünür kaynak bulunamadı.</p>}
        <div className="component-buttons" aria-label="Bileşenler">{components.map(component =>
          <button type="button" key={component} aria-pressed={component === focused} onClick={() => select(component)}>
            <Semantic field="component_id" label={component} />
          </button>)}</div>
        {focused && <div className="component-details">
          <div className="overview-heading"><h3>{focused}</h3><Button type="link" onClick={() => discover(focused)}
            icon={<ArrowUpRight size={15} />}>Bilgi Keşfinde Aç</Button></div>
          <p className="muted">{technologies.filter(row => row.component_id === focused && row.language)
            .map(row => `${row.language} · ${row.parser === 'none' ? 'Ayrıştırıcı yok' : row.parser}`).join(' / ') || 'Teknoloji belirlenemedi.'}</p>
          {declarations.some(row => row.component_id === focused) && <p className="muted">Manifestte belirtilenler{' '}
            {declarations.filter(row => row.component_id === focused).map(row => row.technology).join(', ')}</p>}
          <div className="component-buttons">{kinds.filter(row => row.component_id === focused).map(row =>
            <button type="button" key={row.kind} onClick={() => discover(focused, row.kind)}>
              {objectLabel(row.kind)} <b>{number.format(row.count)}</b>
            </button>)}
          </div>
        </div>}
        <h3>Yönlü Bağlantılar</h3>
        {links.length ? <ul className="overview-links">{links.map(link =>
          <li key={[link.origin, link.target, link.kind, link.verification_status].join('|')}>
            <button type="button" className="plain" onClick={() => select(link.origin)}>{link.origin}</button>
            <span className="overview-edge" data-state={link.verification_status}><ArrowRight size={17} aria-label="hedefine" /></span>
            <button type="button" className="plain" onClick={() => select(link.target)}>{link.target}</button>
            <span>{relationLabel(link.kind)} · {number.format(link.count)}</span>
            <Semantic field={link.verification_status} status />
          </li>)}</ul> : <p className="muted">Görünür ilişki kanıtı bulunamadı.</p>}
      </section>
      <section className="overview-panel" aria-labelledby="distribution">
        <h2 id="distribution">İlişki Dağılımı</h2>
        {linkCount ? <>
          <div className="overview-donut" aria-hidden style={{ background: `conic-gradient(${slices.map(slice => slice.range).join(', ')})` }}>
            <span>{number.format(linkCount)}</span>
          </div>
          <ul className="chart-legend">{slices.map(slice => <li key={slice.kind}>
            <i style={{ background: slice.color }} aria-hidden />{relationLabel(slice.kind)} <b>{number.format(slice.count)}</b>
          </li>)}</ul>
        </> : <p className="muted">Dağılım için görünür ilişki yok.</p>}
      </section>
      <section className="overview-panel" aria-labelledby="coverage">
        <h2 id="coverage">Kaynak Kapsamı</h2>
        <p className="muted">Ayrıştırılan veya kısmen ayrıştırılan dosyalar / incelenen dosyalar</p>
        {sourceDetails.length ? <ul className="coverage-bars">{sourceDetails.map(source => <li key={source.source_key}>
          <div><span>{source.component_id} · {sourceKinds[source.kind] ?? source.kind}</span>
            <Semantic field={source.status} status /></div>
          {source.inspected_count ? <><progress max={source.inspected_count} value={source.parsed_files}
            aria-label={`${source.component_id} ayrıştırma kapsamı`} />
            <small>{number.format(source.parsed_files)} / {number.format(source.inspected_count)} dosya</small></> :
            <small>{source.inspected_count === null ? 'Dosya kapsamı bilinmiyor.' : 'İncelenen dosya yok.'}</small>}
        </li>)}</ul> : <p className="muted">Kaynak yok.</p>}
      </section>
      <section className="overview-panel" aria-labelledby="readiness">
        <h2 id="readiness">Paket Durumu</h2>
        <p><Semantic field="packages" label={record.data_status === 'candidate' ? 'Aday Paket' : 'Etkin Paket'} /></p>
        {record.updated_at && <p className="muted">{formatDateTime(record.updated_at)}</p>}
        {record.sources_changed && <Alert type="warning" title="Kaynak tanımları değişti. Yeni derleme gerekli." />}
        {record.data_status === 'candidate' && <p>{record.active_available ? 'Etkin paket de mevcut.' : 'Etkin paket bulunamadı.'}</p>}
        <Button onClick={showJobs}>Derlemeleri Aç</Button>
      </section>
    </div>
  </>
}
