// The pages behind the menu (besides Home). "My memory" and "Story mode" are
// put together in App.jsx, because they share its state; Compare and About
// are self-contained and live here.
import { useState } from 'react'
import { motion } from 'framer-motion'
import { api } from '../lib/api'
import HowItWorks from './HowItWorks'
import Results from './Results'
import { CompareCard, Thinking } from './Reply'

// Same frame for every page: a title, one line under it, then the content.
export function Page({ title, subtitle, children }) {
  return (
    <div className="mx-auto w-full max-w-6xl px-4 pb-24 pt-20 sm:px-6">
      <h1 className="title-glow text-4xl font-bold sm:text-5xl">{title}</h1>
      {subtitle && <p className="mt-2 max-w-2xl text-lg text-muted">{subtitle}</p>}
      <div className="mt-8">{children}</div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Compare: ask one question to both memories, then the benchmark.
// ---------------------------------------------------------------------------
export function ComparePage({ onGo }) {
  const [question, setQuestion] = useState('Where does Richal live?')
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function ask(e) {
    e.preventDefault()
    if (!question.trim() || busy) return
    setBusy(true)
    setError('')
    setResult(null)
    try {
      setResult(await api.compare('main', question.trim()))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Page title="Compare" subtitle="A normal memory trusts the last thing it heard. MemoryMesh decides. Same facts, two answers.">
      <section className="glass rounded-[1.75rem] p-5 sm:p-7">
        <h2 className="text-xl font-bold">Ask both memories</h2>
        <p className="mt-1 text-sm text-muted">
          Uses what you told MemoryMesh. Empty? Open <button className="text-glow underline-offset-2 hover:underline"
            onClick={() => onGo('memory')}>My memory</button> and press ↺ Reset to demo.
        </p>
        <form onSubmit={ask} className="composer mt-4 flex items-center gap-2 rounded-full py-1.5 pl-5 pr-1.5">
          <input value={question} onChange={(e) => setQuestion(e.target.value)} maxLength={500}
            aria-label="A question for both memories"
            className="min-w-0 flex-1 bg-transparent text-lg text-head placeholder:text-muted/70 focus:outline-none" />
          <button disabled={busy || !question.trim()}
            className="rounded-full bg-sea px-4 py-2 font-semibold text-ink disabled:opacity-40">Ask both</button>
        </form>
        <div className="mt-4" aria-live="polite">
          {busy && <Thinking />}
          {error && <p role="alert" className="text-bad">😵 {error}</p>}
          {result && (
            <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
              <CompareCard compare={result} />
            </motion.div>
          )}
        </div>
      </section>

      <h2 className="mb-4 mt-12 text-2xl font-bold">📊 Measured, not claimed</h2>
      <Results />
    </Page>
  )
}

// ---------------------------------------------------------------------------
// About: what it is and how it works.
// ---------------------------------------------------------------------------
const IN_SHORT = [
  ['💬', 'Tell it facts', 'In plain English: “I moved to Pune last week”. It picks out the facts by itself.'],
  ['🙋', 'Say who said it', 'You, a colleague, a website… Facts from weaker sources count for less.'],
  ['⚖️', 'It decides', 'New, updated, more detail, both true, or ignored, always with a reason.'],
  ['🕰️', 'Nothing is lost', 'Old facts move to history with dates, so it knows what was true when.'],
  ['❓', 'Ask it', '“Where did I live in 2025?” The same box takes facts and questions.'],
  ['🔒', 'Private', 'Each browser gets its own memory. No sign-up. Works without any AI key.'],
]

export function AboutPage({ onReplayIntro }) {
  return (
    <Page title="About" subtitle="MemoryMesh is a memory for AI assistants that never gets confused.">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {IN_SHORT.map(([icon, title, text]) => (
          <div key={title} className="glass rounded-3xl p-5">
            <div className="text-2xl" aria-hidden>{icon}</div>
            <h2 className="mt-2 font-semibold">{title}</h2>
            <p className="mt-1 text-sm text-muted">{text}</p>
          </div>
        ))}
      </div>

      <h2 className="mb-4 mt-12 text-2xl font-bold">How it works</h2>
      <HowItWorks />

      <footer className="mt-14 flex flex-wrap items-center justify-between gap-3 text-sm text-muted/70">
        <span>MemoryMesh · SpectoV SNH'26 · works offline, AI optional</span>
        <span className="flex gap-4">
          <button onClick={onReplayIntro} className="hover:text-head">↺ Replay intro</button>
          <a className="hover:text-head" href="/api/docs" target="_blank" rel="noreferrer">For developers (API)</a>
        </span>
      </footer>
    </Page>
  )
}
