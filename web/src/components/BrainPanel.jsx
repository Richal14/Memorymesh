// The "memory brain" on the right: the numbers, time travel, every topic as a
// live card, and the graph. While time travelling, the cards show what was
// true on the chosen day (facts glide between "Now" and "History" as you drag).
import { AnimatePresence, LayoutGroup, motion } from 'framer-motion'
import { topicKey } from '../lib/look'
import Stats from './Stats'
import TimeTravel from './TimeTravel'
import TopicCard from './TopicCard'
import MemoryGraph from './MemoryGraph'

export default function BrainPanel({
  stats, topics, pastTopics, event, graph, timeline, asOf, onTimeTravel, toolbar, banner,
  className = '',
}) {
  const travelling = asOf !== null
  const shown = travelling ? pastTopics : topics

  return (
    // min-w-0: a grid item may otherwise grow to fit its widest child (the 640px
    // graph), which makes phones widen the whole page.
    <section id="memory" aria-label="Your memory" className={`min-w-0 space-y-4 ${className}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-baseline gap-3">
          <h2 className="text-3xl font-bold">🧠 Your memory</h2>
          <span className="text-white/45">updates live</span>
        </div>
        {toolbar}
      </div>

      {banner}
      <Stats stats={stats} />
      <TimeTravel timeline={timeline} asOf={asOf} onChange={onTimeTravel} />

      {travelling && (
        <p className="rounded-2xl bg-neon-cyan/10 px-4 py-2 text-sm text-neon-cyan" role="status">
          🕰️ You're looking at the past. Facts that weren't true yet are hidden, and the numbers
          above are still today's.
        </p>
      )}

      {shown.length === 0 ? (
        <div className="glass rounded-[1.75rem] p-8 text-center text-white/50">
          {travelling
            ? 'Nothing was known to be true on that day.'
            : 'Nothing remembered yet. Say something in the chat, or tap an example.'}
        </div>
      ) : (
        <LayoutGroup>
          <motion.div layout className="grid items-start gap-4 xl:grid-cols-2">
            <AnimatePresence>
              {shown.map((topic) => (
                <TopicCard key={topicKey(topic)} topic={topic} event={travelling ? null : event} />
              ))}
            </AnimatePresence>
          </motion.div>
        </LayoutGroup>
      )}

      <div>
        <h3 className="mb-3 mt-6 text-xl font-bold">Memory graph <span className="text-sm font-normal text-white/45">how every fact connects (today)</span></h3>
        <MemoryGraph graph={graph} />
      </div>
    </section>
  )
}
