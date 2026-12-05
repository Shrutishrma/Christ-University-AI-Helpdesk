// Thin wrapper around the FastAPI backend. Every call throws an Error with a readable message.
async function request(path, options) {
  let response
  try {
    response = await fetch('/api' + path, options)
  } catch {
    throw new Error('Cannot reach the helpdesk server. Start it with run.ps1 and reload this page.')
  }
  if (!response.ok) {
    let detail
    try { detail = (await response.json()).detail } catch { /* not JSON */ }
    throw new Error(typeof detail === 'string' ? detail : `Server error (${response.status})`)
  }
  return response.json()
}

const send = (method, path, body, signal) =>
  request(path, { method, signal, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export const api = {
  status: () => request('/status'),
  chat: (body, signal) => send('POST', '/chat', body, signal),
  compare: (body) => send('POST', '/compare', body),
  feedback: (interaction_id, vote) => send('POST', '/feedback', { interaction_id, vote }),
  rating: (body) => send('POST', '/rating', body),
  documents: () => request('/documents'),
  upload: (files) => {
    const form = new FormData()
    files.forEach((file) => form.append('files', file))
    return request('/documents', { method: 'POST', body: form })
  },
  removeDocument: (file) => request('/documents/' + encodeURIComponent(file), { method: 'DELETE' }),
  rescan: () => send('POST', '/documents/rescan', {}),
  evaluation: () => request('/evaluation'),
  runEvaluation: (body) => send('POST', '/evaluation/run', body),
  evaluationProgress: () => request('/evaluation/progress'),
  monitoring: () => request('/monitoring'),
  peft: () => request('/peft'),
  models: () => request('/models'),
}
