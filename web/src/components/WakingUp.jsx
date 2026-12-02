// Shown while the backend isn't answering yet.
//
// Locally that means `python dev.py` is still starting (a few seconds).
// Online it usually means the free server was asleep: free hosting switches it
// off after 15 quiet minutes, and waking it takes up to about a minute. Without
// this screen a judge would see an empty page and think the app is broken.
import { useEffect, useState } from 'react'

const EXPECTED_SECONDS = 60 // roughly how long the free server takes to wake up

export default function WakingUp() {
  const [seconds, setSeconds] = useState(0)

  // Count the seconds, so it's clear something is happening.
  useEffect(() => {
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(timer)
  }, [])

  const online = !import.meta.env.DEV
  // The bar fills towards 95% and waits there: it never claims "done" early.
  const progress = Math.min(95, Math.round((seconds / EXPECTED_SECONDS) * 100))

  return (
    <div role="status" aria-live="polite" className="glass mb-4 rounded-3xl px-5 py-5 text-white/85">
      <div className="flex items-center gap-3 text-lg font-semibold text-white">
        <span className="h-3 w-3 shrink-0 animate-pulse rounded-full bg-neon-cyan" />
        {online ? '😴 Waking up the server…' : '⏳ Starting up…'}
        <span className="ml-auto text-sm font-normal tabular-nums text-white/50">{seconds} s</span>
      </div>
      <p className="mt-2 text-sm text-white/65">
        {online
          ? 'MemoryMesh runs on free hosting, which naps when nobody is using it. Waking up takes up to a minute, only the first time. Thanks for waiting!'
          : 'One moment, MemoryMesh is getting ready.'}
      </p>
      {online && (
        <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-white/10">
          <div className="h-full rounded-full bg-neon-cyan transition-[width] duration-1000 ease-linear"
            style={{ width: `${progress}%` }} />
        </div>
      )}
    </div>
  )
}
