// The words of the intro, on top of the neural network (NeuralMesh draws the
// network; this shows the title, the tagline and "Skip intro").
//
// It follows the network's own clock and timeline (introClock), so the title
// appears exactly in time with the drawing, in both versions:
//   full (8 s):    title at 5.5 s, tagline at 6.3 s
//   gentle (5 s):  title at 2.4 s, tagline at 3.0 s  (device asks for less motion)
// It always autoplays. "Skip intro ›" (and Esc) is there from the first second.
// Safety net: whatever happens to the drawing, the intro ends after its length
// plus a few seconds, so nobody is ever stuck on a black screen.
import { useEffect, useRef } from 'react'
import { motion } from 'framer-motion'
import { introClock } from '../lib/meshBus'
import { INTRO } from './NeuralMesh'

const clamp = (v) => Math.max(0, Math.min(1, v))
const SAFETY_EXTRA_S = 4

export default function Intro({ frozen = false, onDone }) {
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
    let frame = 0
    const tick = () => {
      const tl = introClock.timeline || INTRO
      const t = introClock.t
      if (title.current) {
        const k = clamp((t - tl.titleAt) / 0.8)
        title.current.style.opacity = k
        title.current.style.transform = `scale(${0.96 + 0.04 * k})`
      }
      if (tagline.current) tagline.current.style.opacity = clamp((t - tl.taglineAt) / 0.7)
      if (t >= tl.end) finish()
      else frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    // Safety net (e.g. a device that never draws a frame).
    const tl = introClock.timeline || INTRO
    const safety = setTimeout(finish, (tl.end + SAFETY_EXTRA_S) * 1000)
    return () => { cancelAnimationFrame(frame); clearTimeout(safety) }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // Esc skips too; the Skip button gets the keyboard focus.
  useEffect(() => {
    skip.current?.focus()
    const onKey = (e) => { if (e.key === 'Escape') finish() }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <motion.div
      role="region" aria-label="Intro"
      className="pointer-events-none fixed inset-0 z-50 grid place-items-center px-6"
      initial={{ opacity: 1 }}
      exit={{ opacity: 0, scale: 0.92, transition: { duration: 0.9, ease: 'easeInOut' } }}
    >
      <div className="text-center">
        {/* Sizes follow the screen: small phones to big monitors, portrait and landscape. */}
        <div ref={title} style={{ opacity: 0 }}
          className="title-glow title-breathe intro-title font-bold tracking-tight">
          MemoryMesh
        </div>
        <div ref={tagline} style={{ opacity: 0 }} className="intro-tagline mt-3 text-muted">
          AI memory that never gets confused
        </div>
      </div>

      {/* Big enough to tap on phones (44 px), clear of the notch (safe area). */}
      <button ref={skip} onClick={finish}
        className="safe-top-right pointer-events-auto fixed min-h-11 rounded-full border border-sea/30 bg-panel/85 px-5 text-base text-head/90 transition-colors hover:border-sea/60 hover:text-head">
        Skip intro ›
      </button>
    </motion.div>
  )
}
