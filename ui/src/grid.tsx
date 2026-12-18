import { text, numberFormatter, dateFormatter, useCortexLanguage } from './i18n'
import { Surface } from '@cortex/ui'
import { Button, Empty, Grid, Modal, Table } from 'antd'
import type { TableColumnsType } from 'antd'
import type { Key } from 'react'
import { useMemo, useState } from 'react'
import { Semantic, fields, jobStages, sourceKinds, statuses } from './semantic'

export type Row = Record<string, unknown>
export const audit = ['created_by', 'created_at', 'updated_by', 'updated_at']

const dateTime = dateFormatter({
  day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit',
  timeZone: 'Europe/Istanbul', hourCycle: 'h23',
})
const count = numberFormatter()
const usd = numberFormatter({ minimumFractionDigits: 2, maximumFractionDigits: 9 })

export const formatDateTime = (value: string) => dateTime.format(new Date(value)).replace(',', '')

function valueAt(field: string, value: unknown) {
  if (value === null || value === undefined || value === '') return <span className="muted">{text("common.unknown")}</span>
  if (typeof value === 'boolean') return value ? text("cortex.grid.yes") : text("cortex.grid.no")
  if (field === 'cost_nano_usd' && typeof value === 'number') return usd.format(value / 1e9)
  if (typeof value === 'number') return count.format(value)
  if (field === 'blocking_issues' && Array.isArray(value)) {
    return value.length ? value.map(code => statuses[String(code)]?.label ?? String(code)).join(', ') : '—'
  }
  if (Array.isArray(value)) return value.length ? value.map(String).join(', ') : '—'
  if (typeof value === 'string') {
    if (Object.hasOwn(statuses, value)) return <Semantic status field={value} />
    if (['kind', 'source_category', 'acquisition'].includes(field) && Object.hasOwn(fields, value)) return <Semantic field={value} />
    if (field === 'kind' && Object.hasOwn(sourceKinds, value)) return sourceKinds[value]
    if ((field === 'stage' || field === 'task_role') && Object.hasOwn(jobStages, value)) return jobStages[value]
    if (field.endsWith('_at') && !Number.isNaN(Date.parse(value))) return formatDateTime(value)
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
  detailKeys?: string[]
  detailWidth?: number
  loading?: boolean
  emptyText?: string
  label?: string
  actions?: (row: Row, close: () => void) => React.ReactNode
  onOpen?: (row: Row) => void
  onClose?: () => void
  detailContent?: (row: Row) => React.ReactNode
  rowAction?: (row: Row) => React.ReactNode
  selectedKeys?: Key[]
  onSelectionChange?: (keys: Key[]) => void
}

export function DataGrid({ rows, keys, detailKeys = keys, detailWidth, loading, emptyText, label = text("cortex.grid.records"), actions, onOpen, onClose,
  detailContent, rowAction, selectedKeys, onSelectionChange }: Props) {
  const language = useCortexLanguage()
  const [detail, setDetail] = useState<Row | null>(null)
  const screens = Grid.useBreakpoint()
  const compactActions = Boolean(onSelectionChange && rowAction) && screens.sm === false
  const close = () => { setDetail(null); onClose?.() }
  const show = (row: Row) => { setDetail(row); onOpen?.(row) }
  const rowKey = (row: Row) => String(row.id ?? row.entity_id ?? row.model_alias)
  const columns: TableColumnsType<Row> = useMemo(() => [
    { key: 'actions', title: <Semantic field={rowAction ? 'actions' : 'view'} />, align: 'center',
      fixed: rowAction ? undefined : 'left', width: compactActions ? 86 : rowAction ? 202 : 116,
      render: (_, row) => <div className={'grid-row-actions' + (compactActions ? ' compact' : '')}>
        <Button type="text" onClick={() => show(row)}><Semantic field="view" /></Button>{rowAction?.(row)}
      </div> },
    ...keys.map(key => ({
      key, dataIndex: key, title: <Semantic field={key} />, align: fields[key]?.align ?? 'left' as const,
      width: key === 'source_name' && compactActions ? 150 : key === 'id' ? 174 : fields[key]?.align === 'right' ? 145 : 180,
      sorter: (first: Row, second: Row) => typeof first[key] === 'number' && typeof second[key] === 'number'
        ? Number(first[key]) - Number(second[key])
        : String(first[key] ?? '').localeCompare(String(second[key] ?? ''), 'tr'),
      render: (value: unknown) => <span data-field={key}>{valueAt(key, value)}</span>,
    })),
  // The row handler keeps the selected record within the current grid.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  ], [keys, onOpen, rowAction, compactActions, language])
  return <Surface className="grid-panel" label={label}>
    <Table rowKey={rowKey} columns={columns} dataSource={rows} loading={loading}
      rowSelection={onSelectionChange ? { selectedRowKeys: selectedKeys, onChange: onSelectionChange, preserveSelectedRowKeys: true,
        getCheckboxProps: row => ({ 'aria-label': String(row.source_name ?? row.display_name ?? text("cortex.grid.selectRecord")) }),
        getTitleCheckboxProps: () => ({ 'aria-label': text("cortex.grid.selectSourcesOnPage") }) } : undefined}
      scroll={{ x: 'max-content' }} pagination={{ pageSize: 10, hideOnSinglePage: true }}
      locale={{ emptyText: <Empty description={emptyText ?? text("cortex.grid.noRecordsFound")} /> }}
    />
    <Modal title={text("cortex.grid.recordDetails")} open={detail !== null} footer={null} onCancel={close} destroyOnHidden width={detailWidth}
      centered={Boolean(detailWidth)} styles={detailWidth ? { body: { maxHeight: '72dvh', overflowY: 'auto' } } : undefined}>
      {detail && <>
        {detailKeys.length > 0 && <RecordFields record={detail} keys={detailKeys} />}
        {detailContent?.(detail)}
        {actions?.(detail, close)}
      </>}
    </Modal>
  </Surface>
}
