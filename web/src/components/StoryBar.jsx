// The Story mode control bar, floating at the bottom of the screen.
// It shows the caption for the fact that is about to arrive ("Richal moves
// cities… watch the memory update"), progress, and Pause / Play / Next / Exit.
import { AnimatePresence, motion } from 'framer-motion'

export default function StoryBar({ story, captionMs, onPause, onPlay, onNext, onExit }) {
  const playing = story.status === 'playing'
  // Facts finished so far: the current one counts once it starts "acting".
  const finished = story.current - 1 + (story.phase === 'acting' ? 1 : 0)
  const progress = story.total ? finished / story.total : 0

  return (
    <motion.div
      initial={{ opacity: 0, y: 40 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: 40 }}
      transition={{ type: 'spring', stiffness: 260, damping: 26 }}
      className="fixed inset-x-3 bottom-3 z-40 mx-auto max-w-2xl lg:left-auto lg:right-6 lg:mx-0 lg:w-[min(42rem,54vw)]"
      role="region"
      aria-label="Story mode"
    >
      <div
        className="glass rounded-[1.75rem] px-5 py-4 shadow-[0_10px_60px_-10px_rgba(168,85,247,0.6)]"
        style={{ background: 'rgba(16,12,32,0.82)', borderColor: '#a855f766' }}
      >
        {/* Progress */}
        <div className="flex items-center gap-3 text-xs font-semibold uppercase tracking-widest text-neon-purple">
          <span>▶ Story mode</span>
          <span className="text-white/50">fact {story.current} of {story.total}</span>
          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-white/10">
            <motion.div
              className="h-full rounded-full bg-gradient-to-r from-neon-purple via-neon-pink to-neon-cyan"
              initial={false}
              animate={{ width: `${progress * 100}%` }}
              transition={{ duration: 0.6 }}
            />
          </div>
        </div>

        {/* Caption for the upcoming fact */}
        <div className="mt-2 min-h-[3.5rem]" aria-live="polite">
          <AnimatePresence mode="wait">
            <motion.p
              key={story.caption}
              initial={{ opacity: 0, y: 10, filter: 'blur(6px)' }}
              animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
              exit={{ opacity: 0, y: -10 }}
              transition={{ duration: 0.4 }}
              className="text-xl font-bold leading-snug text-white sm:text-2xl"
            >
              {story.caption}
            </motion.p>
          </AnimatePresence>
          <div className="mt-1 text-sm text-white/50">
            {story.phase === 'acting' && 'Watch the memory decide…'}
            {story.phase === 'caption' && playing && 'Next fact in a moment…'}
            {!playing && 'Paused. Press ▶ to continue, or ⏭ for one fact.'}
          </div>
          {/* A small timer that empties while the caption is shown */}
          {story.phase === 'caption' && playing && (
            <motion.div
              key={`timer-${story.step}`}
              className="mt-2 h-0.5 rounded-full bg-white/40"
              initial={{ width: '100%' }}
              animate={{ width: '0%' }}
              transition={{ duration: captionMs / 1000, ease: 'linear' }}
            />
          )}
        </div>

        {/* Controls */}
        <div className="mt-3 flex gap-2">
          {playing ? (
            <button onClick={onPause} className="rounded-2xl bg-white/10 px-4 py-2 font-semibold hover:bg-white/15">
              ⏸ Pause
            </button>
          ) : (
            <button onClick={onPlay}
              className="rounded-2xl bg-gradient-to-r from-neon-purple to-neon-pink px-4 py-2 font-bold">
              ▶ Play
            </button>
          )}
          <button onClick={onNext} className="rounded-2xl bg-white/10 px-4 py-2 font-semibold hover:bg-white/15"
            title={playing ? 'Skip the wait' : 'Play just the next fact'}>
            ⏭ Next
          </button>
          <button onClick={onExit} className="ml-auto rounded-2xl px-3 py-2 text-white/60 hover:text-white">
            ✕ Exit
          </button>
        </div>
      </div>
    </motion.div>
  )
}
