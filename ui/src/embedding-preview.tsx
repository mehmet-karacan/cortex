import { text, numberFormatter, displayMessage } from './i18n'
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

const decimal = numberFormatter({ maximumFractionDigits: 6 })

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
  if (error) return <Alert type="error" title={displayMessage(error)} />
  if (data?.error_code) return <Alert type="warning" title={text("cortex.embeddingpreview.embeddingTestCouldNotBeCompleted")}
    description={data.error_code} />
  const result = data?.result
  if (!result) return null
  return <section className="job-progress" aria-labelledby="embedding-preview-title">
    <div className="job-progress-heading">
      <h2 id="embedding-preview-title"><Semantic field="model_alias" label={text("cortex.embeddingpreview.embeddingTest")} /></h2>
      <span>{result.model} · {decimal.format(result.dimensions)}{' ' + text("cortex.embeddingpreview.dimensions") + ' '}{result.indexed_count}{' ' + text("cortex.embeddingpreview.syntheticOdiMappings")}</span>
    </div>
    <dl className="record-fields">
      <div><dt>{text("cortex.embeddingpreview.query")}</dt><dd>{result.query}</dd></div>
      <div><dt>{text("cortex.embeddingpreview.textIndex")}</dt><dd>{result.lexical.join(', ') || text("cortex.embeddingpreview.noMatch")}</dd></div>
    </dl>
    <div className="embedding-matches">
      <table><thead><tr><th scope="col">{text("cortex.embeddingpreview.textEmbeddingResult")}</th><th scope="col">{text("cortex.embeddingpreview.cosineSimilarity")}</th></tr></thead>
        <tbody>{result.matches.map(row => <tr key={row.label}>
          <th scope="row"><details><summary>{row.label}</summary>
            <p><strong>{text("cortex.embeddingpreview.sampleInputTextToModel")}</strong><br />{row.input}</p>
            <p><strong>{text("cortex.embeddingpreview.firstSixNormalizedVectorValues")}</strong><br />
              <code>{row.sample_values.map(value => decimal.format(value)).join(' · ')}</code></p>
          </details></th>
          <td>{decimal.format(row.similarity)}</td>
        </tr>)}</tbody>
      </table>
    </div>
  </section>
}
