// The whole app. Since the redesign it is calm, like a search engine:
//
//   Home       – the title, ONE big box and three example chips. After a message
//                the box glides to the top and the answer appears under it.
//   ☰ menu     – My memory · Compare · Story mode · About (top-right corner)
//
// Behind everything, the sea-blue neural mesh turns slowly and lights up
// while MemoryMesh is thinking. Each page has its own address (#/memory …),
// so the phone's Back button works.
//
// The interesting part is still play(): after the backend has decided what to
// do with a new fact, it runs the animation as a little story, step by step
// (see the "stages" explained at the top of TopicCard.jsx).
import { useCallback, useEffect, useRef, useState } from 'react'
import { AnimatePresence, MotionConfig, motion } from 'framer-motion'
import { api, downloadMemory, loadEverything, withRetry } from './lib/api'
import { neonFor, topicKey } from './lib/look'
import NeuralMesh from './components/NeuralMesh'
import Menu, { PAGES } from './components/Menu'
import Home from './components/Home'
import { AboutPage, ComparePage, Page } from './components/Pages'
import BrainPanel from './components/BrainPanel'
import DemoBar from './components/DemoBar'
import FlyingFact from './components/FlyingFact'
import StoryBar from './components/StoryBar'
import StorySummary from './components/StorySummary'
import WakingUp from './components/WakingUp'
import MemoryToolbar from './components/MemoryToolbar'
import { ResultCard } from './components/Reply'
import Intro from './components/Intro'
import { centreOf, meshAdd, meshReject, meshRetrieve } from './lib/meshBus'

const EMPTY_STATS = { remembered: 0, updated: 0, ignored: 0, decisions: 0, topics: 0 }
const TODAY = new Date().toISOString().slice(0, 10)
const EMPTY_TIMELINE = { start: TODAY, end: TODAY, dates: [] }
const CAPTION_MS = 2600 // how long Story mode shows a caption before the fact arrives
const BETWEEN_MS = 1300 // pause after each fact, so the animation can be watched
// The last fact is the story's climax (the dependency warning): keep it on screen
// a little longer before the summary covers it. Found in rehearsal.
const LAST_FACT_MS = 4000

// Fewer animations: follows the device's "reduce motion" setting, unless the
// person chose otherwise with the switch in the ☰ menu (remembered in the
// browser as "reduce" or "full").
const REDUCE_QUERY = '(prefers-reduced-motion: reduce)'
const MOTION_KEY = 'mm-motion'
function savedMotionChoice() {
  try {
    const saved = localStorage.getItem(MOTION_KEY)
    return saved === 'reduce' || saved === 'full' ? saved : null
  } catch { return null } // storage blocked: just follow the device
}
function useReducedMotion() {
  const [device, setDevice] = useState(() => window.matchMedia(REDUCE_QUERY).matches)
  const [choice, setChoice] = useState(savedMotionChoice)
  useEffect(() => {
    const query = window.matchMedia(REDUCE_QUERY)
    const onChange = () => setDevice(query.matches)
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [])
  const reduced = choice ? choice === 'reduce' : device
  function toggle() {
    const next = reduced ? 'full' : 'reduce'
    setChoice(next)
    try { localStorage.setItem(MOTION_KEY, next) } catch { /* not important */ }
  }
  return [reduced, toggle]
}

// The intro plays on the first visit in each browser session. For screenshots,
// "?intro=3" shows the intro standing still at 3 seconds.
const TIP_KEY = 'mm-replay-tip' // localStorage: the "click the logo" tip was shown
const FREEZE_AT = (() => {
  const value = new URLSearchParams(window.location.search).get('intro')
  return value !== null && value !== '' && !Number.isNaN(Number(value)) ? Number(value) : null
})()
// Every new visit of the link plays the intro (every time the page loads on
// Home). Moving between pages never reloads, so it never replays then, and a
// link straight to a page (#/compare…) skips it.
function introNeeded() {
  if (FREEZE_AT !== null) return true
  return pageFromHash() === 'home'
}

// Which page the address points at: "#/memory" -> "memory"; anything else -> home.
function pageFromHash() {
  const id = window.location.hash.replace(/^#\/?/, '')
  return PAGES.some((p) => p.id === id) ? id : 'home'
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
// Wait until React has drawn the latest changes on screen. Browsers stop
// drawing frames in hidden tabs, so never wait more than 150 ms for it.
const afterPaint = () => Promise.race([
  new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))),
  sleep(150),
])

export default function App() {
  const [page, setPage] = useState(pageFromHash)
  const [space, setSpace] = useState('main') // "main" or "demo"
  const [topics, setTopics] = useState([])
  const [stats, setStats] = useState(EMPTY_STATS)
  const [graph, setGraph] = useState({ nodes: [], links: [] })
  const [timeline, setTimeline] = useState(EMPTY_TIMELINE)
  const [asOf, setAsOf] = useState(null) // time travel: a day, or null for today
  const [pastTopics, setPastTopics] = useState([])
  const [turn, setTurn] = useState(null) // Home: the last message and its reply
  const [event, setEvent] = useState(null) // what just happened (drives the animations)
  const [flight, setFlight] = useState(null) // the fact currently flying to its card
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [demo, setDemo] = useState(null) // step-by-step demo progress
  const [story, setStory] = useState(null) // Story mode: { status, phase, current, total, caption }
  const [storyLast, setStoryLast] = useState(null) // the demo fact that arrived last
  const [summary, setSummary] = useState(null) // the "Story complete" totals
  const [starting, setStarting] = useState(false) // backend not answering yet: keep trying
  const [reduced, toggleReduced] = useReducedMotion()
  const [introPlaying, setIntroPlaying] = useState(introNeeded)
  const [introKey, setIntroKey] = useState(0) // a new number restarts the intro
  const [introForced, setIntroForced] = useState(false) // a replay plays in full motion
  const [showTip, setShowTip] = useState(false) // "Tip: click the logo to replay"
  // The intro's own motion: reduced like everything else, unless replayed by hand.
  const introReduced = reduced && !introForced
  const inputRef = useRef(null)
  const landFlight = useRef(() => {})

  // Story mode runs as a long async loop. Refs (not state) let that loop see
  // Pause / Play / Exit immediately, without waiting for React to re-render.
  const storyPlaying = useRef(false) // true = keep going on its own
  const storyRunning = useRef(false) // true = the loop (or one step) is in progress
  const storyCancelled = useRef(false) // true = Exit was pressed
  const skipped = useRef(false) // true = Next was pressed during a wait
  const skipWait = useRef(() => {}) // ends the current wait early
  const reducedRef = useRef(reduced) // the loop reads the latest motion setting
  reducedRef.current = reduced

  // Tell the CSS (flowing graph links, blinking caret…) whether to animate.
  useEffect(() => { document.documentElement.dataset.motion = reduced ? 'reduced' : 'full' }, [reduced])

  // Follow the address bar (menu clicks, and the Back / Forward buttons).
  useEffect(() => {
    const onHash = () => setPage(pageFromHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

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
  // Animations
  // ---------------------------------------------------------------------------
  // Fly a glowing copy of the fact from the message box to its chip, then resolve.
  async function fly(event) {
    const targetId = event.duplicate ? event.relatedId : event.memoryId
    const target = document.querySelector(`[data-mem-id="${targetId}"]`)
    const input = inputRef.current
    // Nothing to fly between if either end is hidden (e.g. Story mode has no box).
    if (!target || !input || !target.offsetParent || !input.offsetParent
        || reducedRef.current) return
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
    // The background network shows it too (the cards above say it in words):
    // a new dot joins, a red spark fades out, or light runs to the fact it knew.
    const from = centreOf(inputRef.current)
    if (event.duplicate) meshRetrieve(centreOf(document.querySelector(`[data-mem-id="${event.relatedId}"]`)) || from)
    else if (event.action === 'REJECT') meshReject(from)
    else meshAdd(from)
    // 4. Ignored facts then slide into the "Ignored" pile.
    if (event.action === 'REJECT' && !event.duplicate) {
      await sleep(1700)
      setEvent({ ...event, stage: 'settled' })
    }
  }

  // ---------------------------------------------------------------------------
  // Home: send a message; every fact animates in, any question is answered
  // ---------------------------------------------------------------------------
  async function sendMessage(text, source) {
    if (busy || story) return false
    setBusy(true)
    setError('')
    setAsOf(null) // back to today, so the change can be seen
    setEvent(null)
    setTurn({ text, source, pending: true })
    try {
      const data = await api.chat(space, text, source)
      setTurn({ text, source, results: data.results, answer: data.answer, notUnderstood: data.not_understood })
      await afterPaint() // let the result card and topic card appear first
      // A question: memories are looked up, so light runs through the network to the answer.
      if (data.answer) meshRetrieve(centreOf(document.getElementById('answer')))
      for (const result of data.results) await play(result)
      return true
    } catch (e) {
      setTurn({ text, source, error: e.message })
      return false
    } finally {
      setBusy(false)
    }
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
      setStoryLast(null)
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
        setStoryLast(reply)
        await play(reply.result, 'demo')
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
    setStoryLast(null)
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
        setStoryLast(reply)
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
    setStoryLast(null)
    try {
      await api.reset('demo') // Story mode always starts from an empty demo memory
      const status = await api.demoStatus()
      setSpace('demo')
      show(await loadEverything('demo'))
      storyCancelled.current = false
      storyPlaying.current = true
      setStory({ status: 'playing', phase: 'caption', current: 1, total: status.total, caption: status.next_caption })
      window.scrollTo({ top: 0, behavior: reducedRef.current ? 'auto' : 'smooth' })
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
  // Clear / Download / Reset to demo (the "My memory" toolbar)
  // ---------------------------------------------------------------------------
  async function clearMemory() {
    const what = space === 'demo' ? 'the demo memory' : 'everything you told MemoryMesh on this browser'
    if (!window.confirm(`Clear ${what}? This can't be undone. Tip: press "Download" first to keep a copy.`)) return
    try {
      await api.reset(space)
      setEvent(null)
      setAsOf(null)
      setTurn(null)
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
      setTurn(null)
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

  // ---------------------------------------------------------------------------
  // Pages
  // ---------------------------------------------------------------------------
  // Leaving the Story mode page (menu OR the Back button): stop the story and
  // switch back to your own memory, so Home never writes into the demo memory.
  const storyActive = !!(story || demo || summary)
  useEffect(() => {
    if (page !== 'story' && storyActive) exitStory()
  }, [page]) // eslint-disable-line react-hooks/exhaustive-deps -- only when the page changes

  // The intro finished (or was skipped): remember it for this session, then
  // put the cursor in the message box once the app has faded in.
  function endIntro() {
    setIntroPlaying(false)
    // A replay forced full motion: keep it until the ball has shrunk (1.2 s),
    // then go back to what this device asks for.
    setTimeout(() => setIntroForced(false), 1500)
    setTimeout(() => document.querySelector('#composer input')?.focus(), 1300)
    // The very first time in this browser: a 4-second tip about the logo.
    let tipSeen = true
    try { tipSeen = !!localStorage.getItem(TIP_KEY); localStorage.setItem(TIP_KEY, '1') } catch { /* skip the tip */ }
    if (!tipSeen) {
      setTimeout(() => setShowTip(true), 1400) // once the app has faded in
      setTimeout(() => setShowTip(false), 1400 + 4000)
    }
  }

  // Replay the intro: the logo, the corner pill, the R key, the menu and About.
  // The person asked for it, so it plays in full even when the device asks
  // for reduced motion.
  function replayIntro() {
    if (introPlaying) return
    window.scrollTo({ top: 0 })
    setShowTip(false)
    setIntroForced(true)
    setIntroKey((k) => k + 1)
    setIntroPlaying(true)
  }

  // While the intro plays, quietly wake the free server up (it sleeps after 15
  // quiet minutes), so the text box is ready when the intro ends. The memory
  // itself also starts loading at once (see "Load everything" above).
  useEffect(() => {
    if (introPlaying) api.health().catch(() => {})
  }, [introPlaying])

  // R replays the intro, unless you're typing (or holding Ctrl/Alt/⌘).
  useEffect(() => {
    const onKey = (e) => {
      if (e.key !== 'r' && e.key !== 'R') return
      if (e.ctrlKey || e.metaKey || e.altKey || e.repeat) return
      const el = e.target
      if (el instanceof HTMLElement && (el.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName))) return
      if (introPlaying || story) return
      replayIntro()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }) // re-subscribes each render, so it always sees the latest state

  function go(id) {
    // "Home" while already home: start afresh (the box glides back to the middle).
    if (id === 'home' && page === 'home') setTurn(null)
    if (id === 'home') history.pushState(null, '', window.location.pathname) // no "#" left over
    else window.location.hash = `/${id}`
    setPage(id)
    window.scrollTo({ top: 0 })
  }

  const thinking = busy || story?.phase === 'acting'

  const brain = (
    <BrainPanel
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
  )

  function pageContent() {
    switch (page) {
      case 'memory':
        return (
          <Page title="My memory" subtitle="Everything you told MemoryMesh: what's true now, what changed, and how it all connects.">
            {starting && <WakingUp />}
            {error && !starting && <p role="alert" className="mb-4 text-bad">😵 {error}</p>}
            {brain}
          </Page>
        )
      case 'compare':
        return <ComparePage onGo={go} />
      case 'about':
        return <AboutPage onReplayIntro={replayIntro} />
      case 'story':
        return (
          <Page title="Story mode"
            subtitle="Richal's story, one fact at a time: every kind of decision in about a minute. It uses its own demo memory, so yours isn't touched.">
            {error && <p role="alert" className="mb-4 text-bad">😵 {error}</p>}
            {!storyActive ? (
              <div className="flex flex-wrap gap-3">
                <motion.button whileHover={{ scale: 1.03 }} whileTap={{ scale: 0.97 }} onClick={startStory}
                  className="rounded-full bg-sea px-6 py-3 text-lg font-bold text-ink shadow-[0_0_30px_rgba(30,200,224,0.45)]">
                  ▶ Play the story
                </motion.button>
                <button onClick={startDemo} disabled={busy}
                  className="glass rounded-full px-6 py-3 text-lg font-semibold text-head/90 hover:text-head disabled:opacity-40">
                  Step through it myself
                </button>
              </div>
            ) : (
              <div className={`space-y-5 ${story ? 'pb-56' : ''}`}>
                {demo && <DemoBar demo={demo} busy={busy} onNext={nextDemoFact} onExit={exitStory} />}
                <AnimatePresence mode="wait">
                  {storyLast?.result && (
                    <motion.div key={storyLast.result.memory.id} className="max-w-2xl space-y-2"
                      initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
                      <p className="px-1 text-muted">
                        “{storyLast.fact_text}”
                        {storyLast.said_by && storyLast.said_by !== 'you' && (
                          <span className="text-muted/70"> · said by {storyLast.said_by}</span>
                        )}
                      </p>
                      <ResultCard result={storyLast.result} />
                    </motion.div>
                  )}
                </AnimatePresence>
                {brain}
              </div>
            )}
          </Page>
        )
      default:
        return (
          <Home turn={turn} topics={topics} event={event} onSend={sendMessage} busy={busy}
            inputRef={inputRef} reduced={reduced} starting={starting} error={error}
            onReplay={replayIntro} showTip={showTip} />
        )
    }
  }

  return (
    <MotionConfig reducedMotion={reduced ? 'always' : 'never'}>
      <a href="#composer" onClick={(e) => { e.preventDefault(); go('home'); setTimeout(() => document.querySelector('#composer input')?.focus(), 300) }}
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-xl focus:bg-ink focus:px-4 focus:py-2">
        Skip to the message box
      </a>
      {/* reduced: still background. gentle: the calm 5 s intro (reduce motion on,
          unless the visitor replayed it on purpose). Can't draw → skip the intro. */}
      <NeuralMesh intro={introPlaying} introKey={introKey} freezeAt={FREEZE_AT}
        thinking={thinking} reduced={reduced} gentle={introReduced}
        interactive={page === 'home' && !introPlaying}
        onCannotDraw={() => { if (introPlaying) endIntro() }} />
      <AnimatePresence>
        {introPlaying && <Intro key={introKey} frozen={FREEZE_AT !== null} onDone={endIntro} />}
      </AnimatePresence>
      <FlyingFact flight={flight} onDone={() => landFlight.current()} />
      {!introPlaying && (
        <Menu page={page} onGo={go} reduced={reduced} onToggleReduced={toggleReduced} onReplayIntro={replayIntro} />
      )}

      {/* The app fades in as the intro's ball shrinks into the background.
          While the intro plays it is invisible and can't be clicked (inert). */}
      <motion.main initial={false} inert={introPlaying || undefined} aria-hidden={introPlaying || undefined}
        animate={{ opacity: introPlaying ? 0 : 1 }}
        transition={{ duration: introPlaying ? 0 : 0.9, delay: introPlaying ? 0 : 0.35 }}>
        <AnimatePresence mode="wait" initial={false}>
          <motion.div key={page}
            initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -10 }}
            transition={{ duration: 0.22 }}>
            {pageContent()}
          </motion.div>
        </AnimatePresence>
      </motion.main>

      {/* Story mode: the control bar while playing, the summary at the end */}
      <AnimatePresence>
        {story && page === 'story' && (
          <StoryBar story={story} captionMs={CAPTION_MS}
            onPause={pauseStory} onPlay={resumeStory} onNext={nextStoryFact} onExit={exitStory} />
        )}
      </AnimatePresence>
      <AnimatePresence>
        {summary && (
          <StorySummary summary={summary} confetti={!reduced}
            onReplay={startStory} onExplore={exploreStory} onExit={exitStory} />
        )}
      </AnimatePresence>
    </MotionConfig>
  )
}
