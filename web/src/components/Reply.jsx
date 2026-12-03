// What MemoryMesh says back, in small pieces used on several pages:
//   ResultCard   – "🔄 Updated: Richal now lives in Pune." (one per fact)
//   AnswerBubble – the answer to a question, typed out, plus "📎 Based on…"
//   CompareCard  – the same question answered by a normal memory and by MemoryMesh
//   Thinking     – three bouncing dots while waiting
import { useEffect, useRef, useState } from 'react'
import { motion } from 'framer-motion'
import { NEON, neonFor } from '../lib/look'

// Typing effect for answers. Screen readers get the full text at once
// (the typed letters are hidden from them), so nothing is read twice.
function Typewriter({ text, instant, onDone }) {
  const [count, setCount] = useState(instant ? text.length : 0)
  const finished = useRef(false)
  useEffect(() => {
    if (count >= text.length) {
      if (!finished.current) { finished.current = true; onDone?.() }
      return
    }
    const timer = setTimeout(() => setCount((c) => c + 1), 16)
    return () => clearTimeout(timer)
  }, [count, text, onDone])
  return (
    <>
      <span className="sr-only">{text}</span>
      <span aria-hidden>
        {text.slice(0, count)}
        {count < text.length && <span className="caret" />}
      </span>
    </>
  )
}

export function ResultCard({ result }) {
  const colour = neonFor(result.card.colour)
  return (
    <div className="glass rounded-3xl px-5 py-4"
      style={{ borderColor: colour + '66', background: colour + '12', boxShadow: `0 0 30px ${colour}1f` }}>
      <div className="text-lg font-semibold" style={{ color: colour }}>
        {result.card.icon} {result.card.title}
      </div>
      <div className="mt-0.5 text-head/90">{result.card.detail}</div>
      {/* How the sentence was understood: by AI, the built-in patterns, or kept as a note. */}
      {result.read_by && (
        <div className="mt-1.5 text-xs text-muted/80">
          {result.understood_by === 'ai' ? '🤖' : result.understood_by === 'note' ? '📝' : '⚙️'} {result.read_by}
        </div>
      )}
      {result.warnings?.map((w) => (
        <div key={w.memory_id} className="mt-2 rounded-xl px-3 py-1.5 text-sm font-semibold"
          style={{ background: NEON.review + '1f', color: NEON.review }} role="alert">
          {w.message}
        </div>
      ))}
    </div>
  )
}

export function AnswerBubble({ answer, instant }) {
  const [typed, setTyped] = useState(instant)
  return (
    // id="answer": the background network sends its light pulses here.
    <div id="answer" className="flex items-start gap-3">
      <div aria-hidden className="mt-1 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-gradient-to-br from-teal to-sea text-sm">🧠</div>
      <div className="glass min-w-0 flex-1 rounded-3xl rounded-tl-md px-5 py-4">
        <p className="text-lg text-head/90">
          <Typewriter text={answer.answer} instant={instant} onDone={() => setTyped(true)} />
        </p>
        {typed && answer.based_on_text && (
          <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="mt-1.5 text-sm text-muted/70">
            📎 {answer.based_on_text}
          </motion.p>
        )}
      </div>
    </div>
  )
}

export function CompareCard({ compare }) {
  const differs = !compare.same
  return (
    <div className="space-y-2">
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-3xl px-5 py-4"
          style={{ background: differs ? NEON.bad + '18' : 'rgba(255,255,255,0.05)',
                   boxShadow: differs ? `inset 0 0 0 1px ${NEON.bad}55` : 'none' }}>
          <div className="text-sm font-semibold text-muted">🗑️ Normal memory</div>
          <div className="mt-1 text-lg" style={{ color: differs ? NEON.bad : undefined }}>{compare.naive.answer}</div>
          {compare.naive.based_on_text && (
            <div className="mt-1 text-sm text-muted/70">{compare.naive.based_on_text}</div>
          )}
        </div>
        <div className="rounded-3xl px-5 py-4"
          style={{ background: NEON.fresh + '14', boxShadow: `inset 0 0 0 1px ${NEON.fresh}55` }}>
          <div className="text-sm font-semibold text-muted">🧠 MemoryMesh</div>
          <div className="mt-1 text-lg" style={{ color: NEON.fresh }}>{compare.memorymesh.answer}</div>
          {compare.memorymesh.based_on_text && (
            <div className="mt-1 text-sm text-muted/70">{compare.memorymesh.based_on_text}</div>
          )}
        </div>
      </div>
      <p className="text-sm text-muted">
        {differs
          ? '⚖️ Different answers: the normal memory just trusts the last thing it heard.'
          : '⚖️ Same answer here: this one is easy for both.'}
      </p>
    </div>
  )
}

export function Thinking() {
  // Most messages are read by the built-in patterns in well under a second.
  // If it takes longer, the AI is reading it: say so (it gives up after ~5 s).
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 900)
    return () => clearTimeout(timer)
  }, [])
  return (
    <div className="flex items-center gap-1.5 px-2 py-3" role="status"
      aria-label={slow ? 'Checking with AI' : 'MemoryMesh is thinking'}>
      {[0, 1, 2].map((i) => (
        <motion.span key={i} className="h-2.5 w-2.5 rounded-full bg-glow/70"
          animate={{ y: [0, -6, 0], opacity: [0.4, 1, 0.4] }}
          transition={{ duration: 0.8, repeat: Infinity, delay: i * 0.15 }} />
      ))}
      {slow && <span className="ml-2 text-sm text-muted">Checking with AI…</span>}
    </div>
  )
}
