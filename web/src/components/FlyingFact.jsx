// The fact that "flies" from the input box into its topic card.
// App.jsx measures where the input is and where the fact's chip ended up,
// then this draws a glowing pill travelling along a gentle arc between them.
import { motion } from 'framer-motion'
import { glow } from '../lib/look'

export default function FlyingFact({ flight, onDone }) {
  if (!flight) return null
  const { from, to, text, colour } = flight
  const startX = from.left + 20
  const startY = from.top + from.height / 2 - 20
  const arcY = Math.min(startY, to.top) - 70 // fly up a little, then down

  return (
    <motion.div
      className="pointer-events-none fixed left-0 top-0 z-50 whitespace-nowrap rounded-2xl px-4 py-2 text-lg font-bold text-white"
      style={{ background: 'rgba(20,16,40,0.9)', boxShadow: glow(colour, 0.7), border: `1px solid ${colour}` }}
      initial={{ x: startX, y: startY, opacity: 0, scale: 1.1 }}
      animate={{
        x: [startX, (startX + to.left) / 2, to.left],
        y: [startY, arcY, to.top],
        opacity: [0, 1, 1],
        scale: [1.1, 1.05, 0.92],
      }}
      transition={{ duration: 0.95, ease: [0.22, 1, 0.36, 1], times: [0, 0.45, 1] }}
      onAnimationComplete={onDone}
    >
      {text}
    </motion.div>
  )
}
