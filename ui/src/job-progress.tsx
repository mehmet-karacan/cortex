import { useEffect, useState } from 'react'
import { formatDateTime, type Row } from './grid'
import { jobStages, Semantic, sourceKinds } from './semantic'

type JobEvent = {
  id: number
  event_type: string
  message: string
  message_code?: string
  emitted_at: string
  stage?: string
  status?: string
  completed_units?: number
  total_units?: number | null
  source_number?: number
  source_total?: number
  source_kind?: string
  file_count?: number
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
  { label: 'Kaynak Alma', keys: ['snapshot'] },
  { label: 'Ayrıştırma ve İlişki Çözümü', keys: ['parse', 'resolve'] },
  { label: 'Keşif', keys: ['discovery'] },
  { label: 'Uzman Analizi', keys: ['analysis'] },
  { label: 'Sentez', keys: ['synthesis'] },
  { label: 'Doğrulama', keys: ['verification'] },
  { label: 'Embedding', keys: ['vectorize', 'embedding'] },
  { label: 'Paket Doğrulama ve Hazırlama', keys: ['index', 'validate', 'package'] },
]
const stepIndex = (stage: string) => buildStages.findIndex(step => step.keys.includes(stage))

function eventMessage(event: JobEvent) {
  if (event.model_alias && event.model_role)
    return `${jobStages[event.model_role] ?? event.model_role} · ${event.model_alias}. ${event.message}`
  if (!event.source_kind) return event.message
  const kind = sourceKinds[event.source_kind] ?? event.source_kind
  const count = event.file_count === undefined ? '' : ` · ${event.file_count.toLocaleString('tr-TR')} dosya`
  return `Kaynak ${event.source_number}/${event.source_total} · ${kind}${count}. ${event.message}`
}

export function JobProgress({ job, onSettled, onUpdate }: {
  job: Row; onSettled: () => void; onUpdate: (update: JobProgressUpdate) => void
}) {
  const jobId = String(job.id)
  const [events, setEvents] = useState<JobEvent[]>([])
  const [notice, setNotice] = useState('')
  const [visited, setVisited] = useState<Record<number, number>>({})
  const [elapsedAt, setElapsedAt] = useState(Date.now)
  const [completed, setCompleted] = useState<string[]>([])
  const [times, setTimes] = useState<{ start?: string; end?: string }>({})
  useEffect(() => {
    const stream = new EventSource(`/api/v1/jobs/${encodeURIComponent(jobId)}/events`)
    let cursor = 0
    let finished = false
    let previousStep = -1
    const receive = (message: MessageEvent<string>) => {
      const event = JSON.parse(message.data) as JobEvent
      if (event.id <= cursor) return
      cursor = event.id
      const status = event.status ?? eventStatuses[event.event_type]
      finished = terminal.has(status)
      onUpdate({ jobId, eventId: event.id, stage: event.stage, status,
        completed_units: event.completed_units, total_units: event.total_units })
      setEvents(previous => [event, ...previous.slice(0, 39)])
      const stage = stepIndex(event.stage ?? '')
      if (stage >= 0 && stage !== previousStep) {
        previousStep = stage
        setVisited(previous => ({ ...previous, [stage]: (previous[stage] ?? 0) + 1 }))
      }
      if (event.message_code === 'SNAPSHOT_READY' || event.message_code === 'PACKAGE_READY')
        setCompleted(previous => previous.includes(event.message_code!) ? previous : [...previous, event.message_code!])
      if (event.event_type === 'started') setTimes(previous => ({ start: previous.start ?? event.emitted_at }))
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

  const latest = events[0]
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
  const failure = status === 'FAILED' && job.error_code === 'MODEL_RATE_LIMITED'
    ? 'Model geçidi istek sınırına ulaştı.' : ''
  return <section className="job-progress" aria-labelledby="job-progress-title">
    <div className="job-progress-heading">
      <h2 id="job-progress-title"><Semantic field="stage" label="Tarama Akışı" /></h2>
      <Semantic status field={status} />
    </div>
    <p className="job-progress-current" role="status">
      <strong>{jobStages[stage] ?? stage}</strong>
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
        {buildStages.map((step, index) => {
          const current = step.keys.includes(stage)
          const reported = visited[index]
          const successful = (index === 0 && completed.includes('SNAPSHOT_READY')) ||
            (status === 'SUCCEEDED' && (index === 1 && Boolean(reported) || index === 7 && completed.includes('PACKAGE_READY')))
          const state = current && (running || terminal.has(status) && status !== 'SUCCEEDED') ? status :
            successful ? 'SUCCEEDED' : reported ? 'REPORTED' : 'PENDING'
          return <li key={step.label} aria-current={current ? 'step' : undefined}>
            <Semantic field={state} status label={step.label} />
            {reported > 1 && <small>{reported} geçiş</small>}
          </li>
        })}
      </ol>
    </div>}
    {events.length > 0 && <details className="job-diagnostics">
      <summary>Derleme Olayları</summary>
      <ol className="job-events" aria-label="Son derleme olayları" tabIndex={0}>
        {events.map(event => <li key={event.id}>
          <time dateTime={event.emitted_at}>{formatDateTime(event.emitted_at)}</time>
          <span>{eventMessage(event)}</span>
        </li>)}
      </ol>
    </details>}
  </section>
}
