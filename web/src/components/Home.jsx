// The front page, as calm as a search engine's:
//
//   before anything is sent:      after a message:
//
//         MemoryMesh              ┌ the box (glided to the top) ┐
//    Tell me something…           │ 🔄 Updated: … (result card)  │
//      [ the big box ]            │ the topic's story card       │
//     chip  chip  chip            └ or the answer, in a bubble   ┘
//
// The box is ONE element in both layouts. Framer Motion's `layout` notices that
// it moved and glides it from the middle to the top, instead of jumping.
import { AnimatePresence, LayoutGroup, motion } from 'framer-motion'
import { topicKey } from '../lib/look'
import Composer from './Composer'
import TopicCard from './TopicCard'
import WakingUp from './WakingUp'
import { AnswerBubble, ResultCard, Thinking } from './Reply'

const EXAMPLES = [
  { text: 'I moved to Pune', source: 'me' },
  { text: 'Server A migrated to Python 3.12', source: 'me' },
  { text: 'Where do I live?', source: 'me' },
]

const GLIDE = { type: 'spring', stiffness: 170, damping: 26 }

// Everything shown under the box after a message: what changed, and the
// topic's story; or the answer to a question.
function Turn({ turn, topics, event, reduced }) {
  if (turn.pending) return <Thinking />
  if (turn.error) return <p role="alert" className="glass rounded-3xl px-5 py-4 text-neon-red">😵 {turn.error}</p>

  // Topic cards for every topic this message touched (each once, in order).
  const keys = [...new Set((turn.results || []).map((r) => topicKey(r.topic)))]
  const cards = keys.map((key) => topics.find((t) => topicKey(t) === key)).filter(Boolean)
  const nothing = !turn.results?.length && !turn.answer && !turn.notUnderstood?.length

  return (
    <div className="space-y-4">
      {turn.results?.map((result, i) => (
        <motion.div key={result.memory.id} initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1 + i * 0.12 }}>
          <ResultCard result={result} />
        </motion.div>
      ))}

      <LayoutGroup>
        <AnimatePresence>
          {cards.map((topic, i) => (
            <motion.div key={topicKey(topic)} initial={{ opacity: 0, y: 30 }} animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.35 + i * 0.12, type: 'spring', stiffness: 200, damping: 24 }}>
              <TopicCard topic={topic} event={event} />
            </motion.div>
          ))}
        </AnimatePresence>
      </LayoutGroup>

      {turn.answer && <AnswerBubble answer={turn.answer} instant={reduced} />}

      {turn.notUnderstood?.map((item) => (
        <p key={item.text} className="px-2 text-white/60">🤔 “{item.text}”: {item.reason}</p>
      ))}
      {nothing && (
        <p className="px-2 text-white/60">I didn't find a fact there. Try something like “I live in Pune”.</p>
      )}
      {turn.results?.length > 0 && (
        <p className="px-2 text-xs text-white/35">
          decided by {turn.results.some((r) => r.decision.engine === 'llm') ? 'AI' : 'built-in rules'}
        </p>
      )}
    </div>
  )
}

export default function Home({ turn, topics, event, onSend, busy, inputRef, reduced, starting, error }) {
  const asked = turn !== null

  return (
    <LayoutGroup>
      <div className={`mx-auto flex w-full max-w-2xl flex-col px-4 ${
        asked ? 'min-h-dvh pt-16 pb-24 sm:pt-20' : 'min-h-dvh justify-center pb-[12vh]'}`}>

        {/* Title + one line. Leaves once something is sent. */}
        <AnimatePresence initial={!reduced}>
          {!asked && (
            <motion.header key="title" className="mb-8 text-center"
              initial={{ opacity: 0, y: 14, filter: 'blur(6px)' }}
              animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
              exit={{ opacity: 0, y: -24, transition: { duration: 0.25 } }}
              transition={{ delay: 0.9, duration: 0.9 }}>
              <h1 className="title-glow text-5xl font-bold tracking-tight sm:text-7xl">MemoryMesh</h1>
              <p className="mt-3 text-lg text-white/60 sm:text-xl">Tell me something. I'll keep it up to date.</p>
            </motion.header>
          )}
        </AnimatePresence>

        {/* The box: the same element before and after, so it glides. */}
        <motion.div layout transition={GLIDE}
          initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
          className={asked ? 'sticky top-14 z-20 sm:top-16' : ''} /* below the menu icon */>
          <Composer onSend={onSend} busy={busy} inputRef={inputRef} autoFocus
            examples={asked ? [] : EXAMPLES} />
        </motion.div>

        {starting && <div className="mt-6"><WakingUp /></div>}
        {error && !starting && !asked && (
          <p role="alert" className="mt-6 text-center text-neon-red">😵 {error}</p>
        )}

        {/* What happened: result card + topic story, or the answer. */}
        {asked && (
          <motion.section layout="position" aria-live="polite" aria-label="MemoryMesh's reply" className="mt-6"
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.15 }}>
            <Turn turn={turn} topics={topics} event={event} reduced={reduced} />
          </motion.section>
        )}
      </div>
    </LayoutGroup>
  )
}
