// The big "what just happened" card under the input, in plain English.
// The words come straight from the backend (e.g. "Updated: Richal now lives in Pune.").
import { AnimatePresence, motion } from 'framer-motion'
import { NEON, glow, neonFor } from '../lib/look'

export default function EventBanner({ event, error }) {
  return (
    <div className="min-h-[1px]" aria-live="polite">
      <AnimatePresence mode="wait">
        {error && (
          <motion.div
            key="error"
            initial={{ opacity: 0, y: -8 }}
            animate={{ opacity: 1, y: 0, x: [0, -8, 8, -4, 4, 0] }}
            exit={{ opacity: 0 }}
            className="glass rounded-3xl px-5 py-4 text-neon-red"
          >
            😵 {error}
          </motion.div>
        )}
        {!error && event && (
          <motion.div
            key={event.memoryId}
            initial={{ opacity: 0, y: -12, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 8 }}
            transition={{ type: 'spring', stiffness: 260, damping: 22 }}
            className="glass rounded-3xl px-5 py-4"
            style={{ boxShadow: glow(neonFor(event.card.colour), 0.3), borderColor: neonFor(event.card.colour) + '66' }}
          >
            <div className="text-xl font-bold sm:text-2xl" style={{ color: neonFor(event.card.colour) }}>
              {event.card.icon} {event.card.title}
            </div>
            <div className="mt-1 text-white/70">
              {event.card.detail}
              <span className="ml-2 text-xs text-white/35">
                · decided by {event.engine === 'llm' ? 'AI' : 'built-in rules'}
                {event.llmFallback ? ' (AI was unavailable)' : ''}
              </span>
            </div>
            {/* Dependency warnings: other facts that may now be wrong. */}
            {event.warnings?.length > 0 && (
              <motion.ul
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: 'auto' }}
                transition={{ delay: 0.4 }}
                className="mt-3 space-y-1.5"
                role="alert"
              >
                {event.warnings.map((warning) => (
                  <li key={warning.memory_id}
                    className="rounded-xl px-3 py-2 font-semibold"
                    style={{ background: NEON.amber + '1f', color: NEON.amber, border: `1px solid ${NEON.amber}55` }}>
                    {warning.message}
                  </li>
                ))}
              </motion.ul>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
