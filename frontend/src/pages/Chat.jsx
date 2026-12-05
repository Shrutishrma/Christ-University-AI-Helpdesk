import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { Icon, Notice, Sources, Text } from '../components'
import { useTyping } from '../interactive'

const SUGGESTIONS = [
  ['Examinations', 'What attendance do I need for the mid semester exam?'],
  ['Attendance', 'What attendance is needed for the end semester exam?'],
  ['Scholarships', 'How can I apply for a scholarship?'],
  ['Payments', 'What is the online payment refund policy?'],
  ['Placements', 'What support does the placement centre offer?'],
  ['Health', 'What are the health centre timings?'],
]

function Avatar() {
  return <span className="avatar" aria-hidden="true"><Icon name="spark" size={18} /></span>
}

function Thinking({ model }) {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(timer)
  }, [])
  return (
    <div className="assistant">
      <Avatar />
      <div className="assistant-body">
        <div className="thinking">{model} is answering… {seconds}s · a small model on a CPU takes 20–40 s</div>
        <div className="shimmer" aria-hidden="true"><i /><i /><i /></div>
      </div>
    </div>
  )
}

function Assistant({ msg, onTyped, onRetry, onVote }) {
  const vote = msg.vote ?? 0
  const [copied, setCopied] = useState(false)
  const [text, typed] = useTyping(msg.content ?? '', msg.fresh, onTyped)
  const copy = () => navigator.clipboard.writeText(msg.content).then(() => {
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }).catch(() => {})
  const rate = (value) => {
    const next = vote === value ? 0 : value
    onVote(next)
    if (next) api.feedback(msg.id, next).catch(() => onVote(0))
  }
  return (
    <div className="assistant">
      <Avatar />
      <div className="assistant-body">
        {msg.error ? <Notice>{msg.error}</Notice> : <div className={`answer ${typed ? '' : 'typing'}`} onClick={onTyped} title={typed ? undefined : 'Click to show the full answer'}><Text>{text}</Text></div>}
        <Sources chunks={msg.chunks} />
        <div className="answer-footer">
          {!msg.error && msg.id && (
            <div className="votes">
              <button className={`icon-btn ${vote === 1 ? 'on' : ''}`} onClick={() => rate(1)} aria-label="Helpful" aria-pressed={vote === 1}><Icon name="up" size={16} /></button>
              <button className={`icon-btn ${vote === -1 ? 'on' : ''}`} onClick={() => rate(-1)} aria-label="Not helpful" aria-pressed={vote === -1}><Icon name="down" size={16} /></button>
            </div>
          )}
          {!msg.error && msg.content && (
            <button className="icon-btn" onClick={copy} aria-label="Copy answer" title="Copy"><Icon name="copy" size={16} /></button>
          )}
          <button className="icon-btn" onClick={onRetry} aria-label="Ask again" title="Ask again"><Icon name="retry" size={16} /></button>
          {copied && <span className="meta" role="status">Copied</span>}
          <span className="meta">{msg.model}{msg.latency_s ? ` · ${msg.latency_s} s` : ''}</span>
        </div>
      </div>
    </div>
  )
}

export default function Chat({ model, settings, messages, setMessages, pending, clearPending }) {
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const end = useRef(null)
  const box = useRef(null)
  const request = useRef(null)
  const [topic, setTopic] = useState('All')

  useEffect(() => {
    if (pending) { clearPending(); send(pending) }
  }, [pending])

  // "/" jumps to the question box
  useEffect(() => {
    const onKey = (event) => {
      if (event.key === '/' && !/INPUT|TEXTAREA|SELECT/.test(event.target.tagName)) { event.preventDefault(); box.current.focus() }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const finishTyping = (index) => setMessages((all) => all.map((m, i) => (i === index ? { ...m, fresh: false } : m)))

  useEffect(() => {
    if (messages.length || busy) end.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, busy])

  // the input grows with its text (the maximum height is set in CSS)
  useEffect(() => {
    box.current.style.height = 'auto'
    box.current.style.height = `${box.current.scrollHeight}px`
  }, [input])

  const saveVote = (index, vote) => setMessages((all) => all.map((m, i) => (i === index ? { ...m, vote } : m)))

  async function send(text) {
    const question = text.trim()
    if (!question || busy) return
    setInput('')
    setBusy(true)
    setMessages((m) => [...m, { role: 'user', content: question }])
    try {
      request.current = new AbortController()
      const reply = await api.chat({ question, model, ...settings }, request.current.signal)
      setMessages((m) => [...m, { role: 'assistant', fresh: true, question, ...reply }])
    } catch (error) {
      const message = request.current.signal.aborted ? 'Stopped. Press “Ask again” to retry.' : error.message
      setMessages((m) => [...m, { role: 'assistant', model, question, error: message, chunks: [] }])
    } finally {
      setBusy(false)
    }
  }

  const onKey = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); send(input) }
  }

  const empty = messages.length === 0

  return (
    <div className="chat">
      <div className="chat-scroll">
        {empty ? (
          <div className="welcome">
            <h1><span>Hello, student.</span><br />How can we help you today?</h1>
            <p>Ask about admissions, academics, examinations and attendance, fees and scholarships, placements,
              student services or IT support.</p>
            <div className="topics" role="group" aria-label="Filter suggestions">
              {['All', ...SUGGESTIONS.map(([name]) => name)].map((name) => (
                <button key={name} className={topic === name ? 'on' : ''} aria-pressed={topic === name} onClick={() => setTopic(name)}>{name}</button>
              ))}
            </div>
            <div className="suggestions" key={topic}>
              {SUGGESTIONS.filter(([name]) => topic === 'All' || name === topic).map(([name, question]) => (
                <button key={question} onClick={() => send(question)}>
                  <small>{name}</small>
                  <span>{question}</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg, i) => msg.role === 'user'
            ? <div key={i} className="user-msg">{msg.content}</div>
            : <Assistant key={i} msg={msg} onTyped={() => finishTyping(i)} onRetry={() => send(msg.question)} onVote={(vote) => saveVote(i, vote)} />)
        )}
        {busy && <Thinking model={model} />}
        <div ref={end} />
      </div>
      <div className="composer-area">
        <form className="composer" onSubmit={(e) => { e.preventDefault(); send(input) }}>
          <textarea ref={box} rows={1} value={input} placeholder="Ask a question about Christ University…"
                    aria-label="Your question" onChange={(e) => setInput(e.target.value)} onKeyDown={onKey} />
          {busy ? (
            <button key="stop" className="primary send" type="button" onClick={() => request.current.abort()} aria-label="Stop waiting" title="Stop waiting">
              <Icon name="stop" size={18} />
            </button>
          ) : (
            <button key="send" className="primary send" type="submit" disabled={!input.trim()} aria-label="Send">
              <Icon name="send" size={18} />
            </button>
          )}
        </form>
        <p className="disclaimer">Answers come from a local model using official university documents. Check the sources shown. Ctrl+K for commands.</p>
      </div>
    </div>
  )
}
