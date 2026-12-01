// The whole page, top to bottom:
//   hero → stats → input (+ chips + source picker) → "what happened" banner
//   → topic cards → ask chat → memory graph
//
// The interesting part is play(): after the backend has decided what to do with
// a new fact, it runs the animation as a little story, step by step
// (see the "stages" explained at the top of TopicCard.jsx).
import { useCallback, useEffect, useRef, useState } from 'react'
import { AnimatePresence, LayoutGroup, MotionConfig, motion } from 'framer-motion'
import { api, downloadMemory, loadEverything } from './lib/api'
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
import StoryBar from './components/StoryBar'
import StorySummary from './components/StorySummary'
import HowItWorks from './components/HowItWorks'
import MemoryToolbar from './components/MemoryToolbar'

const EMPTY_STATS = { remembered: 0, updated: 0, ignored: 0, decisions: 0, topics: 0 }
const CAPTION_MS = 2600 // how long Story mode shows a caption before the fact arrives
const BETWEEN_MS = 1300 // pause after each fact, so the animation can be watched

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
// Wait until React has drawn the latest changes on screen. Browsers stop
// drawing frames in hidden tabs, so never wait more than 150 ms for it.
const afterPaint = () => Promise.race([
  new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
  sleep(150),
])

// A section heading, with optional buttons on the right (`action`).
function SectionTitle({ children, sub, action }) {
  return (
    <div className="mb-4 mt-14 flex flex-wrap items-center justify-between gap-3">
      <div className="flex flex-wrap items-baseline gap-x-3">
        <h2 className="text-3xl font-bold">{children}</h2>
        {sub && <span className="text-white/45">{sub}</span>}
      </div>
      {action}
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
  const [story, setStory] = useState(null) // Story mode: { status, phase, current, total, caption }
  const [summary, setSummary] = useState(null) // the "Story complete" totals
  const inputRef = useRef(null)
  const landFlight = useRef(() => {})

  // Story mode runs as a long async loop. Refs (not state) let that loop see
  // Pause / Play / Exit immediately, without waiting for React to re-render.
  const storyPlaying = useRef(false) // true = keep going on its own
  const storyRunning = useRef(false) // true = the loop (or one step) is in progress
  const storyCancelled = useRef(false) // true = Exit was pressed
  const skipped = useRef(false) // true = Next was pressed during a wait
  const skipWait = useRef(() => {}) // ends the current wait early
  const motionRef = useRef(motionPref) // the loop reads the latest Motion setting
  motionRef.current = motionPref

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
    if (!target || !inputRef.current || motionRef.current === 'reduced') return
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
  // `playSpace` is passed explicitly by Story mode, which switches to the demo
  // space and starts playing before React has re-rendered with the new space.
  async function play(result, playSpace = space) {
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
      warnings: result.warnings || [], // dependency warnings ("⚠️ Library X may break…")
    }
    const fresh = loadEverything(playSpace) // start loading now, use it below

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

  // ---------------------------------------------------------------------------
  // Story mode: the demo facts play by themselves, one at a time. Before each
  // fact a caption says what to watch for; at the end a summary screen appears.
  // ---------------------------------------------------------------------------

  // Wait `ms`, unless Next ends the wait early.
  function waitOrSkip(ms) {
    return new Promise((resolve) => {
      const done = () => { clearTimeout(timer); skipWait.current = () => {}; resolve() }
      const timer = setTimeout(done, ms)
      skipWait.current = () => { skipped.current = true; done() }
    })
  }

  // Show the caption for a while. While paused, keep showing it until Play or Next.
  async function holdCaption(ms) {
    skipped.current = false
    await waitOrSkip(ms)
    while (!storyPlaying.current && !skipped.current && !storyCancelled.current) {
      await waitOrSkip(250)
    }
  }

  // One fact: caption first, then the fact arrives and animates.
  // Returns true if there are more facts to come.
  async function storyStep(captionMs = CAPTION_MS) {
    const status = await api.demoStatus()
    if (status.done) return false
    setStory((s) => s && { ...s, phase: 'caption', current: status.step + 1, total: status.total, caption: status.next_caption })
    await holdCaption(captionMs)
    if (storyCancelled.current) return false

    setStory((s) => s && { ...s, phase: 'acting' })
    setBusy(true)
    try {
      const reply = await api.demoNext()
      if (reply.result) await play(reply.result, 'demo')
      if (!reply.done && !storyPlaying.current && !storyCancelled.current) {
        // Paused: show what comes next while waiting.
        setStory((s) => s && { ...s, phase: 'caption', current: reply.step + 1, caption: reply.next_caption })
      }
      return !reply.done
    } finally {
      setBusy(false)
    }
  }

  // Count everything up for the summary screen, straight from the demo memory.
  async function finishStory() {
    storyPlaying.current = false
    const data = await loadEverything('demo')
    const lines = data.topics.flatMap((topic) => topic.lines)
    setSummary({
      facts: lines.length,
      remembered: data.stats.remembered,
      updated: data.stats.updated,
      ignored: lines.filter((l) => l.state === 'rejected' && !l.duplicate).length,
      duplicates: lines.filter((l) => l.duplicate).length,
    })
    setStory(null)
  }

  // The auto-play loop. Stops when paused, exited, or out of facts.
  async function runStory() {
    if (storyRunning.current) return
    storyRunning.current = true
    try {
      while (storyPlaying.current && !storyCancelled.current) {
        const more = await storyStep()
        if (storyCancelled.current) return
        if (!more) { await finishStory(); return }
        await waitOrSkip(BETWEEN_MS)
      }
    } catch (e) {
      setError(e.message)
      pauseStory()
    } finally {
      storyRunning.current = false
    }
  }

  async function startStory() {
    if (storyRunning.current) return
    setError('')
    setSummary(null)
    setEvent(null)
    setDemo(null)
    try {
      await api.reset('demo') // Story mode always starts from an empty demo memory
      const status = await api.demoStatus()
      setSpace('demo')
      show(await loadEverything('demo'))
      storyCancelled.current = false
      storyPlaying.current = true
      setStory({ status: 'playing', phase: 'caption', current: 1, total: status.total, caption: status.next_caption })
      inputRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
      runStory()
    } catch (e) {
      setError(e.message)
    }
  }

  function pauseStory() {
    storyPlaying.current = false
    setStory((s) => s && { ...s, status: 'paused' })
  }

  function resumeStory() {
    storyPlaying.current = true
    setStory((s) => s && { ...s, status: 'playing' })
    runStory() // does nothing if the loop is still finishing a step
  }

  // Next: while waiting, skip the wait; while paused and idle, play exactly one fact.
  async function nextStoryFact() {
    if (storyRunning.current) { skipWait.current(); return }
    storyRunning.current = true
    let more = false
    try {
      more = await storyStep(1200) // a short look at the caption, then go
      if (!more && !storyCancelled.current) await finishStory()
    } catch (e) {
      setError(e.message)
    } finally {
      storyRunning.current = false
    }
    // If ▶ Play was pressed while this fact was playing, carry on from here.
    if (more && storyPlaying.current && !storyCancelled.current) runStory()
  }

  // Pause Story mode when the page is hidden (another tab or window), so
  // nobody misses part of it. Press ▶ Play to continue.
  useEffect(() => {
    const onVisibility = () => {
      if (document.hidden && storyPlaying.current) pauseStory()
    }
    document.addEventListener('visibilitychange', onVisibility)
    return () => document.removeEventListener('visibilitychange', onVisibility)
  }, [])

  function exitStory() {
    storyCancelled.current = true
    storyPlaying.current = false
    skipWait.current()
    setStory(null)
    setSummary(null)
    exitDemo()
  }

  // From the summary: stay in the story's memory to look around (with an Exit button).
  function exploreStory() {
    setSummary(null)
    setDemo({ step: 12, total: 12, done: true, nextFact: null })
  }

  // "Clear": erase this browser's memory (only this space). Asks first.
  async function clearMemory() {
    const what = space === 'demo' ? 'the demo memory' : 'everything you told MemoryMesh on this browser'
    if (!window.confirm(`Clear ${what}? This can't be undone. Tip: press "Download" first to keep a copy.`)) return
    try {
      await api.reset(space)
      setEvent(null)
      show(await loadEverything(space))
    } catch (e) {
      setError(e.message)
    }
  }

  // "Download": save this memory as a .json file.
  async function downloadMyMemory() {
    try {
      await downloadMemory(space)
    } catch (e) {
      setError(e.message)
    }
  }

  return (
    <MotionConfig reducedMotion={motionPref === 'reduced' ? 'always' : 'never'}>
      <Background />
      <FlyingFact flight={flight} onDone={() => landFlight.current()} />

      {/* Motion on/off switch: top right (bottom right on phones, hidden there
          while the Story bar uses the bottom of the screen) */}
      <button
        onClick={toggleMotion}
        aria-pressed={motionPref === 'full'}
        className={`glass fixed bottom-3 right-3 z-40 rounded-full px-3.5 py-1.5 text-sm text-white/80 hover:text-white sm:bottom-auto sm:top-3 ${story ? 'hidden sm:block' : ''}`}
        title="Turn animations on or off"
      >
        {motionPref === 'full' ? '✨ Motion on' : '⏸ Motion off'}
      </button>

      <main className="mx-auto max-w-5xl px-4 pb-24 sm:px-6">
        <Hero demoActive={space === 'demo'} onStartDemo={startDemo} onStartStory={startStory} />

        <Stats stats={stats} />

        <div className="mt-8 space-y-5">
          <AnimatePresence>
            {demo && space === 'demo' && (
              <DemoBar demo={demo} busy={busy} onNext={nextDemoFact} onExit={exitDemo} />
            )}
          </AnimatePresence>
          <FactInput onRemember={remember} busy={busy || !!story} locked={!!story} inputRef={inputRef} />
          <EventBanner event={event} error={error} />
        </div>

        <SectionTitle
          sub={space === 'demo' ? 'demo memory' : 'newest first'}
          action={<MemoryToolbar space={space} empty={topics.length === 0}
            onDownload={downloadMyMemory} onClear={clearMemory} />}
        >
          Your memory
        </SectionTitle>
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

        <div id="how-it-works" className="scroll-mt-6">
          <SectionTitle sub="four steps, every time a fact arrives">How it works</SectionTitle>
          <HowItWorks />
        </div>

        <footer className={`mt-16 flex flex-wrap items-center justify-between gap-3 text-sm text-white/40 ${story ? 'pb-56' : ''}`}>
          <span>MemoryMesh · SNH'26 · works offline, AI optional</span>
          <span>🔒 Your memory is private to this browser: anonymous ID, no sign-up.</span>
          <a className="hover:text-white/70" href="/api/docs" target="_blank" rel="noreferrer">API docs</a>
        </footer>
      </main>

      {/* Story mode: the control bar while playing, the summary at the end */}
      <AnimatePresence>
        {story && (
          <StoryBar story={story} captionMs={CAPTION_MS}
            onPause={pauseStory} onPlay={resumeStory} onNext={nextStoryFact} onExit={exitStory} />
        )}
      </AnimatePresence>
      <AnimatePresence>
        {summary && (
          <StorySummary summary={summary} confetti={motionPref === 'full'}
            onReplay={startStory} onExplore={exploreStory} onExit={exitStory} />
        )}
      </AnimatePresence>
    </MotionConfig>
  )
}
