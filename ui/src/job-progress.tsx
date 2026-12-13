import { useEffect, useState } from 'react'
import { formatDateTime, type Row } from './grid'
import { jobStages, Semantic, sourceKinds } from './semantic'

type JobEvent = {
  id: number
  event_type: string
  message: string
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
const buildStages = ['snapshot', 'parse', 'resolve', 'discovery', 'analysis', 'synthesis', 'verification', 'index', 'vectorize', 'validate', 'package']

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
  const [visited, setVisited] = useState<string[]>([])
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
      const stage = event.stage
      if (stage) setVisited(previous => previous.includes(stage) ? previous : [...previous, stage])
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
    {stage !== 'embedding' && <ol className="build-steps" aria-label="Derleme aşamaları">
      {buildStages.map(step => <li key={step} aria-current={step === stage ? 'step' : undefined}>
        <Semantic field={step === stage ? status : visited.includes(step) ? 'SUCCEEDED' : 'NOT_RUN'} status label={jobStages[step]} />
      </li>)}
    </ol>}
    {events.length > 0 && <ol className="job-events" aria-label="Son derleme olayları" tabIndex={0}>
      {events.map(event => <li key={event.id}>
        <time dateTime={event.emitted_at}>{formatDateTime(event.emitted_at)}</time>
        <span>{eventMessage(event)}</span>
      </li>)}
    </ol>}
  </section>
}
