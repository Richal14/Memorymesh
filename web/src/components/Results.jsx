// "Proof": the benchmark results, fetched from the backend, which RUNS the
// benchmark (nothing here is typed in by hand). Two big numbers, a bar pair per
// category, and every story with what each memory answered.
import { useEffect, useRef, useState } from 'react'
import { motion, useInView } from 'framer-motion'
import { api, withRetry } from '../lib/api'
import { NEON } from '../lib/look'
import { CountUp } from './Stats'

const pct = (part, whole) => (whole ? Math.round((100 * part) / whole) : 0)

// One bar. `show` comes from the whole chart being on screen: a bar that starts
// at width 0 can't be "seen" by itself, so some bars never grew (found on a phone).
function Bar({ label, value, total, colour, show }) {
  return (
    <div className="flex items-center gap-2">
      <span className="w-28 shrink-0 text-xs text-white/55 sm:w-32">{label}</span>
      <div className="h-3 flex-1 overflow-hidden rounded-full bg-white/10"
        role="img" aria-label={`${label}: ${value} of ${total} right`}>
        <motion.div className="h-full rounded-full" style={{ background: colour }}
          initial={{ width: 0 }} animate={{ width: show ? `${pct(value, total)}%` : 0 }}
          transition={{ duration: 0.9, ease: 'easeOut' }} />
      </div>
      <span className="w-12 shrink-0 text-right text-sm tabular-nums text-white/80 sm:w-24">
        <span className="hidden sm:inline">{value}/{total} · </span>{pct(value, total)}%
      </span>
    </div>
  )
}

function Story({ result }) {
  const mesh = result.systems.memorymesh
  const naive = result.systems.naive
  const mark = (passed) => (passed ? '✅' : '❌')
  return (
    <li className="rounded-2xl bg-white/[0.04] px-4 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-semibold">{result.title}</span>
        <span className="text-sm text-white/60">
          Normal {mark(naive.passed)} · MemoryMesh {mark(mesh.passed)}
        </span>
      </div>
      <div className="mt-1 text-sm text-white/55">“{result.steps.join('” → “')}”</div>
      {mesh.checks.map((check, i) => (
        <div key={i} className="mt-1 text-sm">
          <span className="text-white/50">{check.question}. Right answer: </span>
          <span className="text-white">{check.expected}</span>
          {!naive.checks[i].passed && (
            <span style={{ color: NEON.red }}> · normal memory said: {naive.checks[i].got}</span>
          )}
          {!check.passed && (
            <span style={{ color: NEON.amber }}> · MemoryMesh said: {check.got}</span>
          )}
        </div>
      ))}
      {result.not_understood.length > 0 && (
        <div className="mt-1 text-xs text-white/40">Not understood by either: “{result.not_understood.join('”, “')}”</div>
      )}
    </li>
  )
}

export default function Results() {
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [open, setOpen] = useState(false)
  const chart = useRef(null)
  const chartSeen = useInView(chart, { once: true, amount: 0.05 })

  useEffect(() => {
    withRetry(() => api.benchmark()).then(setData).catch((e) => setError(e.message))
  }, [])

  if (error) return <p className="glass rounded-2xl px-4 py-3 text-neon-red">😵 {error}</p>
  if (!data) return <p className="glass rounded-2xl px-4 py-6 text-center text-white/50">Running the benchmark…</p>

  const total = data.scenarios
  const mesh = data.overall.memorymesh
  const naive = data.overall.naive

  return (
    <section className="glass rounded-[1.75rem] p-5 sm:p-7">
      <p className="text-white/70">
        We told <b>{total} small stories</b> full of conflicts (rumours, old news, two things true at
        once, questions about the past, knock-on effects) to two memories that got exactly the same
        facts. A <b>normal memory</b> keeps everything and trusts the newest message. MemoryMesh decides.
      </p>

      <div className="mt-5 grid gap-3 sm:grid-cols-2">
        <div className="rounded-3xl bg-white/[0.04] p-5">
          <div className="text-sm text-white/55">🗑️ Normal memory (newest message wins)</div>
          <div className="mt-1 text-5xl font-extrabold tabular-nums" style={{ color: NEON.red }}>
            <CountUp value={pct(naive, total)} />%
          </div>
          <div className="text-sm text-white/45">{naive} of {total} stories right</div>
        </div>
        <div className="rounded-3xl p-5" style={{ background: NEON.green + '14', boxShadow: `inset 0 0 0 1px ${NEON.green}55` }}>
          <div className="text-sm text-white/55">🧠 MemoryMesh (built-in rules, no AI)</div>
          <div className="mt-1 text-5xl font-extrabold tabular-nums" style={{ color: NEON.green }}>
            <CountUp value={pct(mesh, total)} />%
          </div>
          <div className="text-sm text-white/45">{mesh} of {total} stories right</div>
        </div>
      </div>

      <div ref={chart} className="mt-6 space-y-4">
        {data.categories.map((c) => (
          <div key={c.key}>
            <div className="mb-1.5 text-sm font-semibold text-white/85">{c.label}</div>
            <div className="space-y-1">
              <Bar label="Normal memory" value={c.naive} total={c.scenarios} colour={NEON.red} show={chartSeen} />
              <Bar label="MemoryMesh" value={c.memorymesh} total={c.scenarios} colour={NEON.green} show={chartSeen} />
            </div>
          </div>
        ))}
      </div>

      <p className="mt-5 text-sm text-white/55">
        The last group is on purpose: <b>hard cases</b> MemoryMesh can't handle yet (like “she” or
        “I turned 31”). We kept them in so the score shows the limits too.
      </p>

      <button onClick={() => setOpen(!open)} aria-expanded={open}
        className="mt-4 rounded-2xl bg-white/10 px-4 py-2 text-sm font-semibold hover:bg-white/15">
        {open ? 'Hide' : 'See'} all {total} stories
      </button>
      {open && (
        <ul className="mt-3 max-h-[32rem] space-y-2 overflow-y-auto pr-1">
          {data.results.map((r) => <Story key={r.id} result={r} />)}
        </ul>
      )}

      <p className="mt-4 text-xs text-white/40">
        Measured just now on this server: {data.checks} checks in {data.elapsed_ms} ms.
        Run it yourself: <code>python -m memorymesh.benchmark</code>
      </p>
    </section>
  )
}
