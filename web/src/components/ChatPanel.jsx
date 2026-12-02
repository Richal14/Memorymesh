// The chat on the left: talk naturally, and MemoryMesh pulls out the facts.
// Statements are remembered, questions are answered, all in one conversation.
// Each assistant reply shows small cards saying, in plain English, what changed.
import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { NEON, glow, neonFor } from '../lib/look'

export const SOURCES = [
  { id: 'me', label: 'Me', icon: '🙋', hint: 'trusted most' },
  { id: 'colleague', label: 'Colleague', icon: '🧑‍💼', hint: 'second-hand' },
  { id: 'website', label: 'Website', icon: '🌐', hint: 'could be stale' },
  { id: 'unknown', label: 'Unknown', icon: '👻', hint: 'trusted least' },
]

// Clicking one sends it straight away. In this order they show every decision.
const EXAMPLES = [
  { text: 'I live in Delhi since 2024', source: 'me' },
  { text: 'I moved to Pune', source: 'me' },
  { text: 'Richal lives in Mumbai', source: 'unknown' },
  { text: 'I live in Pune', source: 'me' },
  { text: 'I drink tea at home and I drink coffee at work', source: 'me' },
  { text: 'Server A runs Python 3.11', source: 'website' },
  { text: 'Library X needs Python 3.11 on Server A', source: 'me' },
  { text: 'Server A migrated to Python 3.12', source: 'me' },
  { text: 'Where did I live in 2025?', source: 'me' },
  { text: 'What do I drink at work?', source: 'me' },
]

const iconFor = (id) => SOURCES.find((s) => s.id === id)?.icon

// ---------------------------------------------------------------------------
// Typing effect for answers. Screen readers get the full text at once
// (the typed letters are hidden from them), so nothing is read twice.
// ---------------------------------------------------------------------------
function Typewriter({ text, instant, onDone }) {
  const [count, setCount] = useState(instant ? text.length : 0)
  const finished = useRef(false)
  useEffect(() => {
    if (count >= text.length) {
      if (!finished.current) { finished.current = true; onDone?.() }
      return
    }
    const timer = setTimeout(() => setCount((c) => c + 1), 16)
    return () => clearTimeout(timer)
  }, [count, text, onDone])
  return (
    <>
      <span className="sr-only">{text}</span>
      <span aria-hidden>
        {text.slice(0, count)}
        {count < text.length && <span className="caret" />}
      </span>
    </>
  )
}

// One small card per fact: "🔄 Updated: Richal now lives in Pune."
function ResultCard({ result, onShowMemory }) {
  const colour = neonFor(result.card.colour)
  return (
    <div className="rounded-2xl border-l-4 bg-white/5 px-3 py-2" style={{ borderColor: colour }}>
      <div className="font-semibold" style={{ color: colour }}>
        {result.card.icon} {result.card.title}
      </div>
      <div className="text-sm text-white/70">{result.card.detail}</div>
      {result.warnings?.map((w) => (
        <div key={w.memory_id} className="mt-1.5 rounded-lg px-2 py-1 text-sm font-semibold"
          style={{ background: NEON.amber + '1f', color: NEON.amber }} role="alert">
          {w.message}
        </div>
      ))}
      {onShowMemory && (
        <button onClick={onShowMemory} className="mt-1 text-xs font-semibold text-neon-cyan lg:hidden">
          See it in your memory ›
        </button>
      )}
    </div>
  )
}

// Compare mode: the same question, answered by a normal memory and by MemoryMesh.
function CompareCard({ compare }) {
  const differs = !compare.same
  return (
    <div className="space-y-2">
      <div className="grid gap-2 sm:grid-cols-2">
        <div className="rounded-2xl px-3 py-2"
          style={{ background: differs ? NEON.red + '18' : 'rgba(255,255,255,0.05)',
                   boxShadow: differs ? `inset 0 0 0 1px ${NEON.red}55` : 'none' }}>
          <div className="text-xs font-semibold text-white/55">🗑️ Normal memory</div>
          <div className="mt-0.5" style={{ color: differs ? NEON.red : undefined }}>{compare.naive.answer}</div>
          {compare.naive.based_on_text && (
            <div className="mt-0.5 text-xs text-white/40">{compare.naive.based_on_text}</div>
          )}
        </div>
        <div className="rounded-2xl px-3 py-2"
          style={{ background: NEON.green + '14', boxShadow: `inset 0 0 0 1px ${NEON.green}55` }}>
          <div className="text-xs font-semibold text-white/55">🧠 MemoryMesh</div>
          <div className="mt-0.5" style={{ color: NEON.green }}>{compare.memorymesh.answer}</div>
          {compare.memorymesh.based_on_text && (
            <div className="mt-0.5 text-xs text-white/40">{compare.memorymesh.based_on_text}</div>
          )}
        </div>
      </div>
      <p className="text-xs text-white/55">
        {differs
          ? '⚖️ Different answers: the normal memory just trusts the last thing it heard.'
          : '⚖️ Same answer here: this one is easy for both.'}
      </p>
    </div>
  )
}

function AssistantMessage({ message, instant, onTyped, onShowMemory }) {
  if (message.pending) {
    return (
      <div className="flex items-center gap-1.5 px-2 py-3" aria-label="MemoryMesh is thinking">
        {[0, 1, 2].map((i) => (
          <motion.span key={i} className="h-2.5 w-2.5 rounded-full bg-white/60"
            animate={{ y: [0, -6, 0], opacity: [0.4, 1, 0.4] }}
            transition={{ duration: 0.8, repeat: Infinity, delay: i * 0.15 }} />
        ))}
      </div>
    )
  }
  const nothing = !message.results?.length && !message.answer && !message.notUnderstood?.length
  return (
    <div className="space-y-2">
      {message.intro && <p className="text-white/90">{message.intro}</p>}
      {message.error && <p className="text-neon-red">😵 {message.error}</p>}
      {message.results?.map((result) => (
        <ResultCard key={result.memory.id} result={result} onShowMemory={onShowMemory} />
      ))}
      {message.compare && <CompareCard compare={message.compare} />}
      {message.answer && !message.compare && (
        <div>
          <p className="text-white/95">
            <Typewriter text={message.answer.answer} instant={instant || message.typed}
              onDone={() => onTyped(message.id)} />
          </p>
          {(instant || message.typed) && message.answer.based_on_text && (
            <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="mt-1 text-xs text-white/45">
              📎 {message.answer.based_on_text}
            </motion.p>
          )}
        </div>
      )}
      {message.notUnderstood?.map((item) => (
        <p key={item.text} className="text-sm text-white/60">
          🤔 “{item.text}”: {item.reason}
        </p>
      ))}
      {nothing && !message.intro && !message.error && (
        <p className="text-white/70">I didn't find a fact there. Try something like “I live in Pune”.</p>
      )}
      {message.results?.length > 0 && (
        <p className="text-xs text-white/35">
          decided by {message.results.some((r) => r.decision.engine === 'llm') ? 'AI' : 'built-in rules'}
        </p>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Voice input (uses the browser's own speech recognition, when it has one)
// ---------------------------------------------------------------------------
const Recognition = typeof window !== 'undefined'
  ? window.SpeechRecognition || window.webkitSpeechRecognition
  : null

const VOICE_ERRORS = {
  'not-allowed': 'The microphone is blocked. Allow it in your browser to talk to me.',
  'service-not-allowed': 'The microphone is blocked. Allow it in your browser to talk to me.',
  'no-speech': "I didn't hear anything. Tap the microphone and try again.",
  'audio-capture': "I couldn't find a microphone.",
  network: 'Voice typing needs an internet connection. You can still type.',
}

function VoiceButton({ onText, onError, disabled }) {
  const [listening, setListening] = useState(false)
  const recognition = useRef(null)
  if (!Recognition) return null // this browser can't do it: no button at all

  function toggle() {
    if (listening) { recognition.current?.stop(); return }
    const rec = new Recognition()
    rec.lang = navigator.language || 'en-US'
    rec.interimResults = true
    rec.onresult = (e) => onText(Array.from(e.results).map((r) => r[0].transcript).join(' '))
    rec.onerror = (e) => onError(VOICE_ERRORS[e.error] || "Voice typing didn't work this time. You can still type.")
    rec.onend = () => setListening(false)
    recognition.current = rec
    onError('')
    rec.start()
    setListening(true)
  }

  return (
    <motion.button
      type="button"
      onClick={toggle}
      disabled={disabled}
      whileTap={{ scale: 0.9 }}
      aria-label={listening ? 'Stop listening' : 'Speak instead of typing'}
      aria-pressed={listening}
      className="relative grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-white/10 text-xl disabled:opacity-40"
    >
      {listening && (
        <motion.span className="absolute inset-0 rounded-2xl"
          style={{ boxShadow: glow(NEON.pink, 0.9) }}
          animate={{ opacity: [0.4, 1, 0.4] }} transition={{ duration: 1.2, repeat: Infinity }} />
      )}
      🎤
    </motion.button>
  )
}

// ---------------------------------------------------------------------------
// The panel
// ---------------------------------------------------------------------------
export default function ChatPanel({
  messages, onSend, busy, locked, inputRef, instant, onTyped, onShowMemory, top, className = '',
  compare = false, onToggleCompare,
}) {
  const [text, setText] = useState('')
  const [source, setSource] = useState('me')
  const [voiceError, setVoiceError] = useState('')
  const log = useRef(null)

  // Keep the newest message in view.
  useEffect(() => {
    const box = log.current
    if (box) box.scrollTo({ top: box.scrollHeight, behavior: instant ? 'auto' : 'smooth' })
  }, [messages, instant])

  async function send(message = text, who = source) {
    if (!message.trim() || busy || locked) return
    setText('')
    setSource(who)
    const ok = await onSend(message.trim(), who)
    if (!ok) setText(message)
  }

  // Arrow keys move between the "who said this?" options (like real radio buttons).
  function onSourceKey(e, index) {
    if (!['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp'].includes(e.key)) return
    e.preventDefault()
    const step = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : -1
    const next = SOURCES[(index + step + SOURCES.length) % SOURCES.length]
    setSource(next.id)
    document.getElementById(`source-${next.id}`)?.focus()
  }

  return (
    <section id="chat" aria-label="Chat with MemoryMesh"
      className={`glass flex min-w-0 flex-col overflow-hidden rounded-[1.75rem] ${className}`}>
      <header className="flex items-center gap-3 border-b border-white/10 px-5 py-3">
        <div className="grid h-9 w-9 place-items-center rounded-full bg-gradient-to-br from-neon-purple to-neon-cyan text-lg">🧠</div>
        <div>
          <h2 className="font-bold leading-tight">Talk to MemoryMesh</h2>
          <p className="text-xs text-white/50">Tell it facts, or ask it questions</p>
        </div>
      </header>

      {top}

      {/* The conversation.
          `relative` keeps the screen-reader copies (sr-only = position:absolute) INSIDE
          this scroll box. Without it they escaped to the panel, made it ~4000px "tall"
          inside, and the browser scrolled the whole panel: on a phone the header
          vanished and a big empty gap appeared under the input (rehearsal 3).
          Smaller minimum on phones so the guided-demo bar + input still fit. */}
      <div ref={log} role="log" aria-live="polite" aria-label="Conversation"
        className="relative min-h-[10rem] flex-1 space-y-4 overflow-y-auto px-4 py-4 sm:min-h-[16rem]">
        <AnimatePresence initial={false}>
          {messages.map((message) => (
            <motion.div key={message.id}
              initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }}
              className={message.role === 'user' ? 'flex justify-end' : 'flex items-start gap-2.5'}>
              {message.role === 'user' ? (
                <div className="max-w-[85%] rounded-3xl rounded-tr-md bg-gradient-to-r from-neon-purple to-neon-pink px-4 py-2.5 font-medium">
                  <span className="sr-only">You said: </span>
                  {message.text}
                  {message.source && message.source !== 'me' && (
                    <span className="ml-2 text-xs text-white/75">{iconFor(message.source)} {message.source}</span>
                  )}
                  {message.saidBy && message.saidBy !== 'you' && (
                    <span className="block text-xs text-white/75">said by {message.saidBy}</span>
                  )}
                </div>
              ) : (
                <>
                  <div aria-hidden className="mt-1 grid h-7 w-7 shrink-0 place-items-center rounded-full bg-gradient-to-br from-neon-purple to-neon-cyan text-sm">🧠</div>
                  <div className="min-w-0 max-w-[90%] flex-1 rounded-3xl rounded-tl-md bg-white/[0.06] px-4 py-3">
                    <span className="sr-only">MemoryMesh: </span>
                    <AssistantMessage message={message} instant={instant} onTyped={onTyped}
                      onShowMemory={onShowMemory} />
                  </div>
                </>
              )}
            </motion.div>
          ))}
        </AnimatePresence>
      </div>

      {/* Examples, who said it, and the input */}
      <div className="space-y-3 border-t border-white/10 px-4 py-3">
        <button type="button" onClick={onToggleCompare} aria-pressed={compare}
          className={`flex w-full items-center justify-between rounded-2xl px-3 py-2 text-left text-sm ${
            compare ? 'bg-neon-cyan/15 text-white ring-1 ring-neon-cyan/60' : 'bg-white/5 text-white/70 hover:bg-white/10'}`}>
          <span>⚖️ <b>Compare</b> with a normal memory {compare && <span className="text-white/60">· ask a question to see both answers</span>}</span>
          <span className={`rounded-full px-2 py-0.5 text-xs font-bold ${compare ? 'bg-neon-cyan text-ink' : 'bg-white/15'}`}>
            {compare ? 'ON' : 'OFF'}
          </span>
        </button>

        <div className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1" aria-label="Examples you can send">
          {EXAMPLES.map((example) => (
            <button key={example.text} onClick={() => send(example.text, example.source)}
              disabled={busy || locked}
              className="glass shrink-0 rounded-full px-3 py-1.5 text-sm text-white/85 hover:bg-white/10 disabled:opacity-40"
              title={`Send as: ${example.source}`}>
              <span aria-hidden className="mr-1">{iconFor(example.source)}</span>{example.text}
            </button>
          ))}
        </div>

        <div role="radiogroup" aria-label="Who said this?" className="flex flex-wrap items-center gap-1.5">
          <span className="mr-1 text-xs text-white/50">Who said it?</span>
          {SOURCES.map((option, index) => {
            const active = option.id === source
            return (
              <button key={option.id} id={`source-${option.id}`} type="button" role="radio"
                aria-checked={active} tabIndex={active ? 0 : -1}
                onClick={() => setSource(option.id)} onKeyDown={(e) => onSourceKey(e, index)}
                title={option.hint}
                className={`rounded-full px-2.5 py-1 text-sm transition-colors ${
                  active ? 'bg-neon-purple/30 text-white ring-1 ring-neon-purple' : 'text-white/60 hover:bg-white/10'}`}>
                <span aria-hidden>{option.icon}</span> {option.label}
              </button>
            )
          })}
        </div>

        <form onSubmit={(e) => { e.preventDefault(); send() }} className="flex items-center gap-2">
          <div ref={inputRef} className="glow-border min-w-0 flex-1 rounded-2xl p-[2px]">
            <input
              value={text}
              onChange={(e) => setText(e.target.value)}
              maxLength={2000} /* the server refuses longer messages */
              disabled={busy || locked}
              placeholder={locked ? 'Story mode is playing…' : 'Tell me something…'}
              aria-label="Tell me something, or ask a question"
              className="w-full rounded-[calc(1rem-2px)] bg-ink/95 px-4 py-3 text-lg text-white placeholder:text-white/35 focus:outline-none"
            />
          </div>
          <VoiceButton onText={setText} onError={setVoiceError} disabled={busy || locked} />
          <motion.button whileTap={{ scale: 0.92 }} disabled={busy || locked || !text.trim()}
            aria-label="Send"
            className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-gradient-to-r from-neon-purple to-neon-pink text-xl font-bold disabled:opacity-40">
            ➤
          </motion.button>
        </form>
        {voiceError && <p className="text-sm text-neon-red" role="alert">🎤 {voiceError}</p>}
      </div>
    </section>
  )
}
