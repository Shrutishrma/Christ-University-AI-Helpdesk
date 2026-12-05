import { useEffect, useState } from 'react'
import { api } from '../api'
import { Bar, Notice, PageHeader, Stat, Table } from '../components'

const num = (v, digits = 2) => (v == null ? '–' : (+v).toFixed(digits))

export default function Monitoring() {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => { api.monitoring().then(setData).catch((e) => setError(e.message)) }, [])

  if (error) return <div className="page"><Notice>{error}</Notice></div>
  if (!data) return <div className="page"><p className="muted">Loading…</p></div>
  if (data.empty) {
    return (
      <div className="page">
        <PageHeader title="LLMOps monitoring" />
        <p className="muted">No interactions logged yet. Ask a question in the chat to start collecting data.</p>
      </div>
    )
  }

  const { kpis, models, retrieval, recent, errors } = data
  const maxLatency = Math.max(...models.map((m) => m.avg_latency_s || 0), 1)

  return (
    <div className="page">
      <PageHeader title="LLMOps monitoring">
        Every question, answer, response time, retrieval result, vote and error is logged in SQLite.
      </PageHeader>

      <div className="stats">
        <Stat label="Answers logged" value={kpis.answers} />
        <Stat label="Avg response time" value={kpis.avg_latency_s == null ? '–' : `${kpis.avg_latency_s} s`} />
        <Stat label="Thumbs-up rate" value={kpis.thumbs_up_rate == null ? '–' : `${Math.round(kpis.thumbs_up_rate * 100)}%`} />
        <Stat label="Errors" value={kpis.errors} />
      </div>

      <h2>Model performance</h2>
      <p className="muted">Automated columns are heuristics; thumbs and human ratings come from users.</p>
      {models.length === 0 ? <p className="muted">No successful answers yet.</p> : (
        <>
          <Table
            rows={models.map((m) => ({ ...m, id: m.model }))}
            columns={[
              { key: 'model', title: 'Model' },
              { key: 'answers', title: 'Answers', align: 'right' },
              { key: 'lat', title: 'Avg time (s)', align: 'right', render: (m) => num(m.avg_latency_s, 1) },
              { key: 'af', title: 'Auto faithfulness', align: 'right', render: (m) => num(m.auto_faithfulness) },
              { key: 'ar', title: 'Auto relevance', align: 'right', render: (m) => num(m.auto_relevance) },
              { key: 'up', title: '👍', align: 'right', render: (m) => m.thumbs_up },
              { key: 'down', title: '👎', align: 'right', render: (m) => m.thumbs_down },
              { key: 'hr', title: 'Human relevance', align: 'right', render: (m) => num(m.human_relevance) },
              { key: 'hf', title: 'Human faithfulness', align: 'right', render: (m) => num(m.human_faithfulness) },
              { key: 'err', title: 'Errors', align: 'right', render: (m) => m.errors },
            ]} />
          <h3>Average response time</h3>
          <div className="bars">
            {models.map((m) => (
              <div key={m.model} className="bar-row">
                <span>{m.model}</span>
                <Bar value={m.avg_latency_s} max={maxLatency} label={`${num(m.avg_latency_s, 1)} s`} />
              </div>
            ))}
          </div>
        </>
      )}

      <h2>Retrieval</h2>
      <p>Average passages retrieved: <b>{retrieval.avg_chunks}</b> · questions with no relevant context: <b>{Math.round(retrieval.no_context_rate * 100)}%</b> · average best distance: <b>{retrieval.avg_best_distance}</b></p>

      <h2>Recent interactions</h2>
      <Table
        rows={recent}
        columns={[
          { key: 'created_at', title: 'Time', render: (r) => r.created_at.replace('T', ' ') },
          { key: 'mode', title: 'Mode' },
          { key: 'model', title: 'Model' },
          { key: 'question', title: 'Question' },
          { key: 'latency_s', title: 'Time (s)', align: 'right', render: (r) => num(r.latency_s, 1) },
          { key: 'chunks_retrieved', title: 'Passages', align: 'right' },
          { key: 'best_distance', title: 'Best dist.', align: 'right', render: (r) => num(r.best_distance) },
          { key: 'vote', title: 'Vote', align: 'center', render: (r) => (r.vote === 1 ? '👍' : r.vote === -1 ? '👎' : '–') },
        ]} />

      <h2>Error log</h2>
      <Table rows={errors} empty="No errors recorded."
             columns={[{ key: 'created_at', title: 'Time', render: (r) => r.created_at.replace('T', ' ') }, { key: 'model', title: 'Model' },
                       { key: 'question', title: 'Question' }, { key: 'error', title: 'Error' }]} />
    </div>
  )
}
