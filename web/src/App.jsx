// The whole page, top to bottom:
//   hero → stats → input (+ chips + source picker) → "what happened" banner
//   → topic cards → ask chat → memory graph
//
// The interesting part is play(): after the backend has decided what to do with
// a new fact, it runs the animation as a little story, step by step
// (see the "stages" explained at the top of TopicCard.jsx).
import { useCallback, useEffect, useRef, useState } from 'react'
import { AnimatePresence, LayoutGroup, MotionConfig, motion } from 'framer-motion'
import { api, loadEverything } from './lib/api'
import { neonFor, topicKey } from './lib/look'
import Background from './components/Background'
import Hero from './components/Hero'
import Stats from './components/Stats'
import FactInput from './components/FactInput'
import EventBanner from './components/EventBanner'
import DemoBar from './components/DemoBar'
import TopicCard from './components/TopicCard'
import AskChat from './components/AskChat'
import MemoryGraph from './components/MemoryGraph'
import FlyingFact from './components/FlyingFact'

const EMPTY_STATS = { remembered: 0, updated: 0, ignored: 0, decisions: 0, topics: 0 }

// Animations on or off. Starts from the computer's "reduce motion" setting,
// unless the person already chose with the Motion switch (remembered in the browser).
function initialMotion() {
  try {
    const saved = localStorage.getItem('mm-motion')
    if (saved === 'full' || saved === 'reduced') return saved
  } catch { /* storage blocked: fall through */ }
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'reduced' : 'full'
}
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
// Wait until React has drawn the latest changes on screen.
const afterPaint = () => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))

function SectionTitle({ children, sub }) {
  return (
    <div className="mb-4 mt-14 flex flex-wrap items-baseline gap-x-3">
      <h2 className="text-3xl font-bold">{children}</h2>
      {sub && <span className="text-white/45">{sub}</span>}
    </div>
  )
}

export default function App() {
  const [space, setSpace] = useState('main') // "main" or "demo"
  const [topics, setTopics] = useState([])
  const [stats, setStats] = useState(EMPTY_STATS)
  const [graph, setGraph] = useState({ nodes: [], links: [] })
  const [event, setEvent] = useState(null) // what just happened (drives the animations)
  const [flight, setFlight] = useState(null) // the fact currently flying to its card
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [demo, setDemo] = useState(null) // guided demo progress
  const [motionPref, setMotionPref] = useState(initialMotion)
  const inputRef = useRef(null)
  const landFlight = useRef(() => {})

  // Tell the CSS (glow blobs, spinning border…) whether to animate.
  useEffect(() => { document.documentElement.dataset.motion = motionPref }, [motionPref])

  function toggleMotion() {
    const next = motionPref === 'full' ? 'reduced' : 'full'
    setMotionPref(next)
    try { localStorage.setItem('mm-motion', next) } catch { /* not important */ }
  }

  const show = useCallback((data) => {
    setTopics(data.topics)
    setStats(data.stats)
    setGraph(data.graph)
  }, [])

  // Load everything when the page opens or the memory space changes.
  useEffect(() => {
    loadEverything(space).then(show).catch((e) => setError(e.message))
  }, [space, show])

  // Fly a glowing copy of the fact from the input box to its chip, then resolve.
  async function fly(event) {
    const targetId = event.duplicate ? event.relatedId : event.memoryId
    const target = document.querySelector(`[data-mem-id="${targetId}"]`)
    if (!target || !inputRef.current || motionPref === 'reduced') return
    // If the chip is off screen, scroll just enough to show it ("nearest"),
    // so the input box usually stays in view too.
    const box = target.getBoundingClientRect()
    if (box.top < 0 || box.bottom > window.innerHeight) {
      target.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
      await sleep(500)
    }
    const landed = new Promise((resolve) => {
      landFlight.current = resolve
      setFlight({
        text: event.value,
        from: inputRef.current.getBoundingClientRect(),
        to: target.getBoundingClientRect(),
        colour: neonFor(event.card.colour),
      })
    })
    // Safety net: never wait more than 1.6 s, even if the animation can't report back.
    await Promise.race([landed, sleep(1600)])
    setFlight(null)
  }

  // Play the animation story for one result from the backend.
  async function play(result) {
    const event = {
      action: result.decision.action,
      engine: result.decision.engine,
      llmFallback: result.decision.llm_fallback,
      duplicate: result.card.colour === 'grey',
      card: result.card,
      memoryId: result.memory.id,
      relatedId: result.decision.related_memory_id,
      value: result.memory.value,
      topicKey: topicKey(result.topic),
    }
    const fresh = loadEverything(space) // start loading now, use it below

    // 1. Replace / more detail: strike through the old fact before it moves.
    if (event.action === 'REPLACE' || event.action === 'MODIFY') {
      setEvent({ ...event, stage: 'leaving' })
      await sleep(1100)
    }
    // 2. Show the new data; the incoming chip stays hidden while it flies in.
    show(await fresh)
    setEvent({ ...event, stage: 'arriving' })
    await afterPaint()
    await fly(event)
    // 3. Landed: pop (new/updated), snap (kept both), pulse (already known), shake (ignored).
    setEvent({ ...event, stage: 'landed' })
    // 4. Ignored facts then slide into the "Ignored" pile.
    if (event.action === 'REJECT' && !event.duplicate) {
      await sleep(1700)
      setEvent({ ...event, stage: 'settled' })
    }
  }

  async function remember(sentence, source) {
    if (busy) return false
    setBusy(true)
    setError('')
    try {
      await play(await api.addFact(space, sentence, source))
      return true
    } catch (e) {
      setError(e.message)
      return false
    } finally {
      setBusy(false)
    }
  }

  async function startDemo() {
    setBusy(true)
    setError('')
    try {
      await api.reset('demo') // the demo has its own memory; start it fresh
      setEvent(null)
      setDemo({ step: 0, total: 12, done: false, nextFact: null })
      setSpace('demo')
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function nextDemoFact() {
    setBusy(true)
    setError('')
    try {
      const reply = await api.demoNext()
      if (reply.result) await play(reply.result)
      setDemo({ step: reply.step, total: reply.total, done: reply.done, nextFact: reply.next_fact })
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  function exitDemo() {
    setDemo(null)
    setEvent(null)
    setSpace('main')
  }

  async function eraseMemory() {
    if (!window.confirm('Erase every memory shown on this page? This cannot be undone.')) return
    try {
      await api.reset(space)
      setEvent(null)
      show(await loadEverything(space))
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <MotionConfig reducedMotion={motionPref === 'reduced' ? 'always' : 'never'}>
      <Background />
      <FlyingFact flight={flight} onDone={() => landFlight.current()} />

      {/* Motion on/off switch, top right */}
      <button
        onClick={toggleMotion}
        aria-pressed={motionPref === 'full'}
        className="glass fixed bottom-3 right-3 z-40 rounded-full px-3.5 py-1.5 text-sm text-white/80 hover:text-white sm:bottom-auto sm:top-3"
        title="Turn animations on or off"
      >
        {motionPref === 'full' ? '✨ Motion on' : '⏸ Motion off'}
      </button>

      <main className="mx-auto max-w-5xl px-4 pb-24 sm:px-6">
        <Hero demoActive={space === 'demo'} onStartDemo={startDemo} />

        <Stats stats={stats} />

        <div className="mt-8 space-y-5">
          <AnimatePresence>
            {demo && space === 'demo' && (
              <DemoBar demo={demo} busy={busy} onNext={nextDemoFact} onExit={exitDemo} />
            )}
          </AnimatePresence>
          <FactInput onRemember={remember} busy={busy} inputRef={inputRef} />
          <EventBanner event={event} error={error} />
        </div>

        <SectionTitle sub={space === 'demo' ? 'demo memory' : 'newest first'}>Your memory</SectionTitle>
        {topics.length === 0 ? (
          <div className="glass rounded-[1.75rem] p-8 text-center text-white/45">
            Nothing remembered yet. Type a fact above or click one of the examples.
          </div>
        ) : (
          <LayoutGroup>
            <motion.div layout className="grid items-start gap-4 md:grid-cols-2">
              <AnimatePresence>
                {topics.map((topic) => (
                  <TopicCard key={topicKey(topic)} topic={topic} event={event} />
                ))}
              </AnimatePresence>
            </motion.div>
          </LayoutGroup>
        )}

        <SectionTitle sub="answers come only from what it remembers">Ask your memory</SectionTitle>
        <AskChat space={space} />

        <SectionTitle sub="how every fact connects">Memory graph</SectionTitle>
        <MemoryGraph graph={graph} />

        <footer className="mt-16 flex flex-wrap items-center justify-between gap-3 text-sm text-white/40">
          <span>MemoryMesh · SNH'26 · works offline, AI optional</span>
          <span className="flex gap-4">
            <a className="hover:text-white/70" href="/api/docs" target="_blank" rel="noreferrer">API docs</a>
            <button className="hover:text-neon-red" onClick={eraseMemory}>
              Erase {space === 'demo' ? 'demo' : 'my'} memory
            </button>
          </span>
        </footer>
      </main>
    </MotionConfig>
  )
}
