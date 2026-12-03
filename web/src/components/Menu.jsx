// The small menu in the top corner: the only thing on the front page besides
// the title, the box and the example chips. Everything else lives behind it.
import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { VOICE_LANGS, getVoiceLang, setVoiceLang } from '../lib/voice'

export const PAGES = [
  { id: 'home', label: 'Home', icon: '⌂', hint: 'Tell me something' },
  { id: 'memory', label: 'My memory', icon: '🧠', hint: 'Every topic, time travel, the graph' },
  { id: 'compare', label: 'Compare', icon: '⚖️', hint: 'A normal memory vs MemoryMesh' },
  { id: 'story', label: 'Story mode', icon: '▶', hint: 'The guided demo, about a minute' },
  { id: 'about', label: 'About', icon: 'ℹ️', hint: 'How it works' },
]

export default function Menu({ page, onGo, reduced, onToggleReduced, onReplayIntro }) {
  const [open, setOpen] = useState(false)
  const [voiceLang, setLang] = useState(() => getVoiceLang().id)
  const button = useRef(null)
  const panel = useRef(null)

  // Close with Esc or a click anywhere else; give focus back to the button.
  useEffect(() => {
    if (!open) return
    const onKey = (e) => { if (e.key === 'Escape') { setOpen(false); button.current?.focus() } }
    const onClick = (e) => {
      if (!panel.current?.contains(e.target) && !button.current?.contains(e.target)) setOpen(false)
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('pointerdown', onClick)
    panel.current?.querySelector('button')?.focus()
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('pointerdown', onClick)
    }
  }, [open])

  function go(id) {
    setOpen(false)
    onGo(id)
  }

  return (
    <div className="safe-top-right fixed z-50">
      <button ref={button} onClick={() => setOpen((o) => !o)}
        aria-label={open ? 'Close the menu' : 'Open the menu'} aria-expanded={open} aria-controls="main-menu"
        className="grid h-10 w-10 place-items-center rounded-full bg-ink/60 text-muted backdrop-blur transition-colors hover:bg-white/10 hover:text-head">
        {/* Three short lines that turn into an X */}
        <span aria-hidden className="relative block h-3 w-4">
          <span className={`absolute left-0 h-[1.5px] w-4 rounded bg-current transition-transform duration-200 ${open ? 'top-1.5 rotate-45' : 'top-0'}`} />
          <span className={`absolute left-0 top-1.5 h-[1.5px] w-4 rounded bg-current transition-opacity ${open ? 'opacity-0' : ''}`} />
          <span className={`absolute left-0 h-[1.5px] w-4 rounded bg-current transition-transform duration-200 ${open ? 'top-1.5 -rotate-45' : 'top-3'}`} />
        </span>
      </button>

      <AnimatePresence>
        {open && (
          <motion.nav ref={panel} id="main-menu" aria-label="Pages"
            initial={{ opacity: 0, y: -6, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -6, scale: 0.97 }} transition={{ duration: 0.16 }}
            className="glass absolute right-0 mt-2 w-64 origin-top-right rounded-3xl p-2"
            style={{ background: 'rgba(5,11,20,0.94)' }}>
            {PAGES.map((p) => (
              <button key={p.id} onClick={() => go(p.id)} aria-current={page === p.id ? 'page' : undefined}
                className={`flex w-full items-center gap-3 rounded-2xl px-3 py-2.5 text-left transition-colors ${
                  page === p.id ? 'bg-sea/15 text-head' : 'text-head/90 hover:bg-white/5 hover:text-head'}`}>
                <span aria-hidden className="grid w-6 place-items-center">{p.icon}</span>
                <span>
                  <span className="block font-medium">{p.label}</span>
                  <span className="block text-xs text-muted/70">{p.hint}</span>
                </span>
              </button>
            ))}

            {/* Settings: kept in here so the front page stays just the box. */}
            <div className="mx-3 my-2 border-t border-sea/15" />
            <div className="px-3 pb-1 pt-1 text-xs font-semibold uppercase tracking-widest text-muted/70">Settings</div>
            <button role="switch" aria-checked={reduced} onClick={onToggleReduced}
              className="flex w-full items-center justify-between rounded-2xl px-3 py-2.5 text-left text-head/90 hover:bg-white/5">
              <span>Reduce motion</span>
              <span aria-hidden className={`relative h-5 w-9 rounded-full transition-colors ${reduced ? 'bg-sea' : 'bg-white/15'}`}>
                <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-head transition-[left] ${reduced ? 'left-[1.15rem]' : 'left-0.5'}`} />
              </span>
            </button>
            <label className="flex w-full items-center justify-between gap-3 rounded-2xl px-3 py-2.5 text-head/90 hover:bg-white/5">
              <span>🎤 I speak</span>
              <select value={voiceLang} aria-label="Language you speak to the microphone"
                onChange={(e) => { setLang(e.target.value); setVoiceLang(e.target.value) }}
                className="source-select min-w-0 cursor-pointer appearance-none rounded-full border-0 bg-white/5 py-1 pl-2.5 pr-6 text-sm text-head hover:bg-white/10 focus:outline-none [&>option]:bg-ink">
                {VOICE_LANGS.map((l) => <option key={l.id} value={l.id}>{l.label}</option>)}
              </select>
            </label>
            <button onClick={() => { setOpen(false); onReplayIntro() }}
              className="flex w-full items-center rounded-2xl px-3 py-2.5 text-left text-head/90 hover:bg-white/5">
              ↺ Replay intro
            </button>
          </motion.nav>
        )}
      </AnimatePresence>
    </div>
  )
}
