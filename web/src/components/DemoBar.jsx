// Controls for the guided demo. The demo has its own memory on the backend,
// so it never touches your real memories.
import { motion } from 'framer-motion'

export default function DemoBar({ demo, busy, onNext, onExit }) {
  const finished = demo.done
  return (
    <motion.div
      initial={{ opacity: 0, y: -10 }}
      animate={{ opacity: 1, y: 0 }}
      className="glass flex flex-col gap-3 rounded-3xl px-5 py-4 sm:flex-row sm:items-center"
      style={{ borderColor: '#a855f766' }}
    >
      <div className="flex-1">
        <div className="text-sm font-semibold uppercase tracking-wider text-neon-purple">
          Guided demo · {demo.step} of {demo.total}
        </div>
        <div className="mt-0.5 text-white/80">
          {finished
            ? '🎉 Done! Scroll down to see every story, or ask a question.'
            : demo.nextFact
              ? <>Next: <span className="font-semibold text-white">“{demo.nextFact}”</span></>
              : 'Press “Next fact” to begin. Facts arrive one at a time.'}
        </div>
      </div>
      <div className="flex gap-2">
        <motion.button
          whileHover={{ scale: 1.04 }}
          whileTap={{ scale: 0.96 }}
          disabled={busy || finished}
          onClick={onNext}
          className="rounded-2xl bg-gradient-to-r from-neon-purple to-neon-pink px-5 py-2.5 font-bold disabled:opacity-40"
        >
          Next fact ▶
        </motion.button>
        <button onClick={onExit} disabled={busy} className="glass rounded-2xl px-4 py-2.5 text-white/80 disabled:opacity-40">
          Exit demo
        </button>
      </div>
    </motion.div>
  )
}
