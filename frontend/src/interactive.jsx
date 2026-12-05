// Browser-side interactivity: theme switch, click ripple, typing effect, count-up numbers and the command menu.
import { useEffect, useRef, useState } from 'react'
import { Icon } from './components'

const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

export function useTheme() {
  const [theme, setTheme] = useState(() => {
    try {
      const saved = localStorage.getItem('theme')
      if (saved) return saved
    } catch { /* storage blocked */ }
    return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
  })
  useEffect(() => { document.documentElement.dataset.theme = theme }, [theme])
  const toggle = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    setTheme(next)
    try { localStorage.setItem('theme', next) } catch { /* not remembered */ }
  }
  return [theme, toggle]
}

// A circle spreads from the click point. It is drawn in a separate layer so no button layout changes.
export function useRipple() {
  useEffect(() => {
    const ripple = (event) => {
      const button = event.target.closest?.('button')
      if (!button || button.disabled || reducedMotion()) return
      const box = button.getBoundingClientRect()
      const layer = document.createElement('span')
      layer.className = 'ripple'
      Object.assign(layer.style, { left: `${box.left}px`, top: `${box.top}px`, width: `${box.width}px`,
        height: `${box.height}px`, borderRadius: getComputedStyle(button).borderRadius, color: getComputedStyle(button).color })
      const dot = document.createElement('i')
      const size = Math.max(box.width, box.height) * 2
      Object.assign(dot.style, { width: `${size}px`, height: `${size}px`,
        left: `${event.clientX - box.left - size / 2}px`, top: `${event.clientY - box.top - size / 2}px` })
      layer.append(dot)
      // inside an open dialog the ripple must live in the dialog to be visible
      ;(button.closest('dialog') ?? document.body).append(layer)
      setTimeout(() => layer.remove(), 550)
    }
    document.addEventListener('pointerdown', ripple)
    return () => document.removeEventListener('pointerdown', ripple)
  }, [])
}

// Reveals a new answer word by word. Returns [visible text, finished].
export function useTyping(text = '', active, onDone) {
  const words = useRef(text.split(/(?<=\s)/))
  const [count, setCount] = useState(active && !reducedMotion() ? 0 : words.current.length)
  const done = count >= words.current.length
  useEffect(() => {
    if (done) { if (active) onDone?.(); return }
    const timer = setTimeout(() => setCount((c) => c + 2), 40)
    return () => clearTimeout(timer)
  }, [count, done])
  return [done ? text : words.current.slice(0, count).join(''), done]
}

// "27.4 s" counts up from 0.0 s to 27.4 s. Values without a number are shown as they are.
export function CountUp({ value }) {
  const match = String(value).match(/^(\d+(?:\.(\d+))?)(.*)$/)
  const [progress, setProgress] = useState(reducedMotion() ? 1 : 0)
  useEffect(() => {
    if (progress >= 1) return
    const frame = requestAnimationFrame(() => setProgress((p) => Math.min(1, p + 0.035)))
    return () => cancelAnimationFrame(frame)
  }, [progress])
  if (!match) return value
  const eased = 1 - (1 - progress) ** 3
  return (+match[1] * eased).toFixed(match[2]?.length ?? 0) + match[3]
}

// Ctrl+K menu: jump to a page, run an action, or type a question and ask it directly.
export function CommandMenu({ open, onClose, commands, onAsk }) {
  const dialog = useRef(null)
  const [query, setQuery] = useState('')
  const [index, setIndex] = useState(0)

  useEffect(() => {
    if (open) { setQuery(''); setIndex(0); dialog.current.showModal() } else dialog.current.close()
  }, [open])

  const text = query.trim()
  const shown = commands.filter((c) => c.label.toLowerCase().includes(text.toLowerCase()))
  if (text) shown.push({ label: `Ask: “${text}”`, icon: 'send', run: () => onAsk(text) })

  const run = (command) => { onClose(); command.run() }
  const onKey = (event) => {
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      setIndex((i) => (i + (event.key === 'ArrowDown' ? 1 : -1) + shown.length) % shown.length)
    } else if (event.key === 'Enter' && shown[index]) { event.preventDefault(); run(shown[index]) }
  }

  return (
    <dialog ref={dialog} className="command" onClose={onClose} onClick={(e) => e.target === dialog.current && onClose()}>
      <input autoFocus value={query} onKeyDown={onKey} placeholder="Search commands or type a question…"
             aria-label="Command or question" onChange={(e) => { setQuery(e.target.value); setIndex(0) }} />
      <div className="command-list">
        {shown.map((c, i) => (
          <button key={c.id ?? c.label} className={i === index ? 'selected' : ''} onMouseMove={() => setIndex(i)} onClick={() => run(c)}>
            <Icon name={c.icon} size={18} /> {c.label}
          </button>
        ))}
      </div>
    </dialog>
  )
}
