// The words of the intro, on top of the neural network (NeuralMesh draws the
// network; this shows the title, the tagline and "Skip intro").
//
// It follows the network's own clock (introClock), so the title appears at
// exactly 5.5 s of the drawing, also if the tab was hidden for a while.
//   5.5 s  "MemoryMesh" fades in with a soft breathing glow
//   6.3 s  "AI memory that never gets confused"
//   8 s    done: the app takes over (App.jsx fades it in)
// With "reduce motion" everything is shown at once, still, for a moment.
import { useEffect, useRef } from 'react'
import { motion } from 'framer-motion'
import { introClock } from '../lib/meshBus'
import { INTRO } from './NeuralMesh'

const clamp = (v) => Math.max(0, Math.min(1, v))
// Reduce motion: how long the still title stays (long enough to tap "Play").
const STILL_MS = 6000

// With "reduce motion" on (many iPhones have it on), the intro is shown still,
// and visitors get a clear choice: "▶ Play the animation" (onPlayFull) or "Continue".
export default function Intro({ reduced, frozen = false, onDone, onPlayFull }) {
  const title = useRef(null)
  const tagline = useRef(null)
  const skip = useRef(null)
  const done = useRef(false)

  function finish() {
    if (done.current || frozen) return
    done.current = true
    onDone()
  }

  // Follow the drawing's clock and fade the words in at the right moments.
  useEffect(() => {
    if (reduced) {
      const timer = setTimeout(finish, STILL_MS)
      return () => clearTimeout(timer)
    }
    let frame = 0
    const tick = () => {
      const t = introClock.t
      if (title.current) {
        const k = clamp((t - 5.5) / 0.8)
        title.current.style.opacity = k
        title.current.style.transform = `scale(${0.96 + 0.04 * k})`
      }
      if (tagline.current) tagline.current.style.opacity = clamp((t - 6.3) / 0.7)
      if (t >= INTRO.end) finish()
      else frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [reduced]) // eslint-disable-line react-hooks/exhaustive-deps

  // Esc skips too; the Skip button gets the keyboard focus.
  useEffect(() => {
    skip.current?.focus()
    const onKey = (e) => { if (e.key === 'Escape') finish() }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const still = reduced ? { opacity: 1 } : { opacity: 0 }

  return (
    <motion.div
      role="region" aria-label="Intro"
      className="pointer-events-none fixed inset-0 z-50 grid place-items-center px-6"
      // Reduced: the still picture fades in gently (a fade is fine with reduce motion).
      initial={{ opacity: reduced ? 0 : 1 }}
      animate={{ opacity: 1, transition: { duration: 0.8 } }}
      exit={{ opacity: 0, scale: 0.92, transition: { duration: reduced ? 0 : 0.9, ease: 'easeInOut' } }}
    >
      <div className="text-center">
        <div ref={title} style={still}
          className="title-glow title-breathe text-5xl font-bold tracking-tight sm:text-7xl">
          MemoryMesh
        </div>
        <div ref={tagline} style={still} className="mt-3 text-lg text-muted sm:text-2xl">
          AI memory that never gets confused
        </div>
        {/* Reduce motion is on: offer the animation instead of silently skipping it. */}
        {reduced && onPlayFull && (
          <button onClick={onPlayFull}
            className="pointer-events-auto mt-8 rounded-full bg-sea px-6 py-3 text-lg font-semibold text-ink shadow-[0_0_30px_rgba(30,200,224,0.35)]">
            ▶ Play the animation
          </button>
        )}
      </div>

      <button ref={skip} onClick={finish}
        className="pointer-events-auto fixed right-4 top-4 rounded-full border border-sea/25 bg-panel/80 px-4 py-2 text-sm text-muted transition-colors hover:border-sea/60 hover:text-head sm:right-6 sm:top-6">
        {reduced ? 'Continue ›' : 'Skip intro ›'}
      </button>
    </motion.div>
  )
}
