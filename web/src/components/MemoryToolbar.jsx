// The controls next to "Your memory": a privacy badge, Download and Clear.
// Your memory is private to this browser: it uses an anonymous ID, no sign-up.
import { useState } from 'react'
import { motion } from 'framer-motion'

export default function MemoryToolbar({ space, empty, onDownload, onClear, onResetToDemo, busy }) {
  const [saving, setSaving] = useState(false)

  async function download() {
    setSaving(true)
    try { await onDownload() } finally { setSaving(false) }
  }

  return (
    <div className="flex flex-wrap items-center gap-2">
      <span
        className="glass rounded-full px-3 py-1 text-xs text-white/70"
        title="This browser has its own anonymous ID. Nobody else can see your memory."
      >
        🔒 {space === 'demo' ? 'Demo memory' : 'Private to this browser'}
      </span>
      <motion.button
        whileTap={{ scale: 0.95 }}
        onClick={download}
        disabled={saving || empty}
        className="glass rounded-full px-3.5 py-1.5 text-sm font-semibold text-white/85 hover:bg-white/10 disabled:opacity-40"
      >
        {saving ? 'Preparing…' : '⬇ Download'}
      </motion.button>
      <motion.button
        whileTap={{ scale: 0.95 }}
        onClick={onClear}
        disabled={empty}
        className="glass rounded-full px-3.5 py-1.5 text-sm font-semibold text-white/85 hover:bg-neon-red/15 hover:text-neon-red disabled:opacity-40"
      >
        🗑 Clear
      </motion.button>
      {/* The presenter's safety net: the whole demo story, filled in instantly. */}
      <motion.button
        whileTap={{ scale: 0.95 }}
        onClick={onResetToDemo}
        disabled={busy}
        title="Replace this memory with the full demo story, instantly"
        className="glass rounded-full px-3.5 py-1.5 text-sm font-semibold text-white/85 hover:bg-white/10 disabled:opacity-40"
      >
        ↺ Reset to demo
      </motion.button>
    </div>
  )
}
