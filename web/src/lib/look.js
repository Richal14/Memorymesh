// Colours and plain-English words shared by the components.

// The palette: black + sea blue. Each decision has ONE colour that means the
// same thing everywhere (cards, chips, numbers, the graph):
//   fresh = new or updated (sea blue)   both = kept both (light cyan)
//   bad   = ignored (soft red)          known = already known (grey)
//   review = needs review: something it relies on changed (amber)
// (Called NEON for history; the glows are deliberately soft now.)
export const NEON = {
  fresh: '#1EC8E0',
  both: '#AAF5FF',
  bad: '#FF5C7A',
  known: '#9AA8B0',
  review: '#FBBF24',
  sea: '#1EC8E0', // the brand colour
  glow: '#AAF5FF', // highlights and glows
  teal: '#0E7C8C', // secondary elements
}

// The backend's card colours -> our neon colours ("blue" means "kept both").
export function neonFor(cardColour) {
  return { green: NEON.fresh, blue: NEON.both, red: NEON.bad, grey: NEON.known }[cardColour] || NEON.sea
}

// A soft glow in a colour, for box-shadow.
// Kept soft on purpose: at most ~60% of the old strength, no harsh neon.
export const glow = (hex, strength = 0.45) =>
  `0 0 0 1px ${hex}40, 0 0 24px ${hex}${Math.round(strength * 0.6 * 255).toString(16).padStart(2, '0')}`

// A stable key for a topic, matching how the backend groups them.
export const topicKey = (topic) => `${topic.subject.toLowerCase()}|${topic.attribute}`

// Turn a long reason into a short tag: "Ignored: untrusted source".
export function shortReason(note = '') {
  const reason = note.replace(/^ignored:\s*/i, '')
  if (/less reliable/i.test(reason)) return 'untrusted source'
  if (/older than/i.test(reason)) return 'outdated information'
  if (/more detail/i.test(reason)) return 'less detailed than what I know'
  if (/less certain/i.test(reason)) return 'not sure enough'
  if (/already known/i.test(reason)) return 'already known'
  return reason || 'conflicts with what I know'
}

// What just happened, in one plain sentence, for the caption inside a topic card.
export function captionFor(event, lines) {
  if (!event) return null
  const find = (id) => lines.find((line) => line.id === id)
  const mine = find(event.memoryId)
  const other = find(event.relatedId)
  const newValue = mine?.value ?? event.value
  const oldValue = other?.value

  if (event.stage === 'leaving') return `🔄 “${oldValue}” is being replaced…`
  if (event.stage === 'arriving') return '✈️ New fact incoming…'
  if (event.duplicate) return `💤 Already known: “${oldValue}”. Confirmed again, so I'm more sure.`
  switch (event.action) {
    case 'ADD':
      return `✨ New: “${newValue}”. The first thing I know about this.`
    case 'REPLACE':
      return `🔄 “${oldValue}” moved to history. “${newValue}” is true now.`
    case 'MODIFY':
      return `✏️ “${newValue}” adds detail, so “${oldValue}” moved to history.`
    case 'COEXIST':
      return `🤝 Both are true: “${oldValue}” and “${newValue}” are kept side by side.`
    case 'REJECT':
      return `🚫 Ignored “${newValue}”: ${shortReason(mine?.note)}.`
    default:
      return null
  }
}
