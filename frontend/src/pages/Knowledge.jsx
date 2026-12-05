import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { Icon, Notice, PageHeader, Table } from '../components'

export default function Knowledge({ status, settings, setSettings, refreshStatus }) {
  const [docs, setDocs] = useState([])
  const [filter, setFilter] = useState('')
  const [message, setMessage] = useState(null)
  const [error, setError] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [dragging, setDragging] = useState(false)
  const input = useRef(null)

  const load = useCallback(() => api.documents().then(setDocs).catch((e) => setError(e.message)), [])
  useEffect(() => { load() }, [load, status?.knowledge_base.passages])

  async function upload(files) {
    if (!files.length) return
    setUploading(true); setError(null); setMessage(null)
    try {
      const results = await api.upload([...files])
      const failed = results.filter((r) => r.error)
      setMessage(results.filter((r) => !r.error).map((r) => `${r.file}: ${r.passages} passages added`).join(' · '))
      if (failed.length) setError(failed.map((r) => `${r.file}: ${r.error}`).join(' · '))
      await load(); refreshStatus()
    } catch (e) { setError(e.message) }
    setUploading(false)
  }

  async function remove(doc) {
    if (!window.confirm(`Remove "${doc.title}" from the knowledge base? The file is deleted from data/knowledge_base.`)) return
    try { await api.removeDocument(doc.file); await load(); refreshStatus() } catch (e) { setError(e.message) }
  }

  const shown = docs.filter((d) => (d.title + d.file).toLowerCase().includes(filter.toLowerCase()))

  return (
    <div className="page">
      <PageHeader title="Knowledge base">
        The documents the assistant is allowed to answer from. A new circular or policy added here is split into
        passages, embedded locally and searchable straight away, and it is cited like any other source.
      </PageHeader>

      {Object.entries(status?.index_errors ?? {}).map(([file, text]) => <Notice key={file}>{file}: {text}</Notice>)}

      <div className={`dropzone ${dragging ? 'drag' : ''}`}
           onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
           onDragLeave={() => setDragging(false)}
           onDrop={(e) => { e.preventDefault(); setDragging(false); upload(e.dataTransfer.files) }}>
        <Icon name="upload" size={22} />
        <div>
          <strong>{uploading ? 'Embedding and indexing…' : 'Add documents'}</strong>
          <p>Drop PDF, DOCX or TXT files here, or <button className="link" onClick={() => input.current.click()}>browse</button>.</p>
        </div>
        <input ref={input} type="file" multiple hidden accept=".pdf,.docx,.txt"
               onChange={(e) => { upload([...e.target.files]); e.target.value = '' }} />
      </div>
      {message && <p className="success">{message}</p>}
      {error && <Notice>{error}</Notice>}

      <div className="toolbar">
        <input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filter documents…" />
        <button onClick={() => api.rescan().then(refreshStatus)}>Re-scan folder</button>
      </div>
      <Table
        rows={shown.map((d) => ({ ...d, id: d.file }))}
        empty="No documents indexed yet. Add files above or copy them into data/knowledge_base."
        columns={[
          { key: 'title', title: 'Document' },
          { key: 'file', title: 'File' },
          { key: 'passages', title: 'Passages', align: 'right' },
          { key: 'x', title: '', align: 'right', render: (d) => (
            <button className="icon-button" onClick={() => remove(d)} aria-label={`Remove ${d.title}`}><Icon name="trash" size={16} /></button>) },
        ]} />

      <h2>Retrieval settings</h2>
      <div className="card settings">
        <label className="slider wide">
          <span>Passages retrieved per question</span>
          <input type="range" min="1" max="8" value={settings.top_k}
                 onChange={(e) => setSettings({ ...settings, top_k: +e.target.value })} />
          <b>{settings.top_k}</b>
        </label>
        <label className="slider wide">
          <span>Maximum distance (lower = stricter relevance)</span>
          <input type="range" min="0.2" max="0.9" step="0.05" value={settings.max_distance}
                 onChange={(e) => setSettings({ ...settings, max_distance: +e.target.value })} />
          <b>{settings.max_distance.toFixed(2)}</b>
        </label>
        <p className="muted">Passages farther away than this are dropped. If none remain, the assistant says the
          information is not available instead of guessing. These settings apply to Chat, Compare and Evaluation.</p>
      </div>
    </div>
  )
}
