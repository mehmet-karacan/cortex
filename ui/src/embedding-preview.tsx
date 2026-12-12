import { Alert } from 'antd'
import { useEffect, useState } from 'react'
import { api } from './api'
import { Semantic } from './semantic'

type Preview = {
  status: string
  error_code: string | null
  result: {
    model: string
    dimensions: number
    indexed_count: number
    query: string
    lexical: string[]
    matches: { label: string; input: string; similarity: number; sample_values: number[] }[]
  } | null
}

const decimal = new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 6 })

export function EmbeddingPreview({ job, revision }: { job: string; revision: number }) {
  const [data, setData] = useState<Preview>()
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    api<Preview>(`/jobs/${encodeURIComponent(job)}/embedding-preview`, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) { setData(value); setError('') } })
      .catch((reason: Error) => { if (!controller.signal.aborted) setError(reason.message) })
    return () => controller.abort()
  }, [job, revision])
  if (error) return <Alert type="error" title={error} />
  if (data?.error_code) return <Alert type="warning" title="Embedding denemesi tamamlanamadı."
    description={data.error_code} />
  const result = data?.result
  if (!result) return null
  return <section className="job-progress" aria-labelledby="embedding-preview-title">
    <div className="job-progress-heading">
      <h2 id="embedding-preview-title"><Semantic field="model_alias" label="Embedding Denemesi" /></h2>
      <span>{result.model} · {decimal.format(result.dimensions)} boyut · {result.indexed_count} sentetik ODI mapping</span>
    </div>
    <dl className="record-fields">
      <div><dt>Sorgu</dt><dd>{result.query}</dd></div>
      <div><dt>Metin indeksi</dt><dd>{result.lexical.join(', ') || 'Eşleşme yok'}</dd></div>
    </dl>
    <div className="embedding-matches">
      <table><thead><tr><th scope="col">Metin + embedding sonucu</th><th scope="col">Kosinüs benzerliği</th></tr></thead>
        <tbody>{result.matches.map(row => <tr key={row.label}>
          <th scope="row"><details><summary>{row.label}</summary>
            <p><strong>Modele giren örnek metin</strong><br />{row.input}</p>
            <p><strong>Normalize vektörün ilk altı değeri</strong><br />
              <code>{row.sample_values.map(value => decimal.format(value)).join(' · ')}</code></p>
          </details></th>
          <td>{decimal.format(row.similarity)}</td>
        </tr>)}</tbody>
      </table>
    </div>
  </section>
}
