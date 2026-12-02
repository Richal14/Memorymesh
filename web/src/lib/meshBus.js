// A tiny "message bus" between the app and the background network.
//
// The app doesn't need to know how the network is drawn; it only announces
// what happened, and NeuralMesh.jsx (which listens) shows it:
//
//   meshAdd(point)       a fact was remembered  → a new particle flies in and joins
//   meshReject(point)    a fact was ignored     → a red spark fades out
//   meshRetrieve(point)  a question was answered → light pulses travel toward it
//
// `point` is where on the screen it happened ({ x, y }), e.g. the message box.
const listeners = new Set()

// The intro's clock, in seconds. NeuralMesh moves it forward (it stops while
// the tab is hidden); Intro.jsx reads it, so the title appears exactly in time
// with the drawing.
export const introClock = { t: 0, timeline: null } // timeline: which intro plays (full or gentle)

export function onMeshEvent(listener) {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

function emit(event) {
  listeners.forEach((listener) => listener(event))
}

export const meshAdd = (point) => emit({ type: 'add', point })
export const meshReject = (point) => emit({ type: 'reject', point })
export const meshRetrieve = (point) => emit({ type: 'retrieve', point })

// While developing only: lets you try the effects from the browser console,
// e.g. mmMesh.meshReject({ x: 300, y: 300 }). Not included in the online version.
if (import.meta.env.DEV) window.mmMesh = { meshAdd, meshReject, meshRetrieve }

// The middle of an element on screen, or null if it isn't shown.
export function centreOf(element) {
  if (!element || !element.offsetParent) return null
  const box = element.getBoundingClientRect()
  return { x: box.left + box.width / 2, y: box.top + box.height / 2 }
}
