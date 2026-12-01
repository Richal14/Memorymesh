// "Tell me something…": the big glowing input, example chips and the
// "Who said this?" picker.
import { useState } from 'react'
import { motion } from 'framer-motion'

export const SOURCES = [
  { id: 'me', label: 'Me', icon: '🙋', hint: 'trusted most' },
  { id: 'colleague', label: 'Colleague', icon: '🧑‍💼', hint: 'second-hand' },
  { id: 'website', label: 'Website', icon: '🌐', hint: 'could be stale' },
  { id: 'unknown', label: 'Unknown', icon: '👻', hint: 'trusted least' },
]

// Clicking a chip sends it straight away. In this order they show every decision.
const EXAMPLES = [
  { text: 'I live in Delhi since 2024', source: 'me' },
  { text: 'I moved to Pune', source: 'me' },
  { text: 'Richal lives in Mumbai', source: 'unknown' },
  { text: 'I live in Pune', source: 'me' },
  { text: 'I drink tea at home', source: 'me' },
  { text: 'I drink coffee at work', source: 'me' },
  { text: 'Server A runs Python 3.11', source: 'website' },
  { text: 'Library X needs Python 3.11 on Server A', source: 'me' }, // a dependency
  { text: 'Server A migrated to Python 3.12', source: 'me' },
]

const iconFor = (id) => SOURCES.find((s) => s.id === id)?.icon

// `locked` = Story mode is playing, so typing is paused until it ends.
export default function FactInput({ onRemember, busy, locked = false, inputRef }) {
  const [text, setText] = useState('')
  const [source, setSource] = useState('me')

  async function send(sentence = text, who = source) {
    if (!sentence.trim() || busy) return
    setText(sentence)
    setSource(who)
    const ok = await onRemember(sentence, who)
    if (ok) setText('')
  }

  return (
    <section className="space-y-5">
      {/* The glowing input: a spinning rainbow border around a dark glass box. */}
      <div ref={inputRef} className="glow-border rounded-[2rem] p-[2px] shadow-[0_0_60px_-10px_rgba(168,85,247,0.6)]">
        <form
          onSubmit={(e) => { e.preventDefault(); send() }}
          className="flex flex-col gap-3 rounded-[calc(2rem-2px)] bg-ink/90 p-3 sm:flex-row sm:items-center"
        >
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            disabled={busy}
            placeholder="Tell me something…"
            aria-label="Tell me something"
            className="min-w-0 flex-1 bg-transparent px-4 py-3 text-xl text-white placeholder:text-white/35 focus:outline-none sm:text-2xl"
          />
          <motion.button
            whileHover={{ scale: busy ? 1 : 1.04 }}
            whileTap={{ scale: 0.96 }}
            disabled={busy || !text.trim()}
            className="rounded-[1.4rem] bg-gradient-to-r from-neon-purple via-neon-pink to-neon-cyan px-7 py-3.5 text-lg font-bold text-white shadow-lg disabled:opacity-40"
          >
            {locked ? 'Story playing…' : busy ? 'Thinking…' : 'Remember ✨'}
          </motion.button>
        </form>
      </div>

      {/* Example chips */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="mr-1 text-sm text-white/45">Try:</span>
        {EXAMPLES.map((example) => (
          <motion.button
            key={example.text}
            whileHover={{ y: -2, scale: 1.03 }}
            whileTap={{ scale: 0.95 }}
            disabled={busy}
            onClick={() => send(example.text, example.source)}
            className="glass rounded-full px-3.5 py-1.5 text-sm text-white/85 transition-colors hover:bg-white/10 disabled:opacity-40"
            title={`Send as: ${example.source}`}
          >
            <span className="mr-1">{iconFor(example.source)}</span>
            {example.text}
          </motion.button>
        ))}
      </div>

      {/* Who said this? */}
      <div>
        <div className="mb-2 text-sm font-medium text-white/55">Who said this?</div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4" role="radiogroup" aria-label="Who said this?">
          {SOURCES.map((option) => {
            const active = option.id === source
            return (
              <motion.button
                key={option.id}
                type="button"
                role="radio"
                aria-checked={active}
                onClick={() => setSource(option.id)}
                whileTap={{ scale: 0.95 }}
                className={`relative rounded-2xl px-3 py-3 text-left transition-colors ${
                  active ? 'bg-white/12 text-white' : 'glass text-white/70 hover:bg-white/8'
                }`}
              >
                {active && (
                  <motion.span
                    layoutId="source-highlight"
                    className="absolute inset-0 rounded-2xl ring-2 ring-neon-purple shadow-[0_0_24px_rgba(168,85,247,0.55)]"
                    transition={{ type: 'spring', stiffness: 400, damping: 30 }}
                  />
                )}
                <span className="relative flex items-center gap-2.5">
                  <span className="text-2xl">{option.icon}</span>
                  <span>
                    <span className="block font-semibold">{option.label}</span>
                    <span className="block text-xs text-white/45">{option.hint}</span>
                  </span>
                </span>
              </motion.button>
            )
          })}
        </div>
      </div>
    </section>
  )
}
