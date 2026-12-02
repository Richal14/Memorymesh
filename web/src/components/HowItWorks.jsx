// "How it works": four animated steps, Read → Compare → Decide → Remember.
// When the section is on screen, the steps light up one after another in a
// loop, and a glowing bar shows how far along the journey a fact is.
import { useEffect, useRef, useState } from 'react'
import { motion, useInView } from 'framer-motion'
import { NEON, glow } from '../lib/look'

const STEPS = [
  {
    icon: '📖', title: 'Read', colour: NEON.sea,
    text: 'Turns your sentence into a clear fact: who, what, value and when.',
    example: '“I moved to Pune” → Richal · lives in · Pune',
  },
  {
    icon: '🔍', title: 'Compare', colour: NEON.cyan,
    text: 'Finds what it already believes about the same thing.',
    example: 'Already known: Richal lives in Delhi',
  },
  {
    icon: '⚖️', title: 'Decide', colour: NEON.seaDeep,
    text: 'Picks one: new, update, keep both, or ignore. It weighs time, source and certainty.',
    example: 'Newer and from you → update',
  },
  {
    icon: '🧠', title: 'Remember', colour: NEON.green,
    text: 'Saves it with its dates and source. Old facts move to history and are never deleted.',
    example: 'Pune ✅ · Delhi → history',
  },
]

const STEP_MS = 1800

export default function HowItWorks() {
  const ref = useRef(null)
  const inView = useInView(ref, { amount: 0.35 })
  const [active, setActive] = useState(0)

  // Light up the next step every STEP_MS while the section is visible.
  useEffect(() => {
    if (!inView) return
    const timer = setInterval(() => setActive((a) => (a + 1) % STEPS.length), STEP_MS)
    return () => clearInterval(timer)
  }, [inView])

  return (
    <section ref={ref} className="glass rounded-[1.75rem] p-5 sm:p-7">
      {/* Progress bar: how far a fact has travelled through the four steps */}
      <div className="mb-6 h-1.5 overflow-hidden rounded-full bg-white/10">
        <motion.div
          className="h-full rounded-full"
          style={{ background: `linear-gradient(90deg, ${NEON.sea}, ${NEON.cyan}, ${NEON.seaDeep}, ${NEON.green})` }}
          animate={{ width: `${((active + 1) / STEPS.length) * 100}%` }}
          transition={{ duration: 0.6, ease: 'easeOut' }}
        />
      </div>

      <ol className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {STEPS.map((step, i) => {
          const on = i === active
          const done = i < active
          return (
            <motion.li
              key={step.title}
              initial={{ opacity: 0, y: 24 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true }}
              transition={{ delay: i * 0.12, type: 'spring', stiffness: 200, damping: 22 }}
              onMouseEnter={() => setActive(i)}
              className="relative rounded-3xl border p-5 transition-colors"
              style={{
                borderColor: on ? step.colour : 'rgba(255,255,255,0.08)',
                background: on ? `${step.colour}18` : 'rgba(255,255,255,0.03)',
                boxShadow: on ? glow(step.colour, 0.45) : 'none',
              }}
            >
              <div className="flex items-center gap-3">
                <motion.div
                  className="grid h-14 w-14 place-items-center rounded-2xl text-3xl"
                  style={{ background: `${step.colour}22` }}
                  animate={on ? { scale: [1, 1.18, 1], rotate: [0, -8, 8, 0] } : { scale: 1, rotate: 0 }}
                  transition={{ duration: 0.7 }}
                >
                  {step.icon}
                </motion.div>
                <div>
                  <div className="text-xs font-semibold text-white/40">STEP {i + 1}</div>
                  <div className="text-2xl font-bold" style={{ color: on || done ? step.colour : '#fff' }}>
                    {step.title}
                  </div>
                </div>
              </div>
              <p className="mt-3 text-white/70">{step.text}</p>
              <motion.div
                className="mt-3 rounded-xl bg-black/30 px-3 py-2 text-sm text-white/80"
                animate={{ opacity: on ? 1 : 0.45 }}
              >
                {step.example}
              </motion.div>
              {/* Arrow to the next step, on wide screens */}
              {i < STEPS.length - 1 && (
                <motion.span
                  aria-hidden
                  className="absolute -right-3 top-1/2 z-10 hidden -translate-y-1/2 text-xl lg:block"
                  animate={{ x: on ? [0, 6, 0] : 0, color: on ? step.colour : 'rgba(255,255,255,0.3)' }}
                  transition={{ duration: 0.8, repeat: on ? Infinity : 0 }}
                >
                  →
                </motion.span>
              )}
            </motion.li>
          )
        })}
      </ol>
    </section>
  )
}
