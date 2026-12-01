// Every call to the FastAPI backend lives here.
// Vite forwards "/api/..." to the backend (see vite.config.js).

const OFFLINE = "Can't reach the MemoryMesh backend. Start everything with: python dev.py"

async function request(path, options = {}) {
  let response
  try {
    response = await fetch('/api' + path, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    })
  } catch {
    throw new Error(OFFLINE) // network error: the backend isn't running
  }
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    // The backend sends friendly messages as {"detail": "..."}.
    const message = typeof data.detail === 'string' ? data.detail : null
    throw new Error(message || (response.status >= 500 ? OFFLINE : 'That request was not valid.'))
  }
  return data
}

const post = (path, body) =>
  request(path, { method: 'POST', body: body ? JSON.stringify(body) : undefined })

// "space" is "main" (your memory) or "demo" (the guided demo's own memory).
export const api = {
  addFact: (space, sentence, source) => post(`/facts?space=${space}`, { sentence, source }),
  topics: (space) => request(`/topics?space=${space}`),
  stats: (space) => request(`/stats?space=${space}`),
  graph: (space) => request(`/graph?space=${space}`),
  ask: (space, question) => post(`/ask?space=${space}`, { question }),
  demoStatus: () => request('/demo'), // what comes next (changes nothing)
  demoNext: () => post('/demo/next'),
  reset: (space) => post(`/reset?space=${space}`),
}

// Load everything the page shows, all at once.
export async function loadEverything(space) {
  const [topics, stats, graph] = await Promise.all([
    api.topics(space),
    api.stats(space),
    api.graph(space),
  ])
  return { topics, stats, graph }
}
