// The one big message box, like a search engine's or a chat assistant's:
//
//   ┌──────────────────────────────────────────────────────┐
//   │ Tell me something…                                   │
//   │ Who said this? [🙋 Me ▾]                     🎤   ➤  │
//   └──────────────────────────────────────────────────────┘
//
// The same box takes facts ("I moved to Pune") and questions ("Where do I
// live?"); the backend works out which is which.
import { useRef, useState } from 'react'
import { motion } from 'framer-motion'
import { NEON, glow } from '../lib/look'

export const SOURCES = [
  { id: 'me', label: 'Me', icon: '🙋' },
  { id: 'colleague', label: 'A colleague', icon: '🧑‍💼' },
  { id: 'website', label: 'A website', icon: '🌐' },
  { id: 'unknown', label: 'Unknown', icon: '👻' },
]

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
    <motion.button type="button" onClick={toggle} disabled={disabled} whileTap={{ scale: 0.9 }}
      aria-label={listening ? 'Stop listening' : 'Speak instead of typing'} aria-pressed={listening}
      className="relative grid h-10 w-10 shrink-0 place-items-center rounded-full text-lg text-muted hover:bg-white/10 hover:text-head disabled:opacity-40">
      {listening && (
        <motion.span className="absolute inset-0 rounded-full" style={{ boxShadow: glow(NEON.sea, 0.9) }}
          animate={{ opacity: [0.4, 1, 0.4] }} transition={{ duration: 1.2, repeat: Infinity }} />
      )}
      🎤
    </motion.button>
  )
}

// ---------------------------------------------------------------------------
export default function Composer({ onSend, busy, locked, inputRef, autoFocus = false, examples = [] }) {
  const [text, setText] = useState('')
  const [source, setSource] = useState('me')
  const [voiceError, setVoiceError] = useState('')

  async function send(message = text, who = source) {
    if (!message.trim() || busy || locked) return
    setText('')
    const ok = await onSend(message.trim(), who)
    if (!ok) setText(message) // keep what was typed, so nothing is lost
  }

  return (
    <div>
      <form id="composer" onSubmit={(e) => { e.preventDefault(); send() }}
        ref={inputRef} className="composer rounded-[1.75rem] px-4 pb-2.5 pt-3.5 sm:px-5">
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={2000} /* the server refuses longer messages */
          disabled={busy || locked}
          autoFocus={autoFocus}
          placeholder={locked ? 'Story mode is playing…' : 'Tell me something, or ask…'}
          aria-label="Tell me something, or ask a question"
          className="w-full bg-transparent px-1 text-lg text-head placeholder:text-muted/70 focus:outline-none sm:text-xl"
        />
        <div className="mt-2 flex items-center gap-1">
          <label className="flex min-w-0 items-center gap-1.5 text-xs text-muted/70">
            <span className="hidden sm:inline">Who said this?</span>
            <span className="sr-only sm:hidden">Who said this?</span>
            <select value={source} onChange={(e) => setSource(e.target.value)} disabled={busy || locked}
              className="source-select cursor-pointer appearance-none rounded-full border-0 bg-white/5 py-1 pl-2.5 pr-6 text-xs text-muted hover:bg-white/10 focus:outline-none [&>option]:bg-ink">
              {SOURCES.map((s) => <option key={s.id} value={s.id}>{s.icon} {s.label}</option>)}
            </select>
          </label>
          <span className="flex-1" />
          <VoiceButton onText={setText} onError={setVoiceError} disabled={busy || locked} />
          <motion.button whileTap={{ scale: 0.92 }} disabled={busy || locked || !text.trim()} aria-label="Send"
            className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-sea text-lg font-bold text-ink transition-opacity disabled:bg-white/10 disabled:text-muted/70">
            ↑
          </motion.button>
        </div>
      </form>
      {voiceError && <p className="mt-2 px-2 text-sm text-bad" role="alert">🎤 {voiceError}</p>}

      {/* Example chips: one tap sends them (each with its own "who said it"). */}
      {examples.length > 0 && (
        <div className="mt-4 flex flex-wrap justify-center gap-2" aria-label="Examples you can send">
          {examples.map((example) => (
            <button key={example.text} type="button" onClick={() => send(example.text, example.source)}
              disabled={busy || locked}
              className="rounded-full border border-white/10 bg-white/[0.03] px-3.5 py-1.5 text-sm text-muted transition-colors hover:border-sea/50 hover:text-head disabled:opacity-40">
              {example.text}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
