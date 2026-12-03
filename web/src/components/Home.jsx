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
import { useState } from 'react'
import { AnimatePresence, LayoutGroup, motion } from 'framer-motion'
import { topicKey } from '../lib/look'
import Composer from './Composer'
import { Explainer, GUIDE, GuideBar } from './Explainer'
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
  if (turn.error) return <p role="alert" className="glass rounded-3xl px-5 py-4 text-bad">😵 {turn.error}</p>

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
        <p key={item.text} className="px-2 text-muted">💬 “{item.text}”: {item.reason}</p>
      ))}
      {nothing && (
        <p className="px-2 text-muted">I didn't find a fact there. Try something like “I live in Pune”.</p>
      )}
      {turn.results?.length > 0 && (
        <p className="px-2 text-xs text-muted/70">
          conflicts decided by {turn.results.some((r) => r.decision.engine === 'llm') ? 'AI' : 'built-in rules'}
        </p>
      )}
    </div>
  )
}

export default function Home({
  turn, topics, event, onSend, busy, inputRef, reduced, starting, error, onReplay, showTip = false,
}) {
  const asked = turn !== null
  const [explainer, setExplainer] = useState(false) // "What is this? (20 sec)"
  const [guide, setGuide] = useState(null) // guided first try: null = off, 0-2 = step, 3 = done
  const guiding = guide !== null && guide < GUIDE.length

  // While guiding, a successful send moves on to the next step.
  async function send(text, source) {
    const ok = await onSend(text, source)
    if (ok && guiding) setGuide((step) => step + 1)
    return ok
  }

  function startGuide() {
    setExplainer(false)
    setGuide(0)
    setTimeout(() => inputRef?.current?.querySelector('input')?.focus(), 50)
  }

  // The chips under the box: the guide's one sentence while guiding, the
  // normal examples on the empty front page, nothing after a message.
  const examples = guiding ? [{ text: GUIDE[guide].text, source: 'me' }] : asked ? [] : EXAMPLES

  return (
    <LayoutGroup>
      <div className={`mx-auto flex w-full max-w-2xl flex-col px-4 ${
        asked ? 'min-h-dvh pt-16 pb-24 sm:pt-20' : 'min-h-dvh justify-center pt-14 pb-[12vh]'}`}>

        {/* Title + one line. Leaves once something is sent. */}
        <AnimatePresence initial={!reduced}>
          {!asked && (
            <motion.header key="title" className="mb-8 text-center"
              initial={{ opacity: 0, y: 14, filter: 'blur(6px)' }}
              animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
              exit={{ opacity: 0, y: -24, transition: { duration: 0.25 } }}
              transition={{ delay: 0.9, duration: 0.9 }}>
              {/* The logo is also the "replay the intro" button: it glows brighter on
                  hover and shows a small "↻ Replay" tooltip (index.css .logo-button). */}
              <h1 className="intro-title font-bold tracking-tight">
                <button type="button" onClick={onReplay} aria-label="MemoryMesh: replay the intro"
                  className="logo-button title-glow relative cursor-pointer rounded-2xl px-2">
                  MemoryMesh
                  <span aria-hidden className="logo-tooltip">↻ Replay</span>
                </button>
              </h1>
              <p className="mt-3 text-lg text-muted sm:text-xl">Tell me something. I'll keep it up to date.</p>
              {/* Shown once per browser, right after the first intro. */}
              <AnimatePresence>
                {showTip && (
                  <motion.p key="tip" role="status" className="mt-3 text-sm text-glow/80"
                    initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
                    transition={{ duration: 0.5 }}>
                    Tip: click the logo to replay
                  </motion.p>
                )}
              </AnimatePresence>
            </motion.header>
          )}
        </AnimatePresence>

        {/* The box: the same element before and after, so it glides. */}
        <motion.div layout transition={GLIDE}
          initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }}
          className={asked ? 'sticky top-14 z-20 sm:top-16' : ''} /* below the menu icon */>
          <Composer onSend={send} busy={busy} inputRef={inputRef} autoFocus examples={examples} />
          {guide !== null && <GuideBar step={guide} onClose={() => setGuide(null)} />}
        </motion.div>

        {/* For first-time visitors: a 20-second explanation, and a guided first try. */}
        {!asked && guide === null && (
          <div className="mt-5 flex flex-wrap justify-center gap-x-5 gap-y-2 text-sm">
            <button type="button" onClick={() => setExplainer(true)}
              className="rounded-full px-2 py-1 text-glow/80 underline decoration-sea/40 underline-offset-4 hover:text-head">
              What is this? <span className="text-muted">(20 sec)</span>
            </button>
            <button type="button" onClick={startGuide}
              className="rounded-full px-2 py-1 text-glow/80 underline decoration-sea/40 underline-offset-4 hover:text-head">
              Show me in 3 steps
            </button>
          </div>
        )}
        <Explainer open={explainer} onClose={() => setExplainer(false)} onStartGuide={startGuide} />

        {starting && <div className="mt-6"><WakingUp /></div>}
        {error && !starting && !asked && (
          <p role="alert" className="mt-6 text-center text-bad">😵 {error}</p>
        )}

        {/* What happened: result card + topic story, or the answer. */}
        {asked && (
          <motion.section layout="position" aria-live="polite" aria-label="MemoryMesh's reply" className="mt-6"
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.15 }}>
            <Turn turn={turn} topics={topics} event={event} reduced={reduced} />
          </motion.section>
        )}
      </div>

      {/* "↻ Replay intro": small, see-through, with a soft pulse every few
          seconds (index.css .replay-pill). On phones only the icon shows. */}
      <button type="button" onClick={onReplay} aria-label="Replay the intro" title="Replay the intro (R)"
        className="replay-pill safe-bottom-right fixed z-30 flex items-center gap-1.5 rounded-full border border-sea/25 bg-panel/60 px-3 py-2 text-sm text-muted backdrop-blur transition-colors hover:border-sea/60 hover:text-head">
        <span aria-hidden className="text-base leading-none">↻</span>
        <span className="hidden sm:inline">Replay intro</span>
      </button>
    </LayoutGroup>
  )
}
