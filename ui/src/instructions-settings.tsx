import { Alert, Button, Input, Modal, Spin } from 'antd'
import { useEffect, useState } from 'react'
import { api, queryPath } from './api'
import { formatDateTime } from './grid'
import { Semantic } from './semantic'

export const instructionRoles: Record<string, string> = {
  common: 'Ortak Analiz', discovery: 'Keşif', specialist: 'Uzman Analizi',
  synthesis: 'Sentez', verification: 'Bağımsız Doğrulama', project: 'Proje Talimatı',
}

type Instruction = { role: string; revision: number; text: string;
  history: { revision: number; created_at: string; created_by: string }[] }
type Result = { status: string; sample: string; calls: number }

export function InstructionsSettings({ project, role, labels, profile, onSelect }: {
  project?: string; role: string; labels: Record<string, string>; profile?: string; onSelect: (role: string) => void
}) {
  const [current, setCurrent] = useState<Instruction>()
  const [previous, setPrevious] = useState<Instruction>()
  const [draft, setDraft] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<Result>()
  const route = '/settings/instructions/' + role
  const context = project ? { project_id: project } : {} as Record<string, string>
  const dirty = Boolean(current && draft !== current.text)

  useEffect(() => {
    const controller = new AbortController()
    setCurrent(undefined)
    setError('')
    setResult(undefined)
    setPrevious(undefined)
    api<Instruction>(project ? queryPath(route, { project_id: project }) : route, { signal: controller.signal })
      .then(response => {
        if (!controller.signal.aborted) {
          setCurrent(response)
          setDraft(response.text)
        }
      }).catch(reason => { if (!controller.signal.aborted) setError((reason as Error).message) })
    return () => controller.abort()
  }, [project, route])

  async function save(restore?: number) {
    if (!current || busy) return
    setBusy(true)
    setError('')
    setResult(undefined)
    try {
      const body = restore === undefined ? { text: draft } : { restore }
      const response = await api<Instruction>(queryPath(route, context), { method: 'PUT',
        body: JSON.stringify({ expected_revision: current.revision, ...body }) })
      setCurrent(response)
      setDraft(response.text)
      setPrevious(undefined)
    } catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }

  async function readVersion(revision: number) {
    setBusy(true)
    setError('')
    try {
      setPrevious(await api<Instruction>(queryPath(route, { ...context, revision: String(revision) })))
    } catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }

  async function test() {
    setBusy(true)
    setError('')
    setResult(undefined)
    try {
      if (!current) return
      setResult(await api<Result>(queryPath(route + '/test', { ...context, revision: String(current.revision),
        ...(profile ? { profile_key: profile } : {}),
      }), { method: 'POST' }))
    } catch (reason) { setError((reason as Error).message) }
    finally { setBusy(false) }
  }

  return <section className="instruction-layout" aria-label="Talimatlar">
    <nav className="overview-panel instruction-list" aria-label="Talimat Profilleri">
      {Object.entries(labels).filter(([key]) => key !== 'project' || project).map(([key, label]) =>
        <Button key={key} block type={key === role ? 'default' : 'text'} aria-current={key === role ? 'true' : undefined}
          disabled={busy} onClick={() => onSelect(key)}><Semantic field={key} label={label} /></Button>)}
    </nav>
    <div className="overview-panel instruction-detail">
      <h2>{labels[role]}</h2>
      {error && <Alert type="error" title={error} role="alert" />}
      {!current && !error && <Spin aria-label="Talimat yükleniyor" />}
      {current && <>
        <p className="muted">{current.revision ? 'Etkin Sürüm ' + current.revision : 'Başlangıç Talimatı'}</p>
        <label htmlFor="instruction-text">Analiz Talimatı</label>
        <Input.TextArea id="instruction-text" value={draft} onChange={event => setDraft(event.target.value)}
          autoSize={{ minRows: 5, maxRows: 10 }} maxLength={2048} disabled={busy} />
        <div className="cortex-settings-actions">
          <Button type="primary" disabled={!dirty || busy} onClick={() => void save()}>Yeni Sürüm Kaydet</Button>
          <Button disabled={dirty || busy} onClick={() => void test()}>Sentetik Girdiyle Test Et</Button>
        </div>
        {result && <Alert type={result.status === 'PASS' ? 'success' : 'warning'}
          title={<Semantic field={result.status} status />} description="Bir sentetik model çağrısı yapıldı." role="status" />}
        {current.history.length > 0 && <details>
          <summary>Sürüm Geçmişi</summary>
          <ul className="instruction-history">
            {current.history.filter(item => item.revision !== current.revision).map(item =>
              <li key={item.revision}><Button type="link" disabled={busy} onClick={() => void readVersion(item.revision)}>
                Sürüm {item.revision} · {formatDateTime(item.created_at)}</Button></li>)}
            <li><Button type="link" disabled={busy} onClick={() => void readVersion(0)}>Başlangıç Talimatı</Button></li>
          </ul>
        </details>}
      </>}
      {current && previous && <Modal open title="Talimat Sürümü Karşılaştırması" centered
        onCancel={() => setPrevious(undefined)} onOk={() => void save(previous.revision)} confirmLoading={busy}
        okText="Yeni Sürüm Olarak Etkinleştir" cancelText="Vazgeç">
        <div className="instruction-diff">
          <section><h3>Önceki Sürüm {previous.revision || ''}</h3><pre>{previous.text}</pre></section>
          <section><h3>Etkin Sürüm {current.revision || ''}</h3><pre>{current.text}</pre></section>
        </div>
      </Modal>}
    </div>
  </section>
}
