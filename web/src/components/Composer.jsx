// The one big message box, like a search engine's or a chat assistant's:
//
//   ┌──────────────────────────────────────────────────────┐
//   │ Tell me something…                                   │
//   │ Who said this? [🙋 Me ▾]                     🎤   ➤  │
//   └──────────────────────────────────────────────────────┘
//
// The same box takes facts ("I moved to Pune") and questions ("Where do I
// live?"); the backend works out which is which.
import { useState } from 'react'
import { motion } from 'framer-motion'
import VoiceButton from './VoiceButton'

export const SOURCES = [
  { id: 'me', label: 'Me', icon: '🙋' },
  { id: 'colleague', label: 'A colleague', icon: '🧑‍💼' },
  { id: 'website', label: 'A website', icon: '🌐' },
  { id: 'unknown', label: 'Unknown', icon: '👻' },
]

// ---------------------------------------------------------------------------
export default function Composer({ onSend, busy, locked, inputRef, autoFocus = false, examples = [] }) {
  const [text, setText] = useState('')
  const [source, setSource] = useState('me')
  const [voiceError, setVoiceError] = useState(null) // {message, steps?} or null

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
          <VoiceButton text={text} setText={setText} onError={setVoiceError} disabled={busy || locked} inputRef={inputRef} />
          <motion.button whileTap={{ scale: 0.92 }} disabled={busy || locked || !text.trim()} aria-label="Send"
            className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-sea text-lg font-bold text-ink transition-opacity disabled:bg-white/10 disabled:text-muted/70">
            ↑
          </motion.button>
        </div>
      </form>
      {voiceError && (
        <div className="mt-2 flex items-start gap-2 px-2 text-sm text-bad" role="alert">
          <div className="min-w-0 flex-1">
            <p>🎤 {voiceError.message}</p>
            {voiceError.steps && (
              <ol className="mt-1 list-decimal space-y-0.5 pl-5 text-muted">
                {voiceError.steps.map((step) => <li key={step}>{step}</li>)}
              </ol>
            )}
          </div>
          <button type="button" onClick={() => setVoiceError(null)} aria-label="Close this message"
            className="grid h-6 w-6 shrink-0 place-items-center rounded-full text-muted hover:bg-white/10 hover:text-head">✕</button>
        </div>
      )}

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
