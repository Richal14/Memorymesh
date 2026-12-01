// A 3-step welcome shown on the first visit (and from the "?" button).
// Keyboard: Esc closes, ← → move between steps; focus starts on the main button.
import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'

const STEPS = [
  {
    icon: '💬',
    title: 'Tell it facts',
    text: 'Chat normally: “I moved to Pune last week”. It picks out the facts by itself, '
      + 'and you can say who told you (you, a colleague, a website…).',
  },
  {
    icon: '⚖️',
    title: 'It never gets confused',
    text: 'When facts clash, it decides: update, keep both, or ignore. '
      + 'Every decision is explained in plain words, and old facts go to history, never deleted.',
  },
  {
    icon: '🕰️',
    title: 'Ask, and travel in time',
    text: 'Ask “Where did I live in 2025?”, or drag the time slider to see what was true on any day. '
      + 'Your memory is private to this browser.',
  },
]

export default function Welcome({ onClose, onStory }) {
  const [step, setStep] = useState(0)
  const primary = useRef(null)
  const last = step === STEPS.length - 1

  useEffect(() => { primary.current?.focus() }, [step])
  useEffect(() => {
    const onKey = (e) => {
      if (e.key === 'Escape') onClose()
      if (e.key === 'ArrowRight') setStep((s) => Math.min(s + 1, STEPS.length - 1))
      if (e.key === 'ArrowLeft') setStep((s) => Math.max(s - 1, 0))
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
      className="fixed inset-0 z-50 grid place-items-center bg-ink/70 p-4 backdrop-blur-md"
      role="dialog" aria-modal="true" aria-labelledby="welcome-title">
      <motion.div initial={{ scale: 0.9, y: 20 }} animate={{ scale: 1, y: 0 }}
        className="glass w-full max-w-md rounded-[2rem] p-7 text-center"
        style={{ background: 'rgba(16,12,32,0.9)', boxShadow: '0 0 80px -10px rgba(168,85,247,0.7)' }}>
        <div className="text-xs font-semibold uppercase tracking-widest text-neon-purple">
          Welcome to MemoryMesh · {step + 1} of {STEPS.length}
        </div>
        <AnimatePresence mode="wait">
          <motion.div key={step} initial={{ opacity: 0, x: 30 }} animate={{ opacity: 1, x: 0 }}
            exit={{ opacity: 0, x: -30 }} transition={{ duration: 0.25 }}>
            <div className="mt-4 text-6xl" aria-hidden>{STEPS[step].icon}</div>
            <h2 id="welcome-title" className="mt-3 text-2xl font-bold">{STEPS[step].title}</h2>
            <p className="mt-2 text-white/75">{STEPS[step].text}</p>
          </motion.div>
        </AnimatePresence>

        <div className="mt-5 flex justify-center gap-1.5" aria-hidden>
          {STEPS.map((_, i) => (
            <span key={i} className={`h-1.5 rounded-full transition-all ${i === step ? 'w-6 bg-neon-purple' : 'w-1.5 bg-white/25'}`} />
          ))}
        </div>

        <div className="mt-6 flex flex-col gap-2 sm:flex-row sm:justify-center">
          {last ? (
            <>
              <button ref={primary} onClick={onClose}
                className="rounded-2xl bg-gradient-to-r from-neon-purple to-neon-pink px-6 py-3 font-bold">
                Start chatting
              </button>
              <button onClick={() => { onClose(); onStory() }} className="glass rounded-2xl px-6 py-3 font-semibold">
                ▶ Watch Story mode first
              </button>
            </>
          ) : (
            <>
              <button ref={primary} onClick={() => setStep(step + 1)}
                className="rounded-2xl bg-gradient-to-r from-neon-purple to-neon-pink px-6 py-3 font-bold">
                Next
              </button>
              <button onClick={onClose} className="rounded-2xl px-6 py-3 text-white/60 hover:text-white">
                Skip
              </button>
            </>
          )}
        </div>
      </motion.div>
    </motion.div>
  )
}
