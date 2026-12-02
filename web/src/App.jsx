// The whole page:
//   hero (title + Story mode)  →  split screen:
//     left:  chat ("Talk to MemoryMesh")  — facts and questions in one place
//     right: memory brain — numbers, time travel, live topic cards, graph
//   →  How it works  →  footer
// On phones the two halves become tabs: 💬 Chat / 🧠 Memory.
//
// The interesting part is play(): after the backend has decided what to do with
// a new fact, it runs the animation as a little story, step by step
// (see the "stages" explained at the top of TopicCard.jsx).
import { useCallback, useEffect, useRef, useState } from 'react'
import { AnimatePresence, MotionConfig } from 'framer-motion'
import { api, downloadMemory, loadEverything, withRetry } from './lib/api'
import { neonFor, topicKey } from './lib/look'
import Background from './components/Background'
import Hero from './components/Hero'
import ChatPanel from './components/ChatPanel'
import BrainPanel from './components/BrainPanel'
import DemoBar from './components/DemoBar'
import FlyingFact from './components/FlyingFact'
import StoryBar from './components/StoryBar'
import StorySummary from './components/StorySummary'
import WakingUp from './components/WakingUp'
import HowItWorks from './components/HowItWorks'
import MemoryToolbar from './components/MemoryToolbar'
import Welcome from './components/Welcome'
import Results from './components/Results'

const EMPTY_STATS = { remembered: 0, updated: 0, ignored: 0, decisions: 0, topics: 0 }
const TODAY = new Date().toISOString().slice(0, 10)
const EMPTY_TIMELINE = { start: TODAY, end: TODAY, dates: [] }
const CAPTION_MS = 2600 // how long Story mode shows a caption before the fact arrives
const BETWEEN_MS = 1300 // pause after each fact, so the animation can be watched
// The last fact is the story's climax (the dependency warning): keep it on screen
// a little longer before the summary covers it. Found in rehearsal.
const LAST_FACT_MS = 4000

// The first message in each conversation.
const GREETING = {
  main: {
    id: 'hello', role: 'assistant',
    intro: "Hi! I'm MemoryMesh. Tell me facts in plain English, like “I moved to Pune last week”. "
      + "I'll keep them up to date, spot contradictions and explain every decision. "
      + 'You can also ask me questions. Try an example below!',
  },
  demo: {
    id: 'hello-demo', role: 'assistant',
    intro: "This is the demo memory. Watch Richal's story arrive one fact at a time; "
      + 'your own memory is not touched.',
  },
}

// Animations on or off. Starts from the computer's "reduce motion" setting,
// unless the person already chose with the Motion switch (remembered in the browser).
function initialMotion() {
  try {
    const saved = localStorage.getItem('mm-motion')
    if (saved === 'full' || saved === 'reduced') return saved
  } catch { /* storage blocked: fall through */ }
  return window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'reduced' : 'full'
}

// Show the welcome only on the first visit.
function firstVisit() {
  try { return !localStorage.getItem('mm-welcomed') } catch { return false }
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
// Wait until React has drawn the latest changes on screen. Browsers stop
// drawing frames in hidden tabs, so never wait more than 150 ms for it.
const afterPaint = () => Promise.race([
  new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
  sleep(150),
])
let messageCounter = 0
const newId = () => `m${++messageCounter}`

export default function App() {
  const [space, setSpace] = useState('main') // "main" or "demo"
  const [topics, setTopics] = useState([])
  const [stats, setStats] = useState(EMPTY_STATS)
  const [graph, setGraph] = useState({ nodes: [], links: [] })
  const [timeline, setTimeline] = useState(EMPTY_TIMELINE)
  const [asOf, setAsOf] = useState(null) // time travel: a day, or null for today
  const [pastTopics, setPastTopics] = useState([])
  const [messages, setMessages] = useState({ main: [GREETING.main], demo: [GREETING.demo] })
  const [event, setEvent] = useState(null) // what just happened (drives the animations)
  const [flight, setFlight] = useState(null) // the fact currently flying to its card
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [demo, setDemo] = useState(null) // step-by-step demo progress
  const [motionPref, setMotionPref] = useState(initialMotion)
  const [story, setStory] = useState(null) // Story mode: { status, phase, current, total, caption }
  const [summary, setSummary] = useState(null) // the "Story complete" totals
  const [tab, setTab] = useState('chat') // phones only: which half is shown
  const [welcome, setWelcome] = useState(firstVisit)
  const [starting, setStarting] = useState(false) // backend not answering yet: keep trying
  const [compare, setCompare] = useState(false) // Compare mode: questions answered twice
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

  function closeWelcome() {
    setWelcome(false)
    try { localStorage.setItem('mm-welcomed', '1') } catch { /* not important */ }
  }

  const show = useCallback((data) => {
    setTopics(data.topics)
    setStats(data.stats)
    setGraph(data.graph)
    setTimeline(data.timeline)
  }, [])

  // Load everything when the page opens or the memory space changes. If the
  // backend isn't answering yet (still starting), say so and keep trying.
  useEffect(() => {
    let current = true
    setAsOf(null)
    withRetry(() => loadEverything(space), { onWaiting: (waiting) => current && setStarting(waiting) })
      .then((data) => { if (current) { show(data); setError('') } })
      .catch((e) => { if (current) setError(e.message) })
    return () => { current = false }
  }, [space, show])

  // Online only: while this page is open, say hello to the server every 10
  // minutes. Free hosting puts the server to sleep after 15 quiet minutes, and
  // a judge's next message would then wait a minute for it to wake up.
  useEffect(() => {
    if (import.meta.env.DEV) return
    const timer = setInterval(() => { api.health().catch(() => {}) }, 10 * 60 * 1000)
    return () => clearInterval(timer)
  }, [])

  // Time travel: load the memory as it was on the chosen day.
  useEffect(() => {
    if (!asOf) return
    let current = true
    api.topicsAsOf(space, asOf)
      .then((data) => { if (current) setPastTopics(data) })
      .catch((e) => setError(e.message))
    return () => { current = false }
  }, [asOf, space])

  // ---------------------------------------------------------------------------
  // The conversation (one per memory space)
  // ---------------------------------------------------------------------------
  const addMessages = (inSpace, items) =>
    setMessages((all) => ({ ...all, [inSpace]: [...all[inSpace], ...items] }))
  const patchMessage = (inSpace, id, patch) =>
    setMessages((all) => ({ ...all, [inSpace]: all[inSpace].map((m) => (m.id === id ? { ...m, ...patch } : m)) }))
  const markTyped = useCallback((id) =>
    setMessages((all) => ({
      main: all.main.map((m) => (m.id === id ? { ...m, typed: true } : m)),
      demo: all.demo.map((m) => (m.id === id ? { ...m, typed: true } : m)),
    })), [])

  // ---------------------------------------------------------------------------
  // Animations
  // ---------------------------------------------------------------------------
  // Fly a glowing copy of the fact from the input box to its chip, then resolve.
  async function fly(event) {
    const targetId = event.duplicate ? event.relatedId : event.memoryId
    const target = document.querySelector(`[data-mem-id="${targetId}"]`)
    const input = inputRef.current
    // Nothing to fly between if either end is hidden (e.g. the other tab on a phone).
    if (!target || !input || !target.offsetParent || !input.offsetParent
        || motionRef.current === 'reduced') return
    // If the chip is off screen, scroll just enough to show it ("nearest").
    const box = target.getBoundingClientRect()
    if (box.top < 0 || box.bottom > window.innerHeight) {
      target.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
      await sleep(500)
    }
    const landed = new Promise((resolve) => {
      landFlight.current = resolve
      setFlight({
        text: event.value,
        from: input.getBoundingClientRect(),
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

  // ---------------------------------------------------------------------------
  // Chat: send a message; every fact animates in, any question is answered
  // ---------------------------------------------------------------------------
  async function sendMessage(text, source) {
    if (busy || story) return false
    setBusy(true)
    setError('')
    setAsOf(null) // back to today, so the change can be seen
    const reply = newId()
    addMessages(space, [
      { id: newId(), role: 'user', text, source },
      { id: reply, role: 'assistant', pending: true },
    ])
    try {
      const data = await api.chat(space, text, source)
      // Compare mode: ask the same question again, the "normal memory" way.
      const compared = compare && data.question ? await api.compare(space, data.question) : null
      patchMessage(space, reply, {
        pending: false, results: data.results, answer: data.answer, notUnderstood: data.not_understood,
        compare: compared,
      })
      for (const result of data.results) await play(result)
      return true
    } catch (e) {
      patchMessage(space, reply, { pending: false, error: e.message })
      return false
    } finally {
      setBusy(false)
    }
  }

  // Show a demo fact in the demo conversation, as if it had been typed.
  function addDemoExchange(reply) {
    addMessages('demo', [
      { id: newId(), role: 'user', text: reply.fact_text, saidBy: reply.said_by },
      { id: newId(), role: 'assistant', results: [reply.result] },
    ])
  }

  // ---------------------------------------------------------------------------
  // Step-by-step demo ("Step through it myself")
  // ---------------------------------------------------------------------------
  async function startDemo() {
    setBusy(true)
    setError('')
    try {
      await api.reset('demo') // the demo has its own memory; start it fresh
      setEvent(null)
      setMessages((all) => ({ ...all, demo: [GREETING.demo] }))
      const status = await api.demoStatus() // how many facts the demo has
      setDemo({ step: 0, total: status.total, done: false, nextFact: status.next_fact })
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
      if (reply.result) {
        addDemoExchange(reply)
        await play(reply.result)
      }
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
      if (reply.result) {
        addDemoExchange(reply)
        await play(reply.result, 'demo')
      }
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
      warnings: lines.filter((l) => l.needs_review).length, // knock-on effects flagged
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
        if (!more) {
          await waitOrSkip(LAST_FACT_MS) // let the last fact sink in (Next skips this)
          if (!storyCancelled.current) await finishStory()
          return
        }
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
      setMessages((all) => ({ ...all, demo: [GREETING.demo] }))
      setSpace('demo')
      show(await loadEverything('demo'))
      storyCancelled.current = false
      storyPlaying.current = true
      setStory({ status: 'playing', phase: 'caption', current: 1, total: status.total, caption: status.next_caption })
      document.getElementById('workspace')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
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
      if (!more && !storyCancelled.current) {
        await waitOrSkip(LAST_FACT_MS)
        if (!storyCancelled.current) await finishStory()
      }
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
  async function exploreStory() {
    setSummary(null)
    const status = await api.demoStatus().catch(() => null)
    setDemo({ step: status?.step ?? 0, total: status?.total ?? 0, done: true, nextFact: null })
  }

  // ---------------------------------------------------------------------------
  // Clear / Download
  // ---------------------------------------------------------------------------
  async function clearMemory() {
    const what = space === 'demo' ? 'the demo memory' : 'everything you told MemoryMesh on this browser'
    if (!window.confirm(`Clear ${what}? This can't be undone. Tip: press "Download" first to keep a copy.`)) return
    try {
      await api.reset(space)
      setEvent(null)
      setAsOf(null)
      setMessages((all) => ({ ...all, [space]: [GREETING[space]] }))
      show(await loadEverything(space))
    } catch (e) {
      setError(e.message)
    }
  }

  // "Reset to demo": this memory becomes the whole demo story at once.
  async function resetToDemo() {
    if (busy || story) return
    const where = space === 'demo' ? 'the demo memory' : 'your memory'
    if (!window.confirm(`Replace ${where} with the full demo story? What's there now will be erased.`)) return
    setBusy(true)
    try {
      await api.demoLoad(space)
      setEvent(null)
      setAsOf(null)
      setMessages((all) => ({
        ...all,
        [space]: [GREETING[space], {
          id: newId(), role: 'assistant',
          intro: '↺ Reset to the demo story: Richal moved, changed jobs, got a rumour, '
            + 'and Server A was upgraded. Ask me about it, or try the time slider!',
        }],
      }))
      show(await loadEverything(space))
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  async function downloadMyMemory() {
    try {
      await downloadMemory(space)
    } catch (e) {
      setError(e.message)
    }
  }

  const reduced = motionPref === 'reduced'
  const tabButton = (id, label) => (
    <button role="tab" aria-selected={tab === id} aria-controls={id === 'chat' ? 'chat' : 'memory'}
      onClick={() => setTab(id)}
      className={`flex-1 rounded-xl px-4 py-2 font-semibold ${tab === id ? 'bg-white/15 text-white' : 'text-white/55'}`}>
      {label}
    </button>
  )

  return (
    <MotionConfig reducedMotion={reduced ? 'always' : 'never'}>
      <a href="#chat" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-xl focus:bg-ink focus:px-4 focus:py-2">
        Skip to the chat
      </a>
      <Background />
      <FlyingFact flight={flight} onDone={() => landFlight.current()} />

      <main className="mx-auto max-w-[1440px] px-4 pb-24 sm:px-6">
        {/* Help + Motion on/off: floating top-right on wide screens; on phones they sit
            at the top of the page instead, so they never cover the chat's Send button. */}
        <div className="flex justify-end gap-2 pt-3 sm:fixed sm:right-3 sm:top-3 sm:z-40 sm:pt-0">
          <button onClick={() => setWelcome(true)} aria-label="Show the introduction again"
            className="glass grid h-8 w-8 place-items-center rounded-full text-sm text-white/80 hover:text-white">?</button>
          <button onClick={toggleMotion} aria-pressed={motionPref === 'full'}
            className="glass rounded-full px-3.5 py-1.5 text-sm text-white/80 hover:text-white"
            title="Turn animations on or off">
            {motionPref === 'full' ? '✨ Motion on' : '⏸ Motion off'}
          </button>
        </div>
        <Hero demoActive={space === 'demo'} onStartDemo={startDemo} onStartStory={startStory} />

        {starting && <WakingUp />}
        {error && !starting && (
          <p role="alert" className="glass mb-4 rounded-2xl px-4 py-3 text-neon-red">😵 {error}</p>
        )}

        {/* Phones: switch between the two halves */}
        <div role="tablist" aria-label="Choose a view" className="glass sticky top-2 z-30 mb-3 flex gap-1 rounded-2xl p-1 lg:hidden">
          {tabButton('chat', '💬 Chat')}
          {tabButton('memory', `🧠 Memory${stats.remembered ? ` (${stats.remembered})` : ''}`)}
        </div>

        <div id="workspace" className="grid scroll-mt-4 items-start gap-6 lg:grid-cols-[minmax(340px,5fr)_7fr]">
          <ChatPanel
            className={`h-[calc(100vh-5rem)] lg:sticky lg:top-4 lg:flex lg:h-[calc(100vh-2rem)] ${tab === 'chat' ? '' : 'hidden'}`}
            messages={messages[space]}
            onSend={sendMessage}
            busy={busy}
            locked={!!story}
            inputRef={inputRef}
            instant={reduced}
            onTyped={markTyped}
            onShowMemory={() => setTab('memory')}
            compare={compare}
            onToggleCompare={() => setCompare((on) => !on)}
            top={demo && space === 'demo' && (
              <div className="border-b border-white/10 p-3">
                <DemoBar demo={demo} busy={busy} onNext={nextDemoFact} onExit={exitDemo} />
              </div>
            )}
          />
          <BrainPanel
            className={tab === 'memory' ? '' : 'hidden lg:block'}
            stats={stats}
            topics={topics}
            pastTopics={pastTopics}
            event={event}
            graph={graph}
            timeline={timeline}
            asOf={asOf}
            onTimeTravel={setAsOf}
            toolbar={<MemoryToolbar space={space} empty={topics.length === 0}
              onDownload={downloadMyMemory} onClear={clearMemory}
              onResetToDemo={resetToDemo} busy={busy || !!story} />}
          />
        </div>

        <div id="results" className="scroll-mt-6">
          <div className="mb-4 mt-14 flex flex-wrap items-baseline gap-x-3">
            <h2 className="text-3xl font-bold">📊 Proof: does it really work?</h2>
            <span className="text-white/45">a normal memory vs MemoryMesh, on the same stories</span>
          </div>
          <Results />
        </div>

        <div id="how-it-works" className="scroll-mt-6">
          <div className="mb-4 mt-14 flex flex-wrap items-baseline gap-x-3">
            <h2 className="text-3xl font-bold">How it works</h2>
            <span className="text-white/45">four steps, every time a fact arrives</span>
          </div>
          <HowItWorks />
        </div>

        <footer className={`mt-16 flex flex-wrap items-center justify-between gap-3 text-sm text-white/40 ${story ? 'pb-56' : ''}`}>
          <span>MemoryMesh · SNH'26 · works offline, AI optional</span>
          <span>🔒 Your memory is private to this browser: anonymous ID, no sign-up.</span>
          <a className="hover:text-white/70" href="/api/docs" target="_blank" rel="noreferrer">For developers</a>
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
      <AnimatePresence>
        {welcome && <Welcome onClose={closeWelcome} onStory={startStory} />}
      </AnimatePresence>
    </MotionConfig>
  )
}
