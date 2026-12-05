import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { Notice, PageHeader, Stat, Table, Text } from '../components'

const pct = (v) => (v == null ? '–' : `${Math.round(v * 100)}%`)

// Training loss per optimizer step (line) and validation loss per epoch (dots), exactly as logged.
function LossChart({ history }) {
  const steps = history.steps
  const perEpoch = steps.filter((s) => s.epoch === 1).length
  const checks = history.validation.map((v) => ({ step: Math.min(v.epoch * perEpoch, steps.length), loss: v.loss }))
  const top = Math.max(...steps.map((s) => s.loss), ...checks.map((c) => c.loss)) * 1.05
  const x = (step) => 46 + (step / steps.length) * 640
  const y = (loss) => 210 - (loss / top) * 190
  return (
    <figure className="chart">
      <svg viewBox="0 0 700 240" role="img" aria-label="Training and validation loss">
        {[0, 0.25, 0.5, 0.75, 1].map((f) => (
          <g key={f}>
            <line x1="46" x2="686" y1={y(f * top)} y2={y(f * top)} className="grid" />
            <text x="40" y={y(f * top) + 4} textAnchor="end">{(f * top).toFixed(1)}</text>
          </g>
        ))}
        <polyline className="train" points={steps.map((s) => `${x(s.step)},${y(s.loss)}`).join(' ')} />
        {steps.map((s) => <circle key={s.step} cx={x(s.step)} cy={y(s.loss)} r="6" className="hit"><title>{`Step ${s.step}: training loss ${s.loss}`}</title></circle>)}
        {checks.map((c) => <circle key={c.step} cx={x(c.step)} cy={y(c.loss)} r="5" className="validation"><title>{`Validation loss ${c.loss}`}</title></circle>)}
        <text x="366" y="234" textAnchor="middle">optimizer step (1 to {steps.length})</text>
      </svg>
      <figcaption><span className="key line" /> Training loss <span className="key dotkey" /> Validation loss ({history.validation.map((v) => v.loss).join(' → ')})</figcaption>
    </figure>
  )
}

export default function Peft({ settings }) {
  const [data, setData] = useState(null)
  const [progress, setProgress] = useState(null)
  const [error, setError] = useState(null)

  const load = useCallback(() => api.peft().then(setData).catch((e) => setError(e.message)), [])
  useEffect(() => { load(); api.evaluationProgress().then((s) => s.running && setProgress(s)).catch(() => {}) }, [load])

  useEffect(() => {
    if (!progress?.running) return
    const timer = setInterval(() => api.evaluationProgress().then((s) => {
      setProgress(s.running ? s : null)
      if (!s.running) { if (s.error) setError(s.error); load() }
    }).catch((e) => setError(e.message)), 3000)
    return () => clearInterval(timer)
  }, [progress?.running, load])

  if (!data) return <div className="page">{error ? <Notice>{error}</Notice> : <p className="muted">Loading…</p>}</div>

  const { training: t, dataset, comparison, models } = data
  const names = Object.keys(models)
  const ready = names.every((n) => models[n])
  const start = () => { setError(null); api.runEvaluation({ models: names, ...settings }).then(setProgress).catch((e) => setError(e.message)) }
  const metrics = comparison && [
    ['Answer accuracy', 'answer accuracy', pct], ['Correct refusals', 'correct refusals', pct],
    ['Relevance (question words covered)', 'relevance', pct], ['Faithfulness (words found in context)', 'faithfulness', pct],
    ['Retrieval hit rate', 'retrieval hit rate', pct], ['Numbers not in context', 'numbers not in context', (v) => v],
    ['Median response time', 'median time (s)', (v) => (v == null ? '–' : `${v.toFixed(1)} s`)], ['Errors', 'errors', (v) => v],
  ]
  const of = (name) => comparison.summary.find((s) => s.model === name) ?? {}

  return (
    <div className="page">
      <PageHeader title="PEFT Lab">LoRA fine-tuning of Gemma 3 1B, used inside the hybrid LLM + RAG pipeline. All figures are read from the training run and stored evaluations.</PageHeader>

      {!t ? <Notice>No training run recorded yet. Run finetune/train_lora.py.</Notice> : (
        <>
          {!t.finished && <Notice>Training stopped early: {t.completed_epochs} of {t.config.epochs} epochs completed.</Notice>}
          <div className="stats">
            <Stat label="Total parameters" value={t.parameters.total.toLocaleString('en-US')} />
            <Stat label="Trainable parameters" value={t.parameters.trainable.toLocaleString('en-US')} />
            <Stat label="Trainable share" value={`${t.parameters.trainable_percent}%`} />
            <Stat label="Adapter size" value={data.adapter_mb == null ? '–' : `${data.adapter_mb} MB`} />
          </div>

          <h2>Training configuration</h2>
          <Table rows={[
            ['Base model', t.base_model], ['Method', t.method], ['LoRA rank', t.config.lora_r], ['LoRA alpha', t.config.lora_alpha],
            ['LoRA dropout', t.config.lora_dropout], ['Target modules', t.config.target_modules.join(', ')],
            ['Learning rate', t.config.learning_rate], ['Epochs', `${t.completed_epochs} of ${t.config.epochs}`],
            ['Batch size × accumulation', `${t.config.batch_size} × ${t.config.gradient_accumulation}`], ['Optimizer steps', t.optimizer_steps],
            ['Training / validation examples', `${t.data.train} / ${t.data.validation}`], ['Final-epoch training loss', t.final_train_loss],
            ['Training time', `${Math.round(t.training_seconds / 60)} minutes`],
            ['Hardware', `CPU only, ${t.hardware.ram_gb} GB RAM, ${t.hardware.precision}, peak ${t.hardware.peak_process_ram_gb} GB`],
            ['Date', t.date.replace('T', ' ')],
          ].map(([setting, value]) => ({ id: setting, setting, value }))}
            columns={[{ key: 'setting', title: 'Setting' }, { key: 'value', title: 'Value' }]} />

          <h2>Training loss</h2>
          <LossChart history={t.history} />
        </>
      )}

      <h2>Dataset</h2>
      <p>{dataset.train} training and {dataset.validation} validation examples ({dataset.refusals} of them teach refusal). {dataset.held_out} held-out questions are used only for evaluation.</p>
      <details>
        <summary>Show sample training examples</summary>
        {dataset.samples.map((s) => <div key={s.question} className="answer-box"><b>{s.question}</b><p>{s.answer}</p><span className="muted">Context from: {s.sources.join(', ')}</span></div>)}
      </details>

      <h2>Before and after PEFT</h2>
      <p className="muted">Same Gemma weights, same retrieved passages, same prompt and greedy decoding. Only the adapter differs.</p>
      <div className="run-controls">
        <button className="primary" onClick={start} disabled={!!progress || !ready}>{comparison ? 'Run comparison again' : 'Run comparison'}</button>
        {!ready && <span className="muted">Needs the downloaded base model and a trained adapter.</span>}
      </div>
      {progress && <div className="progress"><div className="progress-track"><div style={{ width: `${progress.progress * 100}%` }} /></div><span>{progress.text}</span></div>}
      {error && <Notice>{error}</Notice>}
      {!comparison ? <p className="muted">No comparison recorded yet.</p> : (
        <>
          <p className="muted">Run {comparison.run_id}, {comparison.date.replace('T', ' ')}, {comparison.questions.length} questions.</p>
          <Table rows={metrics.map(([label, key, format]) => ({ id: label, label, before: format(of(names[0])[key]), after: format(of(names[1])[key]) }))}
                 columns={[{ key: 'label', title: 'Measure' }, { key: 'before', title: 'Before PEFT', align: 'right' }, { key: 'after', title: 'After PEFT', align: 'right' }]} />
          <h3>Questions where the result changed</h3>
          {comparison.questions.filter((q) => q.results[names[0]]?.pass !== q.results[names[1]]?.pass).map((q) => (
            <details key={q.id}>
              <summary>{q.id} {q.question} ({q.results[names[1]]?.pass ? 'fixed by the adapter' : 'broken by the adapter'})</summary>
              {names.map((n) => <div key={n} className="answer-box"><b>{n}</b><p>{q.results[n]?.answer}</p></div>)}
            </details>
          ))}
          <h3>Findings from this run</h3>
          <ul className="findings">{comparison.findings.map((f, i) => <li key={i}><Text>{f}</Text></li>)}</ul>
        </>
      )}
    </div>
  )
}
