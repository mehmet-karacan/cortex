import { Surface } from '@cortex/ui'
import { useEffect, useState } from 'react'
import { formatDateTime, type Row } from './grid'
import { jobStages, Semantic, sourceKinds } from './semantic'

type JobEvent = {
  id: number
  event_type: string
  message: string
  message_code?: string
  phase?: string
  phase_status?: string
  emitted_at: string
  stage?: string
  status?: string
  completed_units?: number
  total_units?: number | null
  source_number?: number
  source_total?: number
  source_kind?: string
  file_count?: number
  oracle_total?: number
  oracle_completed?: number
  oracle_acquired?: number
  oracle_unavailable?: number
  model_alias?: string
  model_role?: string
  batch_completed?: number
  batch_total?: number
}

export type JobProgressUpdate = Pick<JobEvent, 'stage' | 'status' | 'completed_units' | 'total_units'> & {
  jobId: string
  eventId: number
}

const eventStatuses: Record<string, string> = {
  queued: 'QUEUED', started: 'RUNNING', warning: 'CANCELLING', completed: 'SUCCEEDED',
  failed: 'FAILED', cancelled: 'CANCELLED', interrupted: 'INTERRUPTED',
}
const terminal = new Set(['SUCCEEDED', 'FAILED', 'CANCELLED', 'INTERRUPTED'])
const eventTypes = [...Object.keys(eventStatuses), 'progress', 'model_started', 'model_finished']
const buildStages = [
  ['snapshot', 'Kaynak Alma'],
  ['parse', 'Ayrıştırma ve İlişki Çözümü'],
  ['discovery', 'Keşif'],
  ['analysis', 'Uzman Analizi'],
  ['synthesis', 'Sentez'],
  ['verification', 'Doğrulama'],
  ['vectorize', 'Embedding'],
  ['package', 'Paket Doğrulama ve Hazırlama'],
] as const
type Phase = { phase: string; status: string; event_id: number }

function eventMessage(event: JobEvent) {
  if (event.model_alias && event.model_role)
    return `${jobStages[event.model_role] ?? event.model_role} · ${event.model_alias}. ${event.message}`
  if (!event.source_kind) return event.message
  const kind = sourceKinds[event.source_kind] ?? event.source_kind
  if (event.oracle_completed !== undefined && event.oracle_total !== undefined &&
      event.oracle_acquired !== undefined && event.oracle_unavailable !== undefined) {
    const number = new Intl.NumberFormat('tr-TR')
    const completed = number.format(event.oracle_completed)
    const total = number.format(event.oracle_total)
    const acquired = number.format(event.oracle_acquired)
    const unavailable = number.format(event.oracle_unavailable)
    return `Kaynak ${event.source_number}/${event.source_total} · ${kind} · ${completed}/${total} nesne işlendi. ${acquired} edinildi, ${unavailable} edinilemedi.`
  }
  const count = event.file_count === undefined ? '' : ` · ${event.file_count.toLocaleString('tr-TR')} dosya`
  return `Kaynak ${event.source_number}/${event.source_total} · ${kind}${count}. ${event.message}`
}

export function JobProgress({ job, onSettled, onUpdate }: {
  job: Row; onSettled: () => void; onUpdate: (update: JobProgressUpdate) => void
}) {
  const jobId = String(job.id)
  const [events, setEvents] = useState<JobEvent[]>([])
  const [notice, setNotice] = useState('')
  const [elapsedAt, setElapsedAt] = useState(Date.now)
  const [phases, setPhases] = useState<Record<string, Phase>>({})
  const [times, setTimes] = useState<{ start?: string; end?: string; startEvent?: number }>({})
  useEffect(() => {
    const stream = new EventSource(`/api/v1/jobs/${encodeURIComponent(jobId)}/events`)
    let cursor = 0
    let finished = false
    const receive = (message: MessageEvent<string>) => {
      const event = JSON.parse(message.data) as JobEvent
      if (event.id <= cursor) return
      cursor = event.id
      const status = event.status ?? eventStatuses[event.event_type]
      finished = terminal.has(status)
      onUpdate({ jobId, eventId: event.id, stage: event.stage, status,
        completed_units: event.completed_units, total_units: event.total_units })
      setEvents(previous => [event, ...previous.slice(0, 39)])
      const phase = event.phase
      if (phase && event.phase_status) {
        const state = { phase, status: event.phase_status, event_id: event.id }
        setPhases(previous => ({ ...previous, [phase]: state }))
      }
      if (event.event_type === 'started') setTimes(previous => ({ start: previous.start ?? event.emitted_at, startEvent: event.id }))
      if (finished) setTimes(previous => ({ ...previous, end: event.emitted_at }))
      setNotice('')
    }
    for (const type of eventTypes) stream.addEventListener(type, receive as EventListener)
    stream.onopen = () => setNotice('')
    stream.onerror = () => {
      if (finished) {
        stream.close()
        onSettled()
      } else {
        setNotice(stream.readyState === EventSource.CLOSED
          ? 'Derleme akışına bağlanılamadı. İş kaydını yeniden açın.'
          : 'Bağlantı kesildi. Olay akışı yeniden bağlanıyor.')
      }
    }
    return () => stream.close()
  }, [jobId, onSettled, onUpdate])

  const latest = events[0]?.id >= Number(job.last_event_id ?? 0) ? events[0] : undefined
  const status = latest?.status ?? (latest && eventStatuses[latest.event_type]) ?? String(job.status)
  const stage = latest?.stage ?? String(job.stage)
  const running = status === 'RUNNING' || status === 'CANCELLING'
  const started = times.start ?? (typeof job.started_at === 'string' ? job.started_at : undefined)
  const ended = times.end ?? (typeof job.finished_at === 'string' ? job.finished_at : undefined)
  useEffect(() => {
    if (!running || !started) return
    setElapsedAt(Date.now())
    const timer = window.setInterval(() => setElapsedAt(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [running, started])
  const duration = started && (running || ended)
    ? Math.max(0, Math.floor(((running ? elapsedAt : Date.parse(ended!)) - Date.parse(started)) / 1000))
    : null
  const stageStates = buildStages.map(([key, label]) => {
    const persisted = (job.pipeline as Phase[] | undefined)?.find(item => item.phase === key)
    const fresh = phases[key]
    const current = fresh && (!persisted || fresh.event_id > persisted.event_id) ? fresh : persisted
    let state = current?.status ?? 'UNKNOWN'
    if (state === 'RUNNING') {
      if (status !== 'SUCCEEDED' && terminal.has(status)) state = status
      else if (status === 'QUEUED' || (current?.event_id ?? 0) < (times.startEvent ?? 0)) state = 'PENDING'
    }
    return { key, label, state }
  })
  const activeLabel = stageStates.find(item => item.state === 'RUNNING')?.label
  const failures: Record<string, string> = {
    MODEL_RATE_LIMITED: 'Model geçidi istek sınırına ulaştı.',
    BUILD_MANAGEMENT_CONNECTION_UNAVAILABLE: 'LiteLLM bağlantısı kurulamadı.',
    SCAN_ANALYSIS_INCOMPLETE: 'Model işlemi tamamlanamadı. Başarılı iş birimleri devam etmek üzere saklandı.',
    SCAN_SOURCE_UNAVAILABLE: 'Kaynaklardan biri okunamadı. Kaynaklar ekranından bağlantıyı kontrol edin.',
  }
  const failure = status === 'FAILED' ? failures[String(job.error_code)] : undefined
  return <Surface className="job-progress" label="Tarama Akışı">
    <div className="job-progress-heading">
      <h2 id="job-progress-title"><Semantic field="stage" label="Tarama Akışı" /></h2>
      <Semantic status field={status} />
    </div>
    <p className="job-progress-current" role="status">
      <strong>{activeLabel ?? jobStages[stage] ?? 'Derleme'}</strong>
      <span>{notice || failure || (latest ? eventMessage(latest) : 'Derleme olayları bekleniyor.')}</span>
    </p>
    {latest?.batch_total && latest.batch_completed !== undefined ? <div className="coverage-bars">
      <progress max={latest.batch_total} value={latest.batch_completed} aria-label="Embedding grup ilerlemesi" />
      <span>{latest.batch_completed.toLocaleString('tr-TR')} / {latest.batch_total.toLocaleString('tr-TR')} grup</span>
    </div> : null}
    {started && <div className="build-timing">
      <Semantic field="started_at" label={formatDateTime(started)} />
      {duration != null && Number.isFinite(duration) && <Semantic field="duration_ms" label={duration.toLocaleString('tr-TR') + ' sn'} />}
    </div>}
    {stage !== 'embedding' && <div className="build-steps-scroll">
      <ol className="build-steps" aria-label="Derleme aşamaları">
        {stageStates.map(({ key, label, state }) =>
          <li key={key} aria-current={state === 'RUNNING' ? 'step' : undefined}>
            <Semantic field={key === 'package' ? 'packages' : key} label={label} />
            <small><Semantic field={state} status /></small>
          </li>
        )}
      </ol>
    </div>}
    {job.can_view_diagnostics === true && events.length > 0 && <details className="job-diagnostics">
      <summary>Derleme Olayları</summary>
      <ol className="job-events" aria-label="Son derleme olayları" tabIndex={0}>
        {events.map(event => <li key={event.id}>
          <time dateTime={event.emitted_at}>{formatDateTime(event.emitted_at)}</time>
          <span>{eventMessage(event)}</span>
        </li>)}
      </ol>
    </details>}
  </Surface>
}
