// One topic ("Where Richal lives") as a glass card with three areas:
//   Now      – what is believed right now (green, with a confidence bar)
//   History  – older facts, struck through, oldest first
//   Ignored  – a faded red pile of facts that were not believed
//
// Every fact chip has layoutId="mem-<id>". When a fact moves from "Now" to
// "History" (or from the spotlight to the "Ignored" pile), Framer Motion sees
// the same id in a new place and animates it there smoothly.
//
// `event` describes what just happened and which stage the animation is in:
//   leaving  – (replace) the old fact gets struck through, before anything moves
//   arriving – the new data is shown; the incoming chip is hidden while it flies
//   landed   – the chip has arrived: pop / shake / pulse depending on the decision
//   settled  – (reject) the shaken chip slides into the Ignored pile
import { AnimatePresence, motion } from 'framer-motion'
import { NEON, captionFor, glow, neonFor, shortReason, topicKey } from '../lib/look'

const SPRING = { type: 'spring', stiffness: 380, damping: 30 }

// ---------------------------------------------------------------------------
function NowChip({ line, event }) {
  const isNew = event?.memoryId === line.id
  const isOld = event?.relatedId === line.id
  const hidden = isNew && event.stage === 'arriving' && !event.duplicate
  const leaving = isOld && event.stage === 'leaving'
  const landed = event?.stage === 'landed'
  const pop = isNew && landed && !event.duplicate && event.action !== 'COEXIST'
  const snap = isNew && landed && event.action === 'COEXIST'
  const pulse = isOld && landed && event.duplicate
  // A fact this one relies on just changed: shake it in amber.
  const alarm = landed && (event?.warnings || []).some((w) => w.memory_id === line.id)

  // While a duplicate is flying in, show the bar at its old size; it grows on landing.
  const confirmations = isOld && event.duplicate && !landed
    ? Math.max(0, line.confirmations - 1)
    : line.confirmations
  const certainty = Math.min(1, line.confidence + 0.08 * confirmations)

  let animate = { opacity: 1, scale: 1, x: 0, filter: 'grayscale(0)' }
  if (hidden) animate = { opacity: 0, scale: 0.6 }
  if (leaving) animate = { opacity: 0.55, scale: 0.9, filter: 'grayscale(1)', transition: { delay: 0.55, duration: 0.4 } }
  if (pop) animate = { opacity: 1, scale: [0.55, 1.16, 1], transition: { duration: 0.6 } }
  if (snap) animate = { opacity: 1, x: [70, 0], scale: [0.85, 1], transition: { type: 'spring', stiffness: 520, damping: 18 } }
  if (pulse) animate = { opacity: 1, scale: [1, 1.12, 1, 1.06, 1], transition: { duration: 0.9 } }
  if (alarm) animate = { opacity: 1, x: [0, -8, 8, -6, 6, 0], scale: [1, 1.05, 1], transition: { duration: 0.7, delay: 0.3 } }

  const review = line.needs_review && !leaving
  const colour = leaving ? NEON.known : review ? NEON.review : NEON.fresh
  const glowing = pop || pulse || snap || alarm

  return (
    <motion.div
      layoutId={`mem-${line.id}`}
      layout
      data-mem-id={line.id}
      initial={false}
      animate={animate}
      transition={SPRING}
      className="relative min-w-[9rem] rounded-2xl border px-4 py-2.5"
      style={{
        borderColor: colour + '88',
        background: `linear-gradient(135deg, ${colour}22, ${colour}08)`,
        boxShadow: glowing ? glow(snap ? NEON.both : colour, 0.8) : glow(colour, 0.18),
      }}
    >
      <div className="flex items-center gap-2 text-lg font-bold" style={{ color: colour }}>
        <span aria-hidden>{review ? '⚠️' : '✅'}</span>
        <span className="relative">
          {line.value}
          {/* The animated strikethrough when this fact is being replaced. */}
          {leaving && (
            <motion.span
              className="absolute left-0 top-1/2 h-[3px] rounded bg-white"
              initial={{ width: 0 }}
              animate={{ width: '100%' }}
              transition={{ duration: 0.5, ease: 'easeOut' }}
            />
          )}
        </span>
      </div>
      {/* Confidence bar: grows when a duplicate confirms this fact. */}
      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-white/10">
        <motion.div
          className="h-full rounded-full"
          style={{ background: colour }}
          initial={false}
          animate={{ width: `${Math.round(certainty * 100)}%` }}
          transition={{ duration: 0.8, ease: 'easeOut' }}
        />
      </div>
      {/* When it became true · who said it (provenance) · how sure we are (confidence). */}
      <div className="mt-1 text-xs text-muted">
        {line.note}
        {line.who && <span> · from {line.who}</span>}
        <span> · {Math.round(certainty * 100)}% sure</span>
        {confirmations > 0 && <span className="ml-1 text-muted">· confirmed {confirmations + 1}×</span>}
      </div>
      {/* Dependencies: what this fact relies on, and a warning if that changed. */}
      {line.depends_on && (
        <div className="mt-1 text-xs text-muted">🔗 relies on {line.depends_on}</div>
      )}
      {review && (
        <div className="mt-1.5 rounded-lg px-2 py-1 text-xs font-semibold"
          style={{ background: NEON.review + '22', color: NEON.review }} role="status">
          Needs review: {line.review?.replace(/^⚠️\s*/, '')}
        </div>
      )}
    </motion.div>
  )
}

// The cyan link between two facts that are both true.
// Vertical when the CARD is narrow (chips stack), horizontal when it's wide enough
// for chips side by side. It follows the card's width (a container query, "@sm:"),
// not the screen's: two cards side by side on a big screen are narrow too.
function Link({ draw }) {
  return (
    <motion.div
      className="ml-10 h-4 w-[3px] self-start rounded-full @sm:ml-0 @sm:h-[3px] @sm:w-10 @sm:self-center"
      style={{ background: NEON.both, boxShadow: `0 0 12px ${NEON.both}`, originX: 0, originY: 0 }}
      initial={draw ? { scale: 0 } : false}
      animate={{ scale: 1 }}
      transition={{ duration: 0.5, delay: draw ? 0.25 : 0 }}
    />
  )
}

// A rejected fact in the spotlight: it shakes and turns red before going to the pile.
function SpotlightChip({ line, event }) {
  const hidden = event.stage === 'arriving'
  return (
    <motion.div
      layoutId={`mem-${line.id}`}
      layout
      data-mem-id={line.id}
      initial={false}
      animate={hidden
        ? { opacity: 0, scale: 0.7 }
        : { opacity: 1, scale: 1, x: [0, -14, 14, -10, 10, -5, 5, 0], transition: { duration: 0.6 } }}
      transition={SPRING}
      className="rounded-2xl border px-4 py-2.5"
      style={{ borderColor: NEON.bad, background: `${NEON.bad}1f`, boxShadow: hidden ? 'none' : glow(NEON.bad, 0.7) }}
    >
      <div className="text-lg font-bold" style={{ color: NEON.bad }}>🚫 {line.value}</div>
      <div className="text-sm font-semibold text-head/90">Ignored: {shortReason(line.note)}</div>
    </motion.div>
  )
}

function HistoryItem({ line }) {
  return (
    <motion.li
      layoutId={`mem-${line.id}`}
      layout
      data-mem-id={line.id}
      transition={SPRING}
      className="relative flex flex-wrap items-baseline gap-x-2 pl-5"
    >
      <span className="absolute left-0 top-[0.55em] h-2 w-2 rounded-full bg-known/70" />
      <span className="font-semibold text-known line-through decoration-2">{line.value}</span>
      <span className="text-xs text-muted/70">{line.note}{line.who && ` · from ${line.who}`}</span>
    </motion.li>
  )
}

function IgnoredItem({ line, index }) {
  return (
    <motion.div
      layoutId={`mem-${line.id}`}
      layout
      data-mem-id={line.id}
      initial={false}
      animate={{ opacity: 0.6, scale: 0.94, rotate: index % 2 ? 1.5 : -1.5 }}
      transition={SPRING}
      className="rounded-xl border px-3 py-1.5 text-sm"
      style={{ borderColor: NEON.bad + '55', background: NEON.bad + '12' }}
      title={line.note}
    >
      <span className="font-semibold" style={{ color: NEON.bad }}>✗ {line.value}</span>
      <span className="ml-2 text-muted">{shortReason(line.note)}</span>
    </motion.div>
  )
}

function SectionLabel({ children }) {
  return <div className="mb-2 mt-4 text-xs font-semibold uppercase tracking-widest text-muted/70">{children}</div>
}

// ---------------------------------------------------------------------------
export default function TopicCard({ topic, event }) {
  const mine = event && event.topicKey === topicKey(topic) ? event : null
  const lines = topic.lines

  const rejecting = mine && mine.action === 'REJECT' && !mine.duplicate
  const spotlightId = rejecting && ['arriving', 'landed'].includes(mine.stage) ? mine.memoryId : null
  const spotlight = lines.find((l) => l.id === spotlightId)
  const current = lines.filter((l) => l.state === 'current')
  const history = lines.filter((l) => l.state === 'old')
  const ignored = lines.filter((l) => l.state === 'rejected' && !l.duplicate && l.id !== spotlightId)

  // A change in ANOTHER topic can affect this one (a dependency). Then this card
  // gets the warning as its caption, in amber, and its chip shakes.
  const warned = !mine && event?.stage === 'landed'
    ? (event.warnings || []).find((w) => lines.some((l) => l.id === w.memory_id))
    : null
  const chipEvent = mine || (warned ? { stage: 'landed', warnings: event.warnings } : null)

  const caption = warned ? warned.message : captionFor(mine, lines)
  const accent = warned ? NEON.review : mine ? neonFor(mine.card.colour) : null

  return (
    <motion.article
      layout
      initial={{ opacity: 0, y: 30, scale: 0.95 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ type: 'spring', stiffness: 220, damping: 24 }}
      className="glass rounded-[1.75rem] p-5"
      style={accent ? { boxShadow: glow(accent, 0.25), borderColor: accent + '55' } : undefined}
    >
      <motion.h3 layout="position" className="text-xl font-bold text-head">{topic.title}</motion.h3>

      {/* Plain-English caption of what just happened here. */}
      <AnimatePresence mode="wait">
        {caption && (
          <motion.p
            key={caption}
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 6 }}
            className="mt-1 text-sm font-medium"
            style={{ color: accent }}
          >
            {caption}
          </motion.p>
        )}
      </AnimatePresence>

      {spotlight && (
        <div className="mt-3">
          <SpotlightChip line={spotlight} event={mine} />
        </div>
      )}

      <SectionLabel>Now</SectionLabel>
      <div className="@container">
      <div className="flex flex-col @sm:flex-row @sm:flex-wrap @sm:items-stretch @sm:gap-y-2">
        {current.length === 0 && <span className="text-muted/70">Nothing believed right now.</span>}
        {current.map((line, i) => {
          const next = current[i + 1]
          const nextHidden = next && mine?.memoryId === next.id && mine.stage === 'arriving'
          return (
            <div key={line.id} className="flex flex-col @sm:flex-row">
              <NowChip line={line} event={chipEvent} />
              {next && !nextHidden && (
                <Link key={`${line.id}-${next.id}`} draw={mine?.action === 'COEXIST' && mine.memoryId === next.id} />
              )}
            </div>
          )
        })}
      </div>
      </div>

      {history.length > 0 && (
        <>
          <SectionLabel>History</SectionLabel>
          <ul className="space-y-1.5 border-l border-white/10 pl-0">
            {history.map((line) => <HistoryItem key={line.id} line={line} />)}
          </ul>
        </>
      )}

      {ignored.length > 0 && (
        <>
          <SectionLabel>Ignored</SectionLabel>
          <div className="flex flex-wrap gap-2">
            {ignored.map((line, i) => <IgnoredItem key={line.id} line={line} index={i} />)}
          </div>
        </>
      )}
    </motion.article>
  )
}
