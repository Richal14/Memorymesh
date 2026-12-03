// Every call to the FastAPI backend lives here.
// Locally, Vite forwards "/api/..." to the backend (see vite.config.js).
// Online, Vercel does the same forwarding to the server on Render (web/vercel.json).

// import.meta.env.DEV is true while running locally with `python dev.py`.
const OFFLINE = import.meta.env.DEV
  ? "Can't reach the MemoryMesh backend. Start everything with: python dev.py"
  : "Can't reach the MemoryMesh server right now. Please refresh the page in a minute."

// ---------------------------------------------------------------------------
// Private memory: this browser makes up a random ID once and keeps it.
// The backend keeps a separate memory for each ID. No sign-up, no name, no email.
// ---------------------------------------------------------------------------
const VISITOR_KEY = 'mm-visitor'
let fallbackId = null // used only if the browser blocks storage (e.g. strict private mode)

function makeId() {
  if (window.crypto?.randomUUID) return window.crypto.randomUUID()
  return Array.from({ length: 32 }, () => Math.floor(Math.random() * 16).toString(16)).join('')
}

export function visitorId() {
  try {
    let id = localStorage.getItem(VISITOR_KEY)
    if (!id || !/^[A-Za-z0-9-]{8,64}$/.test(id)) {
      id = makeId()
      localStorage.setItem(VISITOR_KEY, id)
    }
    return id
  } catch {
    fallbackId = fallbackId || makeId() // memory lasts until the page is closed
    return fallbackId
  }
}

// "Can't reach the backend" errors are marked, so callers can wait and retry
// (e.g. while the backend is still starting, or a free server is waking up).
function offlineError() {
  const error = new Error(OFFLINE)
  error.offline = true
  return error
}

// Try `load` again every `delayMs` while the backend can't be reached.
// `onWaiting(true)` is called while waiting, so the page can say "Waking up…".
// The free online server sleeps when nobody uses it and needs up to about a
// minute to wake up, so we keep trying for ~90 s (60 tries × 1.5 s). A request
// that is merely SLOW (the server is waking up and holds it) also counts as
// waiting after `slowMs`.
export async function withRetry(load, { attempts = 60, delayMs = 1500, slowMs = 2500, onWaiting = () => {} } = {}) {
  for (let attempt = 1; ; attempt++) {
    const slow = setTimeout(() => onWaiting(true), slowMs)
    try {
      const result = await load()
      clearTimeout(slow)
      onWaiting(false)
      return result
    } catch (error) {
      clearTimeout(slow)
      if (!error.offline || attempt >= attempts) { onWaiting(false); throw error }
      onWaiting(true)
      await new Promise((resolve) => setTimeout(resolve, delayMs))
    }
  }
}

async function request(path, options = {}) {
  let response
  try {
    response = await fetch('/api' + path, {
      headers: { 'Content-Type': 'application/json', 'X-Visitor-Id': visitorId() },
      ...options,
    })
  } catch {
    throw offlineError() // network error: the backend isn't running (yet)
  }
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    // The backend sends friendly messages as {"detail": "..."}.
    const message = typeof data.detail === 'string' ? data.detail : null
    if (!message && response.status >= 500) throw offlineError()
    throw new Error(message || 'That request was not valid.')
  }
  return data
}

const post = (path, body) =>
  request(path, { method: 'POST', body: body ? JSON.stringify(body) : undefined })

// "space" is "main" (your memory) or "demo" (the guided demo's own memory).
export const api = {
  health: () => request('/health'),
  addFact: (space, sentence, source) => post(`/facts?space=${space}`, { sentence, source }),
  chat: (space, message, source) => post(`/chat?space=${space}`, { message, source }),
  topicsAsOf: (space, day) => request(`/topics?space=${space}&as_of=${day}`), // time travel
  timeline: (space) => request(`/timeline?space=${space}`),
  compare: (space, question) => post(`/compare?space=${space}`, { question }), // Compare mode
  benchmark: () => request('/benchmark'), // the real benchmark run (Results page)
  topics: (space) => request(`/topics?space=${space}`),
  stats: (space) => request(`/stats?space=${space}`),
  graph: (space) => request(`/graph?space=${space}`),
  ask: (space, question) => post(`/ask?space=${space}`, { question }),
  demoStatus: () => request('/demo'), // what comes next (changes nothing)
  demoNext: () => post('/demo/next'),
  demoLoad: (space) => post(`/demo/load?space=${space}`), // "Reset to demo"
  reset: (space) => post(`/reset?space=${space}`),
  export: (space) => request(`/export?space=${space}`),
  voiceInfo: () => request('/transcribe'), // can the server turn recordings into text?
  transcribe, // a voice recording -> text (see below)
}

// Voice typing (iPhone, iPad, Firefox, Safari): send the recording itself as the
// request body, in the format the browser recorded (e.g. audio/mp4 on iPhones).
// The server turns it into text and keeps nothing.
async function transcribe(clip, type, lang) {
  let response
  try {
    response = await fetch(`/api/transcribe?lang=${encodeURIComponent(lang)}`, {
      method: 'POST',
      headers: { 'Content-Type': type, 'X-Visitor-Id': visitorId() },
      body: clip,
    })
  } catch {
    throw offlineError()
  }
  const data = await response.json().catch(() => ({}))
  if (!response.ok) {
    throw new Error(typeof data.detail === 'string' ? data.detail
      : "I couldn't turn that into words right now. Please try again, or type.")
  }
  return data
}

// "Download my memory": fetch everything and save it as a .json file.
export async function downloadMemory(space) {
  const data = await api.export(space)
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = `memorymesh-${space === 'demo' ? 'demo-' : ''}${new Date().toISOString().slice(0, 10)}.json`
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(link.href)
}

// Load everything the page shows, all at once.
export async function loadEverything(space) {
  const [topics, stats, graph, timeline] = await Promise.all([
    api.topics(space),
    api.stats(space),
    api.graph(space),
    api.timeline(space),
  ])
  return { topics, stats, graph, timeline }
}
