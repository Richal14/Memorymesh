// The "Story complete" screen: one plain sentence with the totals, four big
// counting numbers, and a burst of confetti.
import { useMemo } from 'react'
import { motion } from 'framer-motion'
import { NEON } from '../lib/look'
import { CountUp } from './Stats'

const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`

// The one-line summary, e.g.
// "15 facts → 8 remembered, 3 updated, 2 ignored, 1 duplicate caught, 1 knock-on warning".
export function summaryLine(s) {
  return `${plural(s.facts, 'fact')} → ${s.remembered} remembered, ${s.updated} updated, `
    + `${s.ignored} ignored, ${plural(s.duplicates, 'duplicate')} caught`
    + (s.warnings ? `, ${plural(s.warnings, 'knock-on warning')}` : '')
}

// Falling confetti: plain coloured pieces animated by Framer Motion (no library needed).
function Confetti({ pieces = 110 }) {
  const colours = [NEON.green, NEON.cyan, NEON.pink, NEON.purple, '#facc15']
  // Random values are made once (useMemo), so re-renders don't reshuffle them.
  const bits = useMemo(() => Array.from({ length: pieces }, (_, i) => ({
    id: i,
    left: Math.random() * 100,
    drift: (Math.random() - 0.5) * 240,
    size: 6 + Math.random() * 8,
    round: Math.random() < 0.3,
    colour: colours[i % colours.length],
    delay: Math.random() * 0.6,
    duration: 2.4 + Math.random() * 1.8,
    spin: (Math.random() < 0.5 ? -1 : 1) * (360 + Math.random() * 540),
  })), [pieces]) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 z-[60] overflow-hidden">
      {bits.map((b) => (
        <motion.span
          key={b.id}
          className="absolute top-0 block"
          style={{
            left: `${b.left}%`,
            width: b.size,
            height: b.round ? b.size : b.size * 0.45,
            background: b.colour,
            borderRadius: b.round ? '50%' : 2,
            boxShadow: `0 0 8px ${b.colour}`,
          }}
          initial={{ y: '-10vh', x: 0, rotate: 0, opacity: 1 }}
          animate={{ y: '110vh', x: b.drift, rotate: b.spin, opacity: [1, 1, 0.8] }}
          transition={{ duration: b.duration, delay: b.delay, ease: [0.2, 0.6, 0.4, 1] }}
        />
      ))}
    </div>
  )
}

const TILES = [
  { key: 'remembered', label: 'Remembered', colour: NEON.green },
  { key: 'updated', label: 'Updated', colour: NEON.purple },
  { key: 'ignored', label: 'Ignored', colour: NEON.red },
  { key: 'duplicates', label: 'Duplicates caught', colour: NEON.grey },
]

export default function StorySummary({ summary, confetti, onReplay, onExplore, onExit }) {
  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      className="fixed inset-0 z-50 grid place-items-center bg-ink/70 p-4 backdrop-blur-md"
      role="dialog"
      aria-modal="true"
      aria-label="Story complete"
    >
      {confetti && <Confetti />}
      <motion.div
        initial={{ scale: 0.85, y: 30, opacity: 0 }}
        animate={{ scale: 1, y: 0, opacity: 1 }}
        transition={{ type: 'spring', stiffness: 220, damping: 20, delay: 0.1 }}
        className="glass w-full max-w-2xl rounded-[2rem] p-6 text-center sm:p-10"
        style={{ background: 'rgba(16,12,32,0.85)', boxShadow: '0 0 80px -10px rgba(168,85,247,0.7)' }}
      >
        <div className="text-5xl">🎉</div>
        <h2 className="mt-2 text-3xl font-extrabold sm:text-4xl">
          <span className="gradient-text">Story complete!</span>
        </h2>
        <p className="mx-auto mt-3 max-w-lg text-lg text-white/85 sm:text-xl">{summaryLine(summary)}</p>
        <p className="mt-1 text-sm text-white/45">Every decision was explained, and nothing was deleted.</p>

        <div className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
          {TILES.map((tile, i) => (
            <motion.div
              key={tile.key}
              initial={{ opacity: 0, y: 16 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.3 + i * 0.1 }}
              className="rounded-2xl bg-white/5 px-3 py-4"
            >
              <div className="text-4xl font-bold tabular-nums" style={{ color: tile.colour }}>
                <CountUp value={summary[tile.key]} />
              </div>
              <div className="mt-1 text-xs text-white/55">{tile.label}</div>
            </motion.div>
          ))}
        </div>

        <div className="mt-7 flex flex-col justify-center gap-2 whitespace-nowrap sm:flex-row">
          <motion.button whileHover={{ scale: 1.04 }} whileTap={{ scale: 0.96 }} onClick={onReplay}
            className="rounded-2xl bg-gradient-to-r from-neon-purple via-neon-pink to-neon-cyan px-5 py-3 font-bold">
            ↺ Watch again
          </motion.button>
          <button onClick={onExplore} className="glass rounded-2xl px-5 py-3 font-semibold">
            Explore this memory
          </button>
          <button onClick={onExit} className="rounded-2xl px-5 py-3 text-white/60 hover:text-white">
            Back to my memory
          </button>
        </div>
      </motion.div>
    </motion.div>
  )
}
