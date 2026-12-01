// The four headline numbers. When a number changes it counts up (or down)
// to the new value and the tile gives a little bounce.
import { useEffect, useRef, useState } from 'react'
import { animate, motion, useAnimationControls } from 'framer-motion'
import { NEON } from '../lib/look'

const TILES = [
  { key: 'remembered', label: 'Remembered', hint: 'believed right now', colour: NEON.green },
  { key: 'updated', label: 'Updated', hint: 'moved to history', colour: NEON.purple },
  { key: 'ignored', label: 'Ignored', hint: 'not believed (incl. repeats)', colour: NEON.red },
  { key: 'decisions', label: 'Decisions', hint: 'conflicts resolved', colour: NEON.cyan },
]

// Shows a number that counts from its old value to the new one.
// Exported so the Story mode summary can use it too.
export function CountUp({ value }) {
  const [shown, setShown] = useState(value)
  const previous = useRef(value)
  useEffect(() => {
    const controls = animate(previous.current, value, {
      duration: 0.9,
      ease: 'easeOut',
      onUpdate: (v) => setShown(Math.round(v)),
    })
    previous.current = value
    return () => controls.stop()
  }, [value])
  return <span>{shown}</span>
}

function Tile({ tile, value }) {
  const controls = useAnimationControls()
  const first = useRef(true)
  useEffect(() => {
    if (first.current) { first.current = false; return }
    controls.start({ scale: [1, 1.08, 1], transition: { duration: 0.5 } })
  }, [value, controls])

  return (
    <motion.div animate={controls} className="glass rounded-3xl px-4 py-4 text-left sm:px-5">
      <div className="text-sm font-medium text-white/60">{tile.label}</div>
      <div className="mt-1 text-4xl font-bold tabular-nums sm:text-5xl" style={{ color: tile.colour }}>
        <CountUp value={value} />
      </div>
      <div className="mt-1 text-xs text-white/40">{tile.hint}</div>
    </motion.div>
  )
}

export default function Stats({ stats }) {
  return (
    <section className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {TILES.map((tile) => (
        <Tile key={tile.key} tile={tile} value={stats[tile.key] ?? 0} />
      ))}
    </section>
  )
}
