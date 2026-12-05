import { useState } from 'react'
import Markdown from 'react-markdown'
import { CountUp } from './interactive'

const ICONS = {
  logo: 'M22 10 12 5 2 10l10 5 10-5z M6 12v5c3 2.5 9 2.5 12 0v-5',
  chat: 'M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z',
  compare: 'M18 20V10 M12 20V4 M6 20v-6',
  evaluation: 'M9 11l3 3L22 4 M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11',
  monitoring: 'M22 12h-4l-3 9L9 3l-3 9H2',
  knowledge: 'M4 19.5A2.5 2.5 0 0 1 6.5 17H20 M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z',
  plus: 'M12 5v14 M5 12h14',
  send: 'M22 2 11 13 M22 2l-7 20-4-9-9-4z',
  up: 'M7 10v12 M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88z',
  down: 'M17 14V2 M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22a3.13 3.13 0 0 1-3-3.88z',
  upload: 'M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4 M17 8l-5-5-5 5 M12 3v12',
  trash: 'M3 6h18 M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6 M10 11v6 M14 11v6 M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2',
  menu: 'M3 12h18 M3 6h18 M3 18h18',
  spark: 'M12 3l2 6.5L20.5 12 14 14.5 12 21l-2-6.5L3.5 12 10 9.5z',
  file: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z M14 2v6h6 M8 13h8 M8 17h5',
  chevron: 'M6 9l6 6 6-6',
  flow: 'M4 3h6v6H4z M14 15h6v6h-6z M7 9v9h7 M10 6h7v9',
  search: 'M11 19a8 8 0 1 0 0-16 8 8 0 0 0 0 16z M21 21l-4.3-4.3',
  sun: 'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M12 2v2 M12 20v2 M4.9 4.9l1.4 1.4 M17.7 17.7l1.4 1.4 M2 12h2 M20 12h2 M4.9 19.1l1.4-1.4 M17.7 6.3l1.4-1.4',
  moon: 'M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z',
  copy: 'M9 9h11v11H9z M5 15H4V4h11v1',
  retry: 'M3 12a9 9 0 1 0 3-6.7L3 8 M3 3v5h5',
  stop: 'M7 7h10v10H7z',
}

export function Icon({ name, size = 18 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {ICONS[name].split(' M').map((d, i) => <path key={i} d={(i ? 'M' : '') + d} />)}
    </svg>
  )
}

export function PageHeader({ title, children }) {
  return (
    <header className="page-header">
      <h1>{title}</h1>
      {children && <p>{children}</p>}
    </header>
  )
}

export function Notice({ children }) {
  return <div className="notice" role="alert">{children}</div>
}

// "automated" (heuristic) and "human" (people) measurements are always labelled differently.
export function Badge({ kind, children }) {
  return <span className={`badge badge-${kind}`}>{children}</span>
}

export function Text({ children }) {
  return <Markdown>{children}</Markdown>
}

export function Bar({ value, max = 1, label }) {
  const width = value == null ? 0 : Math.min(100, (value / max) * 100)
  return (
    <div className="bar" title={label}>
      <div className="bar-track"><div className="bar-fill" style={{ width: `${width}%` }} /></div>
      <span>{label}</span>
    </div>
  )
}

export function Stat({ label, value }) {
  return (
    <div className="stat">
      <div className="stat-value"><CountUp value={value} /></div>
      <div className="stat-label">{label}</div>
    </div>
  )
}

export function Table({ columns, rows, empty = 'Nothing to show yet.' }) {
  const [sort, setSort] = useState(null)  // { key, direction }
  if (!rows.length) return <p className="muted">{empty}</p>
  const sortable = (key) => rows.some((r) => r[key] != null && typeof r[key] !== 'object')
  const sorted = !sort ? rows : [...rows].sort((a, b) =>
    sort.direction * String(a[sort.key] ?? '').localeCompare(String(b[sort.key] ?? ''), undefined, { numeric: true }))
  const sortBy = (key) => setSort({ key, direction: sort?.key === key ? -sort.direction : 1 })
  return (
    <div className="table-wrap">
      <table>
        <thead><tr>{columns.map((c) => (
          <th key={c.key} className={c.align} aria-sort={sort?.key !== c.key ? undefined : sort.direction === 1 ? 'ascending' : 'descending'}>
            {sortable(c.key) ? <button className="sort" onClick={() => sortBy(c.key)}>{c.title} {sort?.key === c.key ? (sort.direction === 1 ? '↑' : '↓') : '↕'}</button> : c.title}
          </th>))}</tr></thead>
        <tbody>
          {sorted.map((row, i) => (
            <tr key={row.id ?? i}>
              {columns.map((c) => <td key={c.key} className={c.align}>{c.render ? c.render(row) : row[c.key] ?? '–'}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const clean = (text) => text.replace(/\s+/g, ' ').trim()

// Source chips (document and page) plus expandable passage cards, so every answer can be checked.
export function Sources({ chunks }) {
  const [open, setOpen] = useState(false)
  if (!chunks?.length) return null
  const labels = [...new Set(chunks.map((c) => c.label))]
  return (
    <div className="sources">
      <div className="chips">
        {labels.map((label) => <span key={label} className="chip"><Icon name="file" size={14} />{label}</span>)}
        <button className={`link expander ${open ? 'open' : ''}`} onClick={() => setOpen(!open)} aria-expanded={open}>
          {open ? 'Hide passages' : 'View retrieved passages'} <Icon name="chevron" size={14} />
        </button>
      </div>
      {open && (
        <ol className="passages">
          {chunks.map((c, i) => (
            <li key={i}>
              <div className="passage-meta"><span className="passage-index">{i + 1}</span>{c.label} · distance {c.distance}</div>
              <p>{clean(c.text).slice(0, 450)}{clean(c.text).length > 450 ? '…' : ''}</p>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
