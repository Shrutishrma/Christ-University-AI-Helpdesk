import { useEffect, useState } from 'react'
import { api } from './api'
import { Icon } from './components'
import { useChatHistory } from './history'
import { CommandMenu, useRipple, useTheme } from './interactive'
import Chat from './pages/Chat'
import Compare from './pages/Compare'
import Evaluation from './pages/Evaluation'
import Monitoring from './pages/Monitoring'
import Knowledge from './pages/Knowledge'
import Architecture from './pages/Architecture'
import Peft from './pages/Peft'

const PAGES = [
  { id: 'chat', label: 'Chat', short: 'Chat', icon: 'chat' },
  { id: 'compare', label: 'Compare models', short: 'Compare', icon: 'compare' },
  { id: 'evaluation', label: 'Evaluation', short: 'Evaluate', icon: 'evaluation' },
  { id: 'monitoring', label: 'Monitoring', short: 'Monitor', icon: 'monitoring' },
  { id: 'knowledge', label: 'Knowledge base', short: 'Library', icon: 'knowledge' },
  { id: 'peft', label: 'PEFT Lab', short: 'PEFT', icon: 'spark' },
  { id: 'architecture', label: 'Architecture', short: 'Design', icon: 'flow' },
]

// The browser may block storage (private windows); the layout must still work.
const readCollapsed = () => {
  try { return localStorage.getItem('nav-collapsed') === '1' } catch { return false }
}

export default function App() {
  const [page, setPage] = useState('chat')
  const [collapsed, setCollapsed] = useState(readCollapsed)
  const [status, setStatus] = useState(null)
  const [serverError, setServerError] = useState(null)
  const [model, setModel] = useState('Gemma 3 (1B)')
  const [settings, setSettings] = useState({ top_k: 4, max_distance: 0.75 })
  const { list, currentId, messages, setMessages, openChat, startChat, removeChat } = useChatHistory()

  const [theme, toggleTheme] = useTheme()
  const [menu, setMenu] = useState(false)
  const [pending, setPending] = useState(null)  // question chosen in the command menu
  useRipple()

  useEffect(() => {
    const onKey = (event) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); setMenu((m) => !m) }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const refreshStatus = () =>
    api.status().then((s) => { setStatus(s); setServerError(null) }).catch((e) => setServerError(e.message))

  useEffect(() => {
    api.status().then((s) => { setSettings(s.defaults); setStatus(s) }).catch((e) => setServerError(e.message))
  }, [])

  // poll faster while the knowledge base is being indexed
  useEffect(() => {
    const timer = setInterval(refreshStatus, status?.indexing ? 4000 : 20000)
    return () => clearInterval(timer)
  }, [status?.indexing])

  const toggleNav = () => {
    setCollapsed(!collapsed)
    try { localStorage.setItem('nav-collapsed', collapsed ? '0' : '1') } catch { /* not remembered */ }
  }

  const allModels = status ? [...status.models, ...(status.peft_models ?? [])] : [{ name: model, installed: true }]
  const selected = status && allModels.find((m) => m.name === model)
  const common = { status, model, settings, refreshStatus }
  const newChat = () => { startChat(); setPage('chat') }
  const showChat = (id) => { openChat(id); setPage('chat') }

  const [tone, state] = serverError ? ['red', 'Server not reachable']
    : !status ? ['grey', 'Connecting…']
    : status.ollama_error ? ['red', 'Ollama not running']
    : selected?.installed ? ['green', 'Ready · runs locally']
    : ['amber', 'Not downloaded']

  const commands = [
    ...PAGES.map((p) => ({ label: `Go to ${p.label}`, icon: p.icon, run: () => setPage(p.id) })),
    { label: 'New chat', icon: 'plus', run: newChat },
    { label: `Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`, icon: theme === 'dark' ? 'sun' : 'moon', run: toggleTheme },
    ...(messages.length ? [{ label: 'Delete current chat', icon: 'trash', run: () => removeChat(currentId) }] : []),
    ...list.map((c) => ({ id: c.id, label: `Open chat: ${c.title}`, icon: 'chat', run: () => showChat(c.id) })),
  ]
  const ask = (question) => { setPending(question); setPage('chat') }

  const missing = status && !status.ollama_error
    ? [selected && !selected.installed && !status.peft_models?.includes(selected) && selected.tag, !status.embedding.installed && status.embedding.tag].filter(Boolean)
    : []

  return (
    <div className={`app ${collapsed ? 'collapsed' : ''}`}>
      <aside className="rail">
        <button className="icon-btn rail-toggle" onClick={toggleNav} aria-expanded={!collapsed}
                aria-label={collapsed ? 'Expand navigation' : 'Collapse navigation'}>
          <Icon name="menu" size={22} />
        </button>
        <button className="fab" onClick={newChat} title="New chat">
          <Icon name="plus" size={20} /> <span className="rail-text">New chat</span>
        </button>

        <nav aria-label="Main">
          {PAGES.map((p) => (
            <button key={p.id} className={`nav-item ${page === p.id ? 'active' : ''}`} onClick={() => setPage(p.id)}
                    aria-current={page === p.id ? 'page' : undefined} title={p.label}>
              <span className="nav-icon"><Icon name={p.icon} size={20} /></span>
              <span className="rail-text">{p.label}</span>
              <span className="short-text">{p.short}</span>
            </button>
          ))}
        </nav>

        {list.length > 0 && (
          <div className="history rail-text">
            <strong>Recent chats</strong>
            {list.map((c) => (
              <div key={c.id} className={`history-item ${c.id === currentId ? 'active' : ''}`}>
                <button className="history-open" onClick={() => showChat(c.id)} title={c.title}>{c.title}</button>
                <button className="icon-button" onClick={() => removeChat(c.id)} aria-label={`Delete chat: ${c.title}`}><Icon name="trash" size={14} /></button>
              </div>
            ))}
          </div>
        )}

        <div className="rail-footer rail-text">
          <strong>Knowledge base</strong>
          <span>{status ? `${status.knowledge_base.documents} documents · ${status.knowledge_base.passages} passages` : '–'}</span>
          {status?.indexing && <span>Indexing new files…</span>}
        </div>
      </aside>

      <div className="content">
        <header className="topbar">
          <span className="brand-mark"><Icon name="logo" size={22} /></span>
          <div className="brand">
            <span className="brand-name">Christ University</span>
            <span className="brand-product">Student Helpdesk</span>
          </div>
          <div className="topbar-end">
            <button className="icon-btn" onClick={() => setMenu(true)} aria-label="Command menu" title="Command menu (Ctrl+K)"><Icon name="search" size={20} /></button>
            <button className="icon-btn" onClick={toggleTheme} aria-label="Switch theme" title="Switch theme"><Icon name={theme === 'dark' ? 'sun' : 'moon'} size={20} /></button>
            <span className="status-chip" role="status" title={state}>
              <i className={`dot ${tone}`} /><span>{state}</span>
            </span>
            <select className="model-select" aria-label="Language model" value={model} onChange={(e) => setModel(e.target.value)}>
              {allModels.map((m) => (
                <option key={m.name} value={m.name}>{m.installed ? m.name : `${m.name} (not installed)`}</option>
              ))}
            </select>
            <button className="icon-btn mobile-new" onClick={newChat} aria-label="New chat"><Icon name="plus" size={20} /></button>
          </div>
          {status?.indexing && <div className="linear-progress" role="progressbar" aria-label="Indexing new files" />}
        </header>

        {serverError && <div className="notice banner">{serverError}</div>}
        {missing.length > 0 && (
          <div className="notice banner">
            Model download needed: {missing.map((tag) => <code key={tag}>ollama pull {tag}</code>)}
          </div>
        )}

        {/* key: every page starts scrolled to the top */}
        <main key={page}>
          {page === 'chat' && <Chat key={currentId} {...common} messages={messages} setMessages={setMessages} pending={pending} clearPending={() => setPending(null)} />}
          {page === 'compare' && <Compare {...common} />}
          {page === 'evaluation' && <Evaluation {...common} />}
          {page === 'monitoring' && <Monitoring />}
          {page === 'knowledge' && <Knowledge {...common} setSettings={setSettings} />}
          {page === 'peft' && <Peft {...common} />}
          {page === 'architecture' && <Architecture />}
        </main>
        <CommandMenu open={menu} onClose={() => setMenu(false)} commands={commands} onAsk={ask} />
      </div>
    </div>
  )
}
