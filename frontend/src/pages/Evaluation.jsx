import { Fragment, useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { Badge, Bar, Notice, PageHeader, Table, Text } from '../components'

const pct = (v) => (v == null ? '–' : `${Math.round(v * 100)}%`)

export default function Evaluation({ status, settings }) {
  const [data, setData] = useState(null)
  const [chosen, setChosen] = useState(null)
  const [runId, setRunId] = useState(null)
  const [progress, setProgress] = useState(null)
  const [error, setError] = useState(null)
  const [openQuestion, setOpenQuestion] = useState(null)

  const load = useCallback(() =>
    api.evaluation().then((d) => {
      setData(d)
      setRunId((current) => current ?? d.runs[0]?.run_id ?? null)
      if (d.state.running) setProgress(d.state)
    }).catch((e) => setError(e.message)), [])

  useEffect(() => { load() }, [load])

  const installed = (status?.models ?? []).filter((m) => m.installed).map((m) => m.name)
  const selection = chosen ?? installed

  // while a run is in progress, poll its progress every 2 seconds
  useEffect(() => {
    if (!progress?.running) return
    const timer = setInterval(async () => {
      try {
        const state = await api.evaluationProgress()
        setProgress(state)
        if (!state.running) {
          if (state.error) setError(state.error)
          else if (state.run_id) setRunId(state.run_id)
          setProgress(null)
          load()
        }
      } catch (e) { setError(e.message) }
    }, 2000)
    return () => clearInterval(timer)
  }, [progress?.running, load])

  async function start() {
    setError(null)
    try { setProgress(await api.runEvaluation({ models: selection, ...settings })) } catch (e) { setError(e.message) }
  }

  if (!data) return <div className="page">{error ? <Notice>{error}</Notice> : <p className="muted">Loading…</p>}</div>

  const inScope = data.questions.filter((q) => q.kind === 'in_scope').length
  const run = data.runs.find((r) => r.run_id === runId)
  const toggle = (model) => setChosen(selection.includes(model) ? selection.filter((m) => m !== model) : [...selection, model])

  return (
    <div className="page">
      <PageHeader title="Evaluation">
        A fixed set of test questions whose correct answers come from the university documents. Every run is stored
        with its settings, so models and configurations can be compared over time.
      </PageHeader>

      <div className="card">
        <p><strong>{inScope}</strong> questions with a known answer and <strong>{data.questions.length - inScope}</strong> out-of-scope
          questions that must be refused. All models receive the same retrieved context.</p>
        <details>
          <summary>How answers are judged</summary>
          <ul>
            <li><b>Retrieval hit</b>: the expected source document was retrieved.</li>
            <li><b>Answer accuracy</b>: the answer contains the expected fact (simple text match, so a correct answer worded differently can be missed).</li>
            <li><b>Correct refusal</b>: for out-of-scope questions the system declined to answer.</li>
            <li><b>Numbers not in context</b>: numbers in the answer that are absent from the retrieved text.</li>
          </ul>
        </details>
        <div className="run-controls">
          {(status?.models ?? []).map((m) => (
            <label key={m.name} className={`check ${m.installed ? '' : 'disabled'}`}>
              <input type="checkbox" disabled={!m.installed || !!progress} checked={selection.includes(m.name)}
                     onChange={() => toggle(m.name)} /> {m.name}
            </label>
          ))}
          <button className="primary" onClick={start} disabled={!!progress || !selection.length}>Run evaluation</button>
        </div>
        {progress && (
          <div className="progress">
            <div className="progress-track"><div style={{ width: `${progress.progress * 100}%` }} /></div>
            <span>{progress.text} · each model needs a few minutes on a CPU</span>
          </div>
        )}
        {error && <Notice>{error}</Notice>}
      </div>

      {!run ? <p className="muted">No evaluation run yet. Press “Run evaluation”.</p> : (
        <>
          <div className="run-picker">
            <label htmlFor="run">Evaluation run</label>
            <select id="run" value={runId} onChange={(e) => setRunId(e.target.value)}>
              {data.runs.map((r) => <option key={r.run_id} value={r.run_id}>{r.run_id} · {r.date.replace('T', ' ')}</option>)}
            </select>
          </div>

          <h2>Results <Badge kind="auto">automated</Badge></h2>
          <Table
            rows={run.summary.map((s) => ({ ...s, id: s.model }))}
            columns={[
              { key: 'model', title: 'Model' },
              { key: 'acc', title: 'Answer accuracy', render: (s) => <Bar value={s['answer accuracy']} label={pct(s['answer accuracy'])} /> },
              { key: 'hit', title: 'Retrieval hit', align: 'right', render: (s) => pct(s['retrieval hit rate']) },
              { key: 'ref', title: 'Correct refusals', align: 'right', render: (s) => pct(s['correct refusals']) },
              { key: 'rel', title: 'Relevance', align: 'right', render: (s) => pct(s.relevance) },
              { key: 'faith', title: 'Faithfulness', align: 'right', render: (s) => pct(s.faithfulness) },
              { key: 'time', title: 'Median time', align: 'right', render: (s) => (s['median time (s)'] == null ? '–' : `${s['median time (s)'].toFixed(1)} s`) },
              { key: 'nums', title: 'Numbers not in context', align: 'right', render: (s) => s['numbers not in context'] },
            ]} />

          <h2>Findings from this run</h2>
          <ul className="findings">{run.findings.map((f, i) => <li key={i}><Text>{f}</Text></li>)}</ul>

          <h2>Per question</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr><th>Question</th>{run.summary.map((s) => <th key={s.model} className="center">{s.model}</th>)}</tr>
              </thead>
              <tbody>
                {run.questions.map((q) => (
                  <Fragment key={q.id}>
                    <tr className="clickable" onClick={() => setOpenQuestion(openQuestion === q.id ? null : q.id)}>
                      <td><b>{q.id}</b> {q.question}{q.kind === 'out_of_scope' && <span className="muted"> (must refuse)</span>}</td>
                      {run.summary.map((s) => {
                        const r = q.results[s.model]
                        return <td key={s.model} className="center">{r ? <span className={`pill ${r.pass ? 'pass' : 'fail'}`}>{r.pass ? 'pass' : 'fail'}</span> : '–'}</td>
                      })}
                    </tr>
                    {openQuestion === q.id && (
                      <tr className="answers-row">
                        <td colSpan={run.summary.length + 1}>
                          {run.summary.map((s) => q.results[s.model] && (
                            <div key={s.model} className="answer-box">
                              <b>{s.model}</b> <span className="muted">{q.results[s.model].latency_s} s</span>
                              <p>{q.results[s.model].answer}</p>
                            </div>
                          ))}
                        </td>
                      </tr>
                    )}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted">Click a question to read the answers each model gave.</p>

          <details>
            <summary>Settings used in this run</summary>
            <pre>{JSON.stringify(run.config, null, 2)}</pre>
          </details>
        </>
      )}
    </div>
  )
}
