// The top of the page: big title, one-line explanation, and the demo button.
import { motion } from 'framer-motion'

export default function Hero({ demoActive, onStartDemo, onStartStory }) {
  return (
    <header className="pt-12 pb-6 text-center sm:pt-14">
      <motion.div
        initial={{ opacity: 0, y: -10 }}
        animate={{ opacity: 1, y: 0 }}
        className="glass mx-auto mb-6 inline-flex items-center gap-2 rounded-full px-4 py-1.5 text-sm text-white/80"
      >
        <span className="h-2 w-2 animate-pulse rounded-full bg-neon-green" />
        Works offline · explains every decision
      </motion.div>

      <motion.h1
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.05, type: 'spring', stiffness: 120 }}
        className="text-5xl font-extrabold leading-[1.02] tracking-tight sm:text-6xl"
      >
        <span className="gradient-text">MemoryMesh</span>
        <span className="mt-3 block text-2xl font-semibold text-white/90 sm:text-4xl">
          AI memory that never gets confused
        </span>
      </motion.h1>

      <motion.p
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        transition={{ delay: 0.25 }}
        className="mx-auto mt-4 max-w-xl text-lg text-white/65"
      >
        Tell it facts in plain English. It works out what's new, what changed and
        what to ignore, and shows you why.
      </motion.p>

      {!demoActive && (
        <motion.div
          initial={{ opacity: 0, scale: 0.9 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ delay: 0.4 }}
          className="mt-6 flex flex-wrap items-center justify-center gap-3"
        >
          {/* Story mode: the demo plays by itself, with captions */}
          <motion.button
            whileHover={{ scale: 1.05 }}
            whileTap={{ scale: 0.96 }}
            onClick={onStartStory}
            className="rounded-full bg-gradient-to-r from-neon-purple via-neon-pink to-neon-cyan px-7 py-3 text-lg font-bold text-white shadow-[0_0_40px_-6px_rgba(236,72,153,0.7)]"
          >
            ▶ Story mode
          </motion.button>
          {/* The same demo, one click per fact */}
          <motion.button
            whileHover={{ scale: 1.05 }}
            whileTap={{ scale: 0.96 }}
            onClick={onStartDemo}
            className="glass rounded-full px-6 py-3 font-semibold text-white"
          >
            Step through it myself
          </motion.button>
          <a href="#results" className="px-3 py-3 font-semibold text-white/60 hover:text-white">
            📊 See the proof ↓
          </a>
          <a href="#how-it-works" className="px-3 py-3 font-semibold text-white/60 hover:text-white">
            How it works ↓
          </a>
        </motion.div>
      )}
    </header>
  )
}
