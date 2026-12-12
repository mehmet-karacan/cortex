import { Button, Empty, Modal, Radio, Spin, Table } from 'antd'
import type { TableColumnsType } from 'antd'
import { useMemo, useState } from 'react'
import { Semantic, fields, statuses } from './semantic'

export type Row = Record<string, unknown>
export const audit = ['created_by', 'created_at', 'updated_by', 'updated_at']

const dateTime = new Intl.DateTimeFormat('tr-TR', {
  dateStyle: 'short', timeStyle: 'medium', timeZone: 'Europe/Istanbul', hourCycle: 'h23',
})
const count = new Intl.NumberFormat('tr-TR')
const usd = new Intl.NumberFormat('tr-TR', { minimumFractionDigits: 2, maximumFractionDigits: 9 })

function valueAt(field: string, value: unknown) {
  if (value === null || value === undefined || value === '') return <span className="muted">Bilinmiyor</span>
  if (typeof value === 'boolean') return value ? 'Evet' : 'Hayır'
  if (field === 'cost_nano_usd' && typeof value === 'number') return usd.format(value / 1e9)
  if (typeof value === 'number') return count.format(value)
  if (Array.isArray(value)) return value.length ? value.map(String).join(', ') : '—'
  if (typeof value === 'string') {
    if (Object.hasOwn(statuses, value)) return <Semantic status field={value} />
    if (field === 'kind' && Object.hasOwn(fields, value)) return <Semantic field={value} />
    if (field.endsWith('_at') && !Number.isNaN(Date.parse(value))) return dateTime.format(new Date(value))
    return value
  }
  return '—'
}

export function RecordFields({ record, keys }: { record: Row; keys: string[] }) {
  return <dl className="record-fields">{keys.map(key => <div key={key} data-field={key}>
    <dt><Semantic field={key} /></dt><dd>{valueAt(key, record[key])}</dd>
  </div>)}</dl>
}

type Props = {
  rows: Row[]
  keys: string[]
  loading?: boolean
  actions?: (row: Row, close: () => void) => React.ReactNode
  onOpen?: (row: Row) => void
  onClose?: () => void
  detailContent?: (row: Row) => React.ReactNode
}

export function DataGrid({ rows, keys, loading, actions, onOpen, onClose, detailContent }: Props) {
  const [mode, setMode] = useState('table')
  const [detail, setDetail] = useState<Row | null>(null)
  const close = () => { setDetail(null); onClose?.() }
  const show = (row: Row) => { setDetail(row); onOpen?.(row) }
  const rowKey = (row: Row) => String(row.id ?? row.entity_id ?? row.model_alias)
  const columns: TableColumnsType<Row> = useMemo(() => [
    ...keys.map(key => ({
      key, dataIndex: key, title: <Semantic field={key} />, align: fields[key]?.align ?? 'left' as const,
      width: key === 'id' ? 174 : fields[key]?.align === 'right' ? 145 : 180,
      sorter: (first: Row, second: Row) => typeof first[key] === 'number' && typeof second[key] === 'number'
        ? Number(first[key]) - Number(second[key])
        : String(first[key] ?? '').localeCompare(String(second[key] ?? ''), 'tr'),
      render: (value: unknown) => <span data-field={key}>{valueAt(key, value)}</span>,
    })),
    { key: 'actions', title: <Semantic field="view" />, align: 'center', width: 138,
      render: (_, row) => <Button type="text" onClick={() => show(row)}><Semantic field="view" /></Button> },
  // The row handler keeps the selected record within the current grid.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  ], [keys, onOpen])
  return <section className="grid-panel" aria-label="Kayıtlar">
    <div className="grid-bar"><strong>Kayıtlar</strong><Radio.Group
      aria-label="Kayıt görünümü" value={mode} onChange={event => setMode(event.target.value)}
      options={[{ label: 'Tablo', value: 'table' }, { label: 'Liste', value: 'list' }, { label: 'Kart', value: 'card' }]}
      optionType="button"
    /></div>
    {mode === 'table' ? <Table rowKey={rowKey} columns={columns} dataSource={rows} loading={loading}
      scroll={{ x: 'max-content' }} pagination={{ pageSize: 10, hideOnSinglePage: true }}
      locale={{ emptyText: <Empty description="Kayıt bulunamadı" /> }}
    /> : loading ? <div className="grid-state"><Spin /></div> : rows.length ? (
      <div className={mode === 'card' ? 'cards' : 'list'}>
        {rows.map(row => <article className="record" key={rowKey(row)}>
          <RecordFields record={row} keys={keys} />
          <Button onClick={() => show(row)}><Semantic field="view" /></Button>
        </article>)}
      </div>
    ) : <Empty description="Kayıt bulunamadı" />}
    <Modal title="Kayıt Ayrıntısı" open={detail !== null} footer={null} onCancel={close} destroyOnHidden>
      {detail && <>
        <RecordFields record={detail} keys={keys} />
        {detailContent?.(detail)}
        {actions?.(detail, close)}
      </>}
    </Modal>
  </section>
}
