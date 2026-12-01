// Time travel: drag the slider to see what the memory says was true on any day.
// Dots on the track mark the days when something changed; the ◀ ▶ buttons jump
// between them. Works with the keyboard (arrow keys) and screen readers.
import { useEffect, useMemo, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'

const DAY_MS = 24 * 60 * 60 * 1000
const toDays = (iso) => Math.round(Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / DAY_MS)
const toIso = (days) => new Date(days * DAY_MS).toISOString().slice(0, 10)
const label = (iso) => new Date(iso + 'T00:00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })

export default function TimeTravel({ timeline, asOf, onChange }) {
  const start = toDays(timeline.start)
  const end = toDays(timeline.end)
  const changeDays = useMemo(() => timeline.dates.map(toDays), [timeline.dates])
  const [value, setValue] = useState(asOf ? toDays(asOf) : end)
  const timer = useRef(null)

  // Follow outside changes (e.g. "Back to today" after sending a message).
  useEffect(() => { setValue(asOf ? toDays(asOf) : end) }, [asOf, end])

  // Ask for the new day shortly after the slider stops moving (not on every pixel).
  function pick(days, immediate = false) {
    setValue(days)
    clearTimeout(timer.current)
    const send = () => onChange(days >= end ? null : toIso(days))
    if (immediate) send()
    else timer.current = setTimeout(send, 140)
  }

  const jump = (direction) => {
    const target = direction < 0
      ? [...changeDays].reverse().find((d) => d < value)
      : changeDays.find((d) => d > value)
    pick(target ?? (direction < 0 ? start : end), true)
  }

  const active = asOf !== null
  const span = Math.max(1, end - start)
  const disabled = end <= start

  return (
    <section aria-label="Time travel" className="glass rounded-3xl px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <div className="text-sm font-semibold text-white/80">🕰️ Time travel</div>
          <AnimatePresence mode="wait">
            <motion.div key={active ? asOf : 'now'} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }}
              className={`text-lg font-bold ${active ? 'text-neon-cyan' : 'text-white'}`}>
              {active ? `What was true on ${label(asOf)}` : 'Today'}
            </motion.div>
          </AnimatePresence>
        </div>
        <div className="flex gap-1.5">
          <button onClick={() => jump(-1)} disabled={disabled || value <= start}
            className="rounded-xl bg-white/10 px-2.5 py-1.5 text-sm disabled:opacity-30" aria-label="Previous change">◀</button>
          <button onClick={() => jump(1)} disabled={disabled || value >= end}
            className="rounded-xl bg-white/10 px-2.5 py-1.5 text-sm disabled:opacity-30" aria-label="Next change">▶</button>
          {active && (
            <button onClick={() => pick(end, true)}
              className="rounded-xl bg-neon-cyan/20 px-3 py-1.5 text-sm font-semibold text-neon-cyan">Back to today</button>
          )}
        </div>
      </div>

      <div className="relative mt-3 h-6">
        {/* Dots where something changed */}
        {changeDays.map((d) => (
          <span key={d} aria-hidden title={label(toIso(d))}
            className="absolute top-1/2 h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-neon-purple/80"
            style={{ left: `${((d - start) / span) * 100}%` }} />
        ))}
        <input
          type="range" min={start} max={end} step={1} value={value}
          disabled={disabled}
          onChange={(e) => pick(Number(e.target.value))}
          aria-label="Choose a day to see what was true then"
          aria-valuetext={value >= end ? 'Today' : label(toIso(value))}
          className="time-slider absolute inset-0 w-full"
        />
      </div>
      <div className="mt-1 flex justify-between text-xs text-white/40">
        <span>{label(timeline.start)}</span>
        <span>{disabled ? 'Add facts with dates to travel in time' : 'Today'}</span>
      </div>
    </section>
  )
}
