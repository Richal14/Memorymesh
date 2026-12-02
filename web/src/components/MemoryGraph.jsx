// The animated memory graph.
// Each topic is a horizontal "lane", facts sit on it oldest → newest, and a
// curved, glowing arrow links each new fact to the one it was compared with.
// New dots spring into place; links draw themselves, then keep "flowing".
import { motion } from 'framer-motion'
import { NEON } from '../lib/look'

const WIDTH = 820
const LANE_HEIGHT = 120
const TOP = 30
const STATUS_COLOUR = { active: NEON.fresh, superseded: NEON.known, rejected: NEON.bad }
const RELIES_ON = '#94a3b8' // dashed link: a fact that relies on another (fine)
const SIMPLE = (text) => text.toLowerCase().replace(/[^\w\s]/g, '').trim()

// A rejected fact that just repeats what's known is "already known" (grey), not "ignored" (red).
function isRepeat(link, nodesById) {
  const a = nodesById[link.source], b = nodesById[link.target]
  return link.action === 'REJECT' && a && b && SIMPLE(a.label) === SIMPLE(b.label)
}

// Short, plain words and a colour for each arrow.
function linkStyle(link, nodesById) {
  if (link.action === 'COEXIST') return { colour: NEON.both, words: 'both true' }
  if (link.action === 'MODIFY') return { colour: NEON.fresh, words: 'more detail' }
  if (link.action === 'REPLACE') return { colour: NEON.fresh, words: 'replaced' }
  return isRepeat(link, nodesById)
    ? { colour: NEON.known, words: 'already known' }
    : { colour: NEON.bad, words: 'ignored' }
}

// Work out where every node goes.
function layout(nodes) {
  const lanes = []
  const laneOf = {}
  for (const node of nodes) {
    if (!(node.topic in laneOf)) { laneOf[node.topic] = lanes.length; lanes.push({ topic: node.topic, nodes: [] }) }
    lanes[laneOf[node.topic]].nodes.push(node)
  }
  const positions = {}
  lanes.forEach((lane, i) => {
    const n = lane.nodes.length
    const step = n > 1 ? Math.min(200, (WIDTH - 200) / (n - 1)) : 0
    const start = (WIDTH - step * (n - 1)) / 2
    lane.nodes.forEach((node, j) => {
      positions[node.id] = { x: start + j * step, y: TOP + i * LANE_HEIGHT + 76 }
    })
    lane.y = TOP + i * LANE_HEIGHT + 18
  })
  return { lanes, positions, height: TOP + lanes.length * LANE_HEIGHT + 10 }
}

const pillWidth = (label) => Math.max(60, label.length * 7.6 + 30)

export default function MemoryGraph({ graph }) {
  const { nodes, links } = graph
  if (!nodes.length) {
    return <div className="glass rounded-[1.75rem] p-8 text-center text-muted/70">The graph appears once you tell me something.</div>
  }
  const { lanes, positions, height } = layout(nodes)
  const nodesById = Object.fromEntries(nodes.map((n) => [n.id, n]))
  const repeats = new Set(links.filter((l) => isRepeat(l, nodesById)).map((l) => l.source))
  // Facts whose dependency changed are amber ("needs review"), not green.
  const needsReview = new Set(links.filter((l) => l.kind === 'dependency' && l.broken).map((l) => l.source))
  const colours = [NEON.fresh, NEON.both, NEON.bad, NEON.known, NEON.review, RELIES_ON]

  return (
    <section className="glass rounded-[1.75rem] p-3 sm:p-5">
      <div className="overflow-x-auto">
        <svg viewBox={`0 0 ${WIDTH} ${height}`} className="w-full min-w-[640px]" role="img"
          aria-label="Graph of memories and the decisions linking them">
          <defs>
            {colours.map((c) => (
              <marker key={c} id={`arrow-${c.slice(1)}`} viewBox="0 0 10 10" refX="8" refY="5"
                markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M0,0 L10,5 L0,10 z" fill={c} />
              </marker>
            ))}
            <filter id="soft-glow" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="4" result="blur" />
              <feMerge><feMergeNode in="blur" /><feMergeNode in="SourceGraphic" /></feMerge>
            </filter>
          </defs>

          {/* Topic lanes */}
          {lanes.map((lane) => (
            <g key={lane.topic}>
              <text x="16" y={lane.y} fill="rgba(255,255,255,0.45)" fontSize="13" fontWeight="600"
                letterSpacing="0.08em">{lane.topic.toUpperCase()}</text>
              <line x1="16" x2={WIDTH - 16} y1={lane.y + 58} y2={lane.y + 58}
                stroke="rgba(255,255,255,0.06)" strokeDasharray="2 6" />
            </g>
          ))}

          {/* Links: new fact -> the memory it was compared with */}
          {links.map((link) => {
            const a = positions[link.source], b = positions[link.target]
            if (!a || !b) return null
            if (link.kind === 'dependency') {
              // Dashed, curving out to the side: "this fact relies on that one".
              const colour = link.broken ? NEON.review : RELIES_ON
              const up = b.y < a.y
              const startY = a.y + (up ? -16 : 16)
              const endY = b.y + (up ? 16 : -16)
              const cx = Math.max(a.x, b.x) + 110
              const cy = (startY + endY) / 2
              const d = `M ${a.x} ${startY} Q ${cx} ${cy} ${b.x} ${endY}`
              return (
                <g key={`dep-${link.source}-${link.target}`}>
                  <motion.path d={d} fill="none" stroke={colour} strokeWidth="2.5" className="flow-dash"
                    markerEnd={`url(#arrow-${colour.slice(1)})`}
                    initial={{ opacity: 0 }} animate={{ opacity: 0.95 }} transition={{ duration: 0.6, delay: 0.4 }} />
                  <motion.text x={(a.x + 2 * cx + b.x) / 4 + 8} y={(startY + 2 * cy + endY) / 4}
                    fill={colour} fontSize="12" fontWeight="700"
                    initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.8 }}>
                    {link.broken ? '⚠️ needs review' : 'relies on'}
                  </motion.text>
                </g>
              )
            }
            const { colour, words } = linkStyle(link, nodesById)
            const half = (pillWidth(nodesById[link.target].label) / 2) * Math.sign(a.x - b.x)
            // Longer arrows arc higher, so arrows into the same fact don't overlap.
            const lift = Math.min(72, 36 + Math.abs(a.x - b.x) * 0.12)
            const controlY = Math.min(a.y, b.y) - lift
            const labelY = ((a.y - 15) + 2 * controlY + (b.y - 16)) / 4 - 6 // just above the arc's top
            const d = `M ${a.x} ${a.y - 15} Q ${(a.x + b.x) / 2} ${controlY} ${b.x + half * 0.6} ${b.y - 16}`
            return (
              <g key={`${link.source}-${link.target}`}>
                <motion.path d={d} fill="none" stroke={colour} strokeWidth="2.5" strokeOpacity="0.55"
                  markerEnd={`url(#arrow-${colour.slice(1)})`} filter="url(#soft-glow)"
                  initial={{ pathLength: 0 }} animate={{ pathLength: 1 }}
                  transition={{ duration: 0.9, ease: 'easeInOut', delay: 0.3 }} />
                <motion.path d={d} fill="none" stroke={colour} strokeWidth="2.5" className="flow"
                  initial={{ opacity: 0 }} animate={{ opacity: 0.9 }} transition={{ delay: 1.1 }} />
                <motion.text x={(a.x + b.x) / 2} y={labelY} textAnchor="middle"
                  fill={colour} fontSize="11.5" fontWeight="600"
                  initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.9 }}>
                  {words}
                </motion.text>
              </g>
            )
          })}

          {/* Nodes */}
          {nodes.map((node) => {
            const p = positions[node.id]
            const colour = needsReview.has(node.id) ? NEON.review
              : repeats.has(node.id) ? NEON.known : STATUS_COLOUR[node.status]
            const w = pillWidth(node.label)
            return (
              <motion.g key={node.id} initial={false} animate={{ x: p.x, y: p.y }}
                transition={{ type: 'spring', stiffness: 160, damping: 20 }}>
                <motion.g initial={{ scale: 0, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}
                  transition={{ type: 'spring', stiffness: 300, damping: 14 }}>
                  <rect x={-w / 2} y={-16} width={w} height={32} rx={16} fill={colour} fillOpacity="0.16"
                    stroke={colour} strokeWidth="1.5" filter={node.status === 'active' ? 'url(#soft-glow)' : undefined} />
                  <text textAnchor="middle" dy="5" fill={node.status === 'active' ? '#fff' : colour} fontSize="13.5"
                    fontWeight="600" textDecoration={node.status === 'superseded' ? 'line-through' : undefined}>
                    {node.label}
                  </text>
                </motion.g>
              </motion.g>
            )
          })}
        </svg>
      </div>

      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 px-2 text-sm text-muted">
        <span><b style={{ color: NEON.fresh }}>●</b> believed now</span>
        <span><b style={{ color: NEON.known }}>●</b> history or already known</span>
        <span><b style={{ color: NEON.bad }}>●</b> ignored</span>
        <span>Arrows go from a new fact to the one it was compared with.</span>
        <span><b style={{ color: RELIES_ON }}>- - -</b> relies on <b style={{ color: NEON.review }}>(amber = needs review)</b></span>
      </div>
    </section>
  )
}
