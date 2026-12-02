// Colours and plain-English words shared by the components.

// One neon colour per kind of decision.
export const NEON = {
  green: '#3dffa2', // new or updated
  cyan: '#22d3ee', // kept both
  red: '#ff4d6d', // ignored
  grey: '#a1a1b5', // already known
  sea: '#19a7e0', // the brand colour (sea blue)
  seaLight: '#7fdcff',
  seaDeep: '#0b5f8f',
  amber: '#fbbf24', // needs review (something it relies on changed)
}

// The backend's card colours -> our neon colours ("blue" means "kept both").
export function neonFor(cardColour) {
  return { green: NEON.green, blue: NEON.cyan, red: NEON.red, grey: NEON.grey }[cardColour] || NEON.sea
}

// A soft glow in a colour, for box-shadow.
export const glow = (hex, strength = 0.45) =>
  `0 0 0 1px ${hex}55, 0 0 28px ${hex}${Math.round(strength * 255).toString(16).padStart(2, '0')}`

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
