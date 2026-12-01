// "Ask your memory": a chat where answers type themselves out, followed by a
// small "based on" line saying where the answer came from.
import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { api } from '../lib/api'

const SUGGESTIONS = ['Where does Richal live?', 'What does Richal drink?', 'What does Server A run?']

// Reveals `text` one character at a time, then calls onDone once.
function Typewriter({ text, onDone }) {
  const [count, setCount] = useState(0)
  const finished = useRef(false)
  useEffect(() => {
    if (count >= text.length) {
      if (!finished.current) { finished.current = true; onDone() }
      return
    }
    const timer = setTimeout(() => setCount((c) => c + 1), 18)
    return () => clearTimeout(timer)
  }, [count, text, onDone])
  return (
    <>
      {text.slice(0, count)}
      {count < text.length && <span className="caret" />}
    </>
  )
}

function AnswerBubble({ message, onTyped }) {
  const [typed, setTyped] = useState(message.typed)
  const done = () => { setTyped(true); onTyped() }
  return (
    <div className="flex items-start gap-3">
      <div className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-gradient-to-br from-neon-purple to-neon-cyan text-lg">🧠</div>
      <div className="glass max-w-[85%] rounded-3xl rounded-tl-md px-4 py-3">
        <div className="text-white/95">
          {typed ? message.text : <Typewriter text={message.text} onDone={done} />}
        </div>
        <AnimatePresence>
          {typed && message.basedOn && (
            <motion.div
              initial={{ opacity: 0, y: 4 }}
              animate={{ opacity: 1, y: 0 }}
              className="mt-1.5 text-xs text-white/45"
            >
              📎 {message.basedOn}
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  )
}

export default function AskChat({ space }) {
  const [messages, setMessages] = useState([])
  const [question, setQuestion] = useState('')
  const [waiting, setWaiting] = useState(false)
  const bottom = useRef(null)

  // A new memory space means a new conversation.
  // (Braces matter: an effect may only return a clean-up function, and in new
  // browsers scrollIntoView() returns a Promise, which would crash React.)
  useEffect(() => { setMessages([]) }, [space])
  useEffect(() => {
    if (messages.length) bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [messages, waiting])

  async function send(text = question) {
    if (!text.trim() || waiting) return
    setQuestion('')
    setMessages((m) => [...m, { role: 'user', text }])
    setWaiting(true)
    try {
      const reply = await api.ask(space, text)
      setMessages((m) => [...m, { role: 'ai', text: reply.answer, basedOn: reply.based_on_text, typed: false }])
    } catch (error) {
      setMessages((m) => [...m, { role: 'ai', text: error.message, typed: false }])
    } finally {
      setWaiting(false)
    }
  }

  // Remember that a message finished typing, so it doesn't retype on re-render.
  const markTyped = (index) =>
    setMessages((m) => m.map((msg, i) => (i === index ? { ...msg, typed: true } : msg)))

  return (
    <section className="glass rounded-[1.75rem] p-4 sm:p-6">
      <div className="max-h-[26rem] space-y-4 overflow-y-auto pr-1">
        {messages.length === 0 && (
          <p className="py-6 text-center text-white/45">Ask anything about what MemoryMesh remembers.</p>
        )}
        {messages.map((message, i) =>
          message.role === 'user' ? (
            <motion.div key={i} initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} className="flex justify-end">
              <div className="max-w-[85%] rounded-3xl rounded-tr-md bg-gradient-to-r from-neon-purple to-neon-pink px-4 py-3 font-medium">
                {message.text}
              </div>
            </motion.div>
          ) : (
            <motion.div key={i} initial={{ opacity: 0, x: -20 }} animate={{ opacity: 1, x: 0 }}>
              <AnswerBubble message={message} onTyped={() => markTyped(i)} />
            </motion.div>
          ),
        )}
        {waiting && (
          <div className="flex items-center gap-1.5 pl-12" aria-label="Thinking">
            {[0, 1, 2].map((i) => (
              <motion.span
                key={i}
                className="h-2.5 w-2.5 rounded-full bg-white/60"
                animate={{ y: [0, -6, 0], opacity: [0.4, 1, 0.4] }}
                transition={{ duration: 0.8, repeat: Infinity, delay: i * 0.15 }}
              />
            ))}
          </div>
        )}
        <div ref={bottom} />
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        {SUGGESTIONS.map((s) => (
          <button key={s} onClick={() => send(s)} disabled={waiting}
            className="glass rounded-full px-3 py-1 text-sm text-white/75 hover:bg-white/10 disabled:opacity-40">
            {s}
          </button>
        ))}
      </div>

      <form onSubmit={(e) => { e.preventDefault(); send() }} className="mt-3 flex gap-2">
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask your memory…"
          aria-label="Ask your memory"
          className="glass min-w-0 flex-1 rounded-2xl px-4 py-3 text-white placeholder:text-white/35 focus:outline-none focus:ring-2 focus:ring-neon-cyan/60"
        />
        <motion.button whileTap={{ scale: 0.94 }} disabled={waiting || !question.trim()}
          className="rounded-2xl bg-neon-cyan px-5 font-bold text-ink disabled:opacity-40">
          Ask
        </motion.button>
      </form>
    </section>
  )
}
