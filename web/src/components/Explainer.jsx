// "What is this? (20 sec)": a short explanation a first-time visitor can read in
// about 20 seconds, and the guided first try (three steps with ready-made
// sentences). Both start from two small links under the example chips.
import { useEffect, useRef } from 'react'
import { AnimatePresence, motion } from 'framer-motion'

// The guided first try: each step offers one sentence to send (one tap).
// Delhi -> Pune shows an update with history; the question shows the answer.
export const GUIDE = [
  { title: 'Tell me where you live', hint: 'Tap the example, or type your own city.', text: 'I live in Delhi' },
  { title: 'Now say you moved', hint: 'Watch Delhi move into history instead of being lost.', text: 'I moved to Pune' },
  { title: 'Ask me', hint: 'I answer from what I believe now, and say what it was based on.', text: 'Where do I live?' },
]

const POINTS = [
  ['🗣️', 'Tell me things in plain words', '“I live in Delhi”, “Server A runs Python 3.12”.'],
  ['⚖️', 'When something new clashes with what I know, I decide',
    'Update it, keep both, or ignore it, and I tell you why.'],
  ['🕰️', 'Nothing is lost', 'Old facts move into history, so I know what was true when.'],
  ['❓', 'Ask me anything', '“Where do I live?” I answer and show what it was based on.'],
]

// The explanation, in a small dialog. Esc, ✕, the backdrop or "Close" close it.
export function Explainer({ open, onClose, onStartGuide }) {
  const first = useRef(null)
  useEffect(() => {
    if (!open) return
    first.current?.focus()
    const onKey = (e) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open, onClose])

  return (
    <AnimatePresence>
      {open && (
        <motion.div key="explainer" className="fixed inset-0 z-50 grid place-items-center bg-ink/70 p-4 backdrop-blur-sm"
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
          <motion.div role="dialog" aria-modal="true" aria-labelledby="explainer-title"
            className="glass w-full max-w-md rounded-3xl p-6 sm:p-7" style={{ background: 'rgba(5,11,20,0.96)' }}
            initial={{ y: 20, scale: 0.97 }} animate={{ y: 0, scale: 1 }} exit={{ y: 10, opacity: 0 }}
            onClick={(e) => e.stopPropagation()}>
            <div className="flex items-start justify-between gap-3">
              <h2 id="explainer-title" className="text-xl font-semibold text-head">What is MemoryMesh?</h2>
              <button type="button" onClick={onClose} aria-label="Close"
                className="-mr-2 -mt-1 grid h-9 w-9 place-items-center rounded-full text-muted hover:bg-white/10 hover:text-head">✕</button>
            </div>
            <p className="mt-2 text-muted">
              A memory for AI assistants that doesn't get confused when facts change.
            </p>
            <ul className="mt-5 space-y-4">
              {POINTS.map(([icon, head, text]) => (
                <li key={head} className="flex gap-3">
                  <span aria-hidden className="text-xl leading-6">{icon}</span>
                  <span>
                    <span className="block font-medium text-head">{head}</span>
                    <span className="block text-sm text-muted">{text}</span>
                  </span>
                </li>
              ))}
            </ul>
            <p className="mt-5 text-xs text-muted/70">🔒 Your memory is private to this browser.</p>
            <div className="mt-5 flex flex-wrap gap-2">
              <button ref={first} type="button" onClick={onStartGuide}
                className="rounded-full bg-sea px-5 py-2.5 font-semibold text-ink hover:brightness-110">
                Try it in 3 steps →
              </button>
              <button type="button" onClick={onClose}
                className="rounded-full px-4 py-2.5 text-muted hover:bg-white/10 hover:text-head">Close</button>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}

// The coach for the guided first try, shown under the box. `step` 0-2, or 3 = done.
export function GuideBar({ step, onClose }) {
  const done = step >= GUIDE.length
  const current = GUIDE[step]
  return (
    <motion.div key={step} role="status" aria-live="polite"
      initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }}
      className="glass mt-3 flex items-start gap-3 rounded-2xl px-4 py-3">
      <div className="min-w-0 flex-1">
        {done ? (
          <>
            <p className="font-medium text-head">🎉 That's MemoryMesh.</p>
            <p className="text-sm text-muted">
              I updated Delhi → Pune, kept Delhi in history, and told you why. Now try your own facts, or
              open ☰ → Story mode for the full demo.
            </p>
          </>
        ) : (
          <>
            <p className="text-xs font-semibold uppercase tracking-widest text-sea">Step {step + 1} of {GUIDE.length}</p>
            <p className="font-medium text-head">{current.title}</p>
            <p className="text-sm text-muted">{current.hint}</p>
          </>
        )}
      </div>
      <button type="button" onClick={onClose} aria-label={done ? 'Close' : 'Stop the guided try'}
        className="grid h-8 w-8 shrink-0 place-items-center rounded-full text-muted hover:bg-white/10 hover:text-head">✕</button>
    </motion.div>
  )
}
