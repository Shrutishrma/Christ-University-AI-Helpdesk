import { useState } from 'react'
import { api } from '../api'
import { Badge, Notice, PageHeader, Sources, Table, Text } from '../components'

const CRITERIA = [['relevance', 'Relevance'], ['faithfulness', 'Faithfulness'], ['completeness', 'Completeness']]
const pct = (v) => (v == null ? '–' : `${Math.round(v * 100)}%`)

function RatingForm({ result }) {
  const [values, setValues] = useState({ relevance: 3, faithfulness: 3, completeness: 3 })
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState(null)
  const save = () => api.rating({ interaction_id: result.id, ...values }).then(() => setSaved(true)).catch((e) => setError(e.message))
  return (
    <div className="card">
      <strong>{result.model}</strong>
      {CRITERIA.map(([key, label]) => (
        <label key={key} className="slider">
          <span>{label}</span>
          <input type="range" min="1" max="5" value={values[key]}
                 onChange={(e) => { setValues({ ...values, [key]: +e.target.value }); setSaved(false) }} />
          <b>{values[key]}</b>
        </label>
      ))}
      <button onClick={save}>{saved ? 'Saved ✓' : 'Save rating'}</button>
      {error && <Notice>{error}</Notice>}
    </div>
  )
}

export default function Compare({ settings }) {
  const [question, setQuestion] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [data, setData] = useState(null)

  async function run(event) {
    event.preventDefault()
    if (!question.trim() || busy) return
    setBusy(true); setError(null)
    try { setData(await api.compare({ question, ...settings })) } catch (e) { setError(e.message) }
    setBusy(false)
  }

  return (
    <div className="page">
      <PageHeader title="Model comparison">
        The question is retrieved once and the same context goes to all three models. Automated metrics are
        heuristics; quality has to be judged by you with the human ratings below.
      </PageHeader>
      <form className="inline-form" onSubmit={run}>
        <input value={question} onChange={(e) => setQuestion(e.target.value)}
               placeholder="e.g. What attendance is needed for the end semester exam?" />
        <button className="primary" disabled={busy || !question.trim()}>{busy ? 'Running…' : 'Run on all three models'}</button>
      </form>
      {busy && <p className="muted">Running three models one after another. This takes about 1–2 minutes on a CPU.</p>}
      {error && <Notice>{error}</Notice>}

      {data && (
        <>
          <p><strong>Question:</strong> {data.question}</p>
          <Sources chunks={data.chunks} />
          <div className="columns-3">
            {data.results.map((r) => (
              <div key={r.id} className="card">
                <strong>{r.model}</strong>
                {r.error ? <Notice>{r.error}</Notice> : <div className="answer"><Text>{r.content}</Text></div>}
              </div>
            ))}
          </div>

          <h2>Measurements <Badge kind="auto">automated</Badge></h2>
          <Table
            rows={data.results.map((r) => ({ ...r, id: r.id, words: (r.content || '').split(/\s+/).filter(Boolean).length }))}
            columns={[
              { key: 'model', title: 'Model' },
              { key: 'latency_s', title: 'Time (s)', align: 'right' },
              { key: 'faith', title: 'Faithfulness (word overlap)', align: 'right', render: (r) => pct(r.scores.faithfulness) },
              { key: 'rel', title: 'Question terms covered', align: 'right', render: (r) => pct(r.scores.relevance) },
              { key: 'nums', title: 'Numbers not in context', align: 'right', render: (r) => r.scores.unsupported_numbers.join(', ') || '–' },
              { key: 'words', title: 'Words', align: 'right' },
            ]} />

          <h2>Your assessment <Badge kind="human">human</Badge></h2>
          <p className="muted">Read each answer against the sources, then rate from 1 (poor) to 5 (excellent).</p>
          <div className="columns-3">
            {data.results.filter((r) => !r.error).map((r) => <RatingForm key={r.id} result={r} />)}
          </div>
        </>
      )}
    </div>
  )
}
