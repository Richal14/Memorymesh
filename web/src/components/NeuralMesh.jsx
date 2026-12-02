// The sea-blue neural network: the 8-second intro AND the background behind the app.
//
// It is ONE drawing on a <canvas> (one picture redrawn ~60 times a second),
// so the intro's sphere can really shrink into the background instead of
// being swapped for a copy. About 100 dots are few enough to draw by hand,
// so no 3D library is needed and the page stays light.
//
// Intro timeline (seconds, see INTRO below):
//   0–0.5   black
//   0.5–2   dots fade in one by one and drift slowly
//   1.5–3.5 dots that are close get linked by thin lines (closer = brighter)
//   3–6     the dots glide onto a slowly turning ball ("Fibonacci sphere");
//           dots at the back are smaller and dimmer, which gives depth
//   6.5+    light pulses run along the lines; each dot they reach flashes
//   8       the ball shrinks into the background (the title is HTML: Intro.jsx)
//
// With "reduce motion" on (a device setting), the GENTLE timeline plays instead:
// about 5 s, the dots fade in straight on the ball (no flying around), a very
// slow turn and a few soft pulses. Afterwards the background stands still.
//
// Afterwards it reacts to the app (see lib/meshBus.js): a new fact flies in
// as a new dot, an ignored fact makes a red spark, and an answer pulls light
// pulses towards itself.
//
// Works on every device: fewer dots on phones and slow devices, pixel ratio
// capped at 2, redrawn on resize and rotation. If the browser can't draw (or
// drawing fails), `onCannotDraw` ends the intro at once: never a blank screen.
import { useEffect, useRef } from 'react'
import { introClock, onMeshEvent } from '../lib/meshBus'

// Seconds. titleAt / taglineAt are used by Intro.jsx (the words).
export const INTRO = {
  appearFrom: 0.5, appearTo: 2.0,
  linksFrom: 1.5, linksTo: 3.5,
  morphFrom: 3.0, morphTo: 6.0,
  pulsesFrom: 6.5,
  titleAt: 5.5, taglineAt: 6.3,
  end: 8.0,
}
export const GENTLE = {
  appearFrom: 0.3, appearTo: 1.8,
  linksFrom: 1.0, linksTo: 2.6,
  morphFrom: 0, morphTo: 0, // no gliding: the dots appear right on the ball
  pulsesFrom: 3.2,
  titleAt: 2.4, taglineAt: 3.0,
  end: 5.0,
}
const OUTRO = 1.2 // seconds for the ball to shrink into the background

const COUNT = 100 // dots in the ball on laptops and tablets
const PHONE_COUNT = 60 // small screens: fewer dots, smoother on cheap phones
const LOW_COUNT = 50 // a device that turns out slow during the first half-second
const dotCount = (width) => (width < 640 ? PHONE_COUNT : COUNT)
const MAX_DOTS = 170 // facts add dots; beyond this, a dot just flashes instead
const LINK = 0.48 // dots closer than this (ball radius = 1) are linked
const BG_ALPHA = 0.5 // the background is faint, so it never distracts
const PUSH_RADIUS = 140 // pixels around the cursor that dots move away from
const PUSH_DISTANCE = 26 // how far (pixels) a dot right under the cursor moves
const RIPPLE_RINGS = 4 // how many link-steps a click ripple spreads
const SEA = '30, 200, 224' // #1EC8E0 as "r, g, b" for rgba()
const GLOW = '170, 245, 255' // #AAF5FF
const BAD = '255, 92, 122' // #FF5C7A

const clamp = (v, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v))
const lerp = (a, b, k) => a + (b - a) * k
const ease = (k) => (k < 0.5 ? 4 * k * k * k : 1 - (-2 * k + 2) ** 3 / 2) // smooth start and stop
const rand = (lo, hi) => lo + Math.random() * (hi - lo)

// Points spread evenly over a ball (the "Fibonacci sphere" trick).
function fibonacci(n) {
  const golden = Math.PI * (3 - Math.sqrt(5))
  return Array.from({ length: n }, (_, i) => {
    const y = 1 - (i / (n - 1)) * 2
    const r = Math.sqrt(1 - y * y)
    return [Math.cos(golden * i) * r, y, Math.sin(golden * i) * r]
  })
}

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2])

// A soft round light, drawn once and then stamped (much faster than a gradient per frame).
function makeSprite(rgb) {
  const sprite = document.createElement('canvas')
  sprite.width = sprite.height = 64
  const g = sprite.getContext('2d')
  const gradient = g.createRadialGradient(32, 32, 0, 32, 32, 32)
  gradient.addColorStop(0, `rgba(${rgb}, 1)`)
  gradient.addColorStop(0.35, `rgba(${rgb}, 0.45)`)
  gradient.addColorStop(1, `rgba(${rgb}, 0)`)
  g.fillStyle = gradient
  g.fillRect(0, 0, 64, 64)
  return sprite
}

// A new dot: where it sits on the ball, and where it drifts during the intro.
function makeDot(spherePoint, aspect, tl = INTRO) {
  return {
    sp: spherePoint,
    f: [rand(-1.7, 1.7) * Math.max(1, aspect), rand(-1.15, 1.15), rand(-1, 1)],
    v: [rand(-0.04, 0.04), rand(-0.04, 0.04), rand(-0.03, 0.03)],
    appear: tl.appearFrom + (tl.appearTo - tl.appearFrom - 0.3) * Math.random(),
    morphDelay: rand(0, 0.8),
    flash: 0,
    joinFrom: null, // a new fact: the screen point it flies in from
    born: 0,
    ox: 0, // how far the cursor pushes it right now (screen pixels)
    oy: 0,
  }
}

// Link a dot to every dot near it on the ball.
function linkDot(dots, links, index) {
  dots.forEach((other, j) => {
    if (j === index) return
    const d = dist(dots[index].sp, other.sp)
    if (d < LINK) links.push({ a: index, b: j, d })
  })
}

// Shortest route along the lines from `from` to `to` (breadth-first search).
function route(neighbours, from, to) {
  const previous = new Map([[from, -1]])
  const queue = [from]
  while (queue.length) {
    const here = queue.shift()
    if (here === to) break
    for (const next of neighbours[here] || []) {
      if (!previous.has(next)) { previous.set(next, here); queue.push(next) }
    }
  }
  if (!previous.has(to)) return null
  const path = []
  for (let at = to; at !== -1; at = previous.get(at)) path.unshift(at)
  return path
}

export default function NeuralMesh({
  intro = false, introKey = 0, reduced = false, gentle = false, thinking = false, freezeAt = null,
  interactive = false, onCannotDraw = () => {},
}) {
  // reduced: the background stands still. gentle: the intro uses the GENTLE timeline.
  const onCannotDrawRef = useRef(onCannotDraw)
  onCannotDrawRef.current = onCannotDraw
  // interactive: the home page, where dots move away from the cursor and a click ripples.
  const interactiveRef = useRef(interactive)
  interactiveRef.current = interactive
  const canvasRef = useRef(null)
  const introRef = useRef(intro)
  introRef.current = intro
  const thinkingRef = useRef(thinking)
  thinkingRef.current = thinking
  const redrawRef = useRef(() => {})
  const lightRef = useRef(null) // the soft light behind the ball

  useEffect(() => {
    const canvas = canvasRef.current
    const tl = gentle ? GENTLE : INTRO // which intro timeline plays
    introClock.timeline = tl
    // A browser that can't draw on a canvas (very old devices): skip the intro.
    let ctx = null
    try { ctx = canvas.getContext && canvas.getContext('2d') } catch { ctx = null }
    if (!ctx) {
      introClock.t = Number.MAX_SAFE_INTEGER
      onCannotDrawRef.current()
      return undefined
    }
    const sprites = { glow: makeSprite(GLOW), sea: makeSprite(SEA), bad: makeSprite(BAD) }
    let width = 0
    let height = 0

    // Everything that changes over time lives in this one object.
    const S = {
      mode: introRef.current ? 'intro' : 'background', // → 'outro' → 'background'
      t: introRef.current ? (freezeAt ?? 0) : tl.end, // intro time
      gentle,
      sleeping: false, // reduce motion: the loop stops once nothing moves
      perf: { n: 0, sum: 0, checked: false }, // frame times during the black start
      clock: 0, // real seconds since start (pauses with the tab)
      outroAt: 0,
      angle: 0.4,
      dots: [],
      links: [], // { a, b, d } between dots that are close on the ball
      neighbours: [],
      screen: [], // each dot's last position on screen
      pulses: [], // { path, hop, k, target }
      beams: [], // { dot, x, y, life }: the last stretch of a pulse to the answer
      sparks: [], // red sparks of an ignored fact
      rings: [], // the expanding circle where you clicked
      pointer: { x: 0, y: 0, on: false }, // the mouse (or finger), for the push
      nextAmbient: 0,
    }

    function rebuildNeighbours() {
      S.neighbours = S.dots.map(() => [])
      S.links.forEach(({ a, b }) => { S.neighbours[a].push(b); S.neighbours[b].push(a) })
    }

    function setUp(count = dotCount(window.innerWidth)) {
      const aspect = window.innerWidth / Math.max(1, window.innerHeight)
      S.dots = fibonacci(count).map((p) => makeDot(p, aspect, tl))
      S.links = []
      S.dots.forEach((_, i) => S.dots.forEach((__, j) => {
        if (j > i) {
          const d = dist(S.dots[i].sp, S.dots[j].sp)
          if (d < LINK) S.links.push({ a: i, b: j, d })
        }
      }))
      rebuildNeighbours()
    }

    function resize() {
      const ratio = Math.min(window.devicePixelRatio || 1, 2)
      width = window.innerWidth
      height = window.innerHeight
      canvas.width = Math.round(width * ratio)
      canvas.height = Math.round(height * ratio)
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0)
    }

    // 1 while the intro plays, 0 in the background, in between while shrinking.
    function introLevel() {
      if (S.mode === 'intro') return 1
      if (S.mode === 'outro') return 1 - ease(clamp((S.clock - S.outroAt) / OUTRO))
      return 0
    }

    // ---- Drawing one frame ---------------------------------------------------
    function draw() {
      const level = introLevel()
      const small = width < 640
      const radius = lerp(Math.min(width, height) * (small ? 0.46 : 0.4), Math.min(width, height) * (small ? 0.4 : 0.34), level)
      const cx = width / 2
      const cy = lerp(height * 0.46, height * 0.5, level)
      const fade = lerp(BG_ALPHA, 1, level) * (thinkingRef.current ? 1.35 : 1)
      const t = S.t
      const cos = Math.cos(S.angle)
      const sin = Math.sin(S.angle)
      const outroMorph = S.mode === 'outro' ? ease(clamp((S.clock - S.outroAt) / 0.8)) : 0
      const px = clamp(radius / 320, 0.75, 1.4) // dot size follows the ball's size

      // Where each dot is: drifting (intro) → on the turning ball.
      const world = []
      const alpha = []
      S.screen = S.dots.map((dot) => {
        const [sx, sy, sz] = dot.sp
        const x0 = sx * cos - sz * sin
        const z0 = sx * sin + sz * cos
        const tilt = 0.35 // seen slightly from above
        let p = [x0, sy * Math.cos(tilt) - z0 * Math.sin(tilt), sy * Math.sin(tilt) + z0 * Math.cos(tilt)]
        let a = 1
        if (S.mode !== 'background') {
          // Gentle: the dots simply fade in where they belong (no gliding).
          const morph = S.gentle ? 1
            : Math.max(ease(clamp((t - tl.morphFrom - dot.morphDelay) / (tl.morphTo - tl.morphFrom - 0.8))), outroMorph)
          if (morph < 1) {
            const drift = dot.f.map((v, i) => v + dot.v[i] * t)
            p = p.map((v, i) => lerp(drift[i], v, morph))
          }
          a = Math.max(clamp((t - dot.appear) / (S.gentle ? 0.7 : 0.35)), outroMorph)
        }
        world.push(p)
        const z = clamp(p[2], -1.4, 1.4)
        const scale = 2.8 / (2.8 - z)
        let x = cx + p[0] * radius * scale
        let y = cy + p[1] * radius * scale
        // Home page: dots near the cursor lean away from it, then drift back
        // (each dot eases towards its push, so it moves smoothly both ways).
        let pushX = 0
        let pushY = 0
        if (interactiveRef.current && S.pointer.on) {
          const dx = x - S.pointer.x
          const dy = y - S.pointer.y
          const d = Math.hypot(dx, dy)
          if (d < PUSH_RADIUS && d > 0.001) {
            const strength = (1 - d / PUSH_RADIUS) ** 2 * PUSH_DISTANCE
            pushX = (dx / d) * strength
            pushY = (dy / d) * strength
          }
        }
        dot.ox += (pushX - dot.ox) * 0.12
        dot.oy += (pushY - dot.oy) * 0.12
        x += dot.ox
        y += dot.oy
        // A new fact's dot flies in from where it was told.
        if (dot.joinFrom) {
          const k = ease(clamp((S.clock - dot.born) / 0.9))
          x = lerp(dot.joinFrom.x, x, k)
          y = lerp(dot.joinFrom.y, y, k)
          a *= 0.3 + 0.7 * k
          if (k >= 1) dot.joinFrom = null
        }
        alpha.push(a)
        return { x, y, depth: clamp((z + 1) / 2), joining: !!dot.joinFrom }
      })

      ctx.clearRect(0, 0, width, height)
      ctx.lineWidth = 1
      // The intro starts completely black: the soft light rises with the ball.
      if (lightRef.current) {
        const light = S.mode !== 'intro' ? 1
          : S.gentle ? clamp((t - tl.appearFrom) / 2) : clamp((t - tl.morphFrom) / (tl.morphTo - tl.morphFrom))
        lightRef.current.style.opacity = light
      }

      // Lines. During the intro: any two dots that are close RIGHT NOW (closer =
      // brighter). Once on the ball, the fixed list (same pairs, cheaper).
      const linkFade = S.mode === 'background' ? 1 : Math.max(clamp((t - tl.linksFrom) / (tl.linksTo - tl.linksFrom)), outroMorph)
      const drawLine = (i, j, d) => {
        const a = S.screen[i]
        const b = S.screen[j]
        const depth = (a.depth + b.depth) / 2
        const strength = (1 - d / LINK) * (0.25 + 0.75 * depth) * Math.min(alpha[i], alpha[j]) * linkFade * fade
        if (strength < 0.01) return
        ctx.strokeStyle = `rgba(${SEA}, ${0.55 * strength})`
        ctx.beginPath()
        ctx.moveTo(a.x, a.y)
        ctx.lineTo(b.x, b.y)
        ctx.stroke()
      }
      if (linkFade > 0) {
        // (Gentle: the dots are on the ball from the start, so the fixed list too.)
        if (S.mode === 'background' || S.gentle || t >= tl.morphTo + 0.3) {
          S.links.forEach(({ a, b, d }) => drawLine(a, b, d))
        } else {
          for (let i = 0; i < world.length; i++) {
            for (let j = i + 1; j < world.length; j++) {
              const d = dist(world[i], world[j])
              if (d < LINK) drawLine(i, j, d)
            }
          }
        }
      }

      // Dots: back ones smaller and dimmer.
      S.screen.forEach((p, i) => {
        const a = alpha[i]
        if (a <= 0) return
        const dot = S.dots[i]
        ctx.fillStyle = `rgba(${SEA}, ${(0.25 + 0.65 * p.depth) * a * fade})`
        ctx.beginPath()
        ctx.arc(p.x, p.y, (0.7 + 1.5 * p.depth) * px, 0, Math.PI * 2)
        ctx.fill()
        const shine = Math.max(dot.flash, p.joining ? 1 : 0)
        if (shine > 0.02) {
          const size = (8 + 14 * shine) * px
          ctx.globalAlpha = shine * (p.joining || dot.flash > 0.9 ? 0.9 : fade)
          ctx.drawImage(sprites.glow, p.x - size, p.y - size, size * 2, size * 2)
          ctx.globalAlpha = 1
        }
      })

      // Pulses travelling along the lines.
      S.pulses.forEach((pulse) => {
        if (pulse.k < 0 || pulse.hop >= pulse.path.length - 1) return
        const a = S.screen[pulse.path[pulse.hop]]
        const b = S.screen[pulse.path[pulse.hop + 1]]
        const x = lerp(a.x, b.x, pulse.k)
        const y = lerp(a.y, b.y, pulse.k)
        // Pulses to an answer (or from your click) are bright; the background's own stay faint.
        const bright = pulse.target || pulse.bright
        const size = (bright ? 10 : 7) * px
        ctx.globalAlpha = bright ? 0.95 : Math.min(1, fade * (S.gentle ? 0.55 : 0.9)) // gentle: softer
        ctx.drawImage(sprites.glow, x - size, y - size, size * 2, size * 2)
        ctx.globalAlpha = 1
      })

      // The last stretch: from the network to the answer on screen.
      S.beams.forEach((beam) => {
        const from = S.screen[beam.dot]
        const line = ctx.createLinearGradient(from.x, from.y, beam.x, beam.y)
        line.addColorStop(0, `rgba(${GLOW}, ${0.5 * beam.life})`)
        line.addColorStop(1, `rgba(${GLOW}, 0)`)
        ctx.strokeStyle = line
        ctx.lineWidth = 1.5
        ctx.beginPath()
        ctx.moveTo(from.x, from.y)
        ctx.lineTo(beam.x, beam.y)
        ctx.stroke()
        ctx.lineWidth = 1
      })

      // The ring where you clicked: grows and fades.
      S.rings.forEach((ring) => {
        ctx.strokeStyle = `rgba(${GLOW}, ${0.5 * ring.life})`
        ctx.lineWidth = 1.5
        ctx.beginPath()
        ctx.arc(ring.x, ring.y, 8 + (1 - ring.life) * 70, 0, Math.PI * 2)
        ctx.stroke()
        ctx.lineWidth = 1
      })

      // Red sparks of an ignored fact.
      S.sparks.forEach((s) => {
        const size = 10 * s.life
        ctx.globalAlpha = s.life
        ctx.drawImage(sprites.bad, s.x - size, s.y - size, size * 2, size * 2)
        ctx.globalAlpha = 1
      })
    }

    // ---- Moving things along ---------------------------------------------------
    function randomWalk() {
      let here = Math.floor(Math.random() * S.dots.length)
      const path = [here]
      const hops = 3 + Math.floor(Math.random() * 4)
      for (let i = 0; i < hops; i++) {
        const options = (S.neighbours[here] || []).filter((n) => n !== path[path.length - 2])
        if (!options.length) break
        here = options[Math.floor(Math.random() * options.length)]
        path.push(here)
      }
      return path
    }

    function step(dt) {
      S.clock += dt
      const level = introLevel()
      // Turning speed: lively in the full intro, barely moving in the gentle one.
      S.angle += dt * lerp(0.05, S.gentle ? 0.03 : 0.16, level)
      if (S.mode === 'intro' && freezeAt === null) S.t += dt
      if (S.mode === 'outro') {
        S.t += dt
        if (S.clock - S.outroAt >= OUTRO) S.mode = 'background'
      }
      introClock.t = S.mode === 'background' ? tl.end + OUTRO : S.t

      // Pulses on their own: lively during the intro (a few soft ones in the
      // gentle intro), many while thinking, and only now and then in the
      // background (so it never distracts). None in a still (reduced) background.
      const busy = thinkingRef.current
      const showtime = S.mode !== 'background' && S.t >= tl.pulsesFrom
      const every = showtime ? (S.gentle ? 0.9 : 0.28) : busy ? 0.09 : 4
      const cap = showtime ? (S.gentle ? 3 : S.lowPower ? 6 : 12) : busy ? 16 : 1
      const stillBackground = reduced && S.mode === 'background'
      if (!stillBackground && S.clock >= S.nextAmbient && S.pulses.length < cap
          && (showtime || S.mode === 'background')) {
        const path = randomWalk()
        if (path.length > 1) S.pulses.push({ path, hop: 0, k: 0, speed: rand(2.2, 3.4), target: null })
        S.nextAmbient = S.clock + every
      }

      S.pulses.forEach((pulse) => {
        pulse.k += dt * pulse.speed
        while (pulse.k >= 1 && pulse.hop < pulse.path.length - 1) {
          pulse.k -= 1
          pulse.hop += 1
          S.dots[pulse.path[pulse.hop]].flash = 1 // the dot it reaches flashes
          if (pulse.hop === pulse.path.length - 1 && pulse.target) {
            S.beams.push({ dot: pulse.path[pulse.hop], x: pulse.target.x, y: pulse.target.y, life: 1 })
          }
        }
      })
      S.pulses = S.pulses.filter((p) => p.hop < p.path.length - 1)
      S.dots.forEach((dot) => { dot.flash = Math.max(0, dot.flash - dt * 2.2) })
      S.beams.forEach((b) => { b.life -= dt * 1.4 })
      S.beams = S.beams.filter((b) => b.life > 0)
      S.sparks.forEach((s) => {
        s.x += s.vx * dt
        s.y += s.vy * dt
        s.vy += 60 * dt // they sink a little as they fade
        s.life -= dt * 1.1
      })
      S.sparks = S.sparks.filter((s) => s.life > 0)
      S.rings.forEach((r) => { r.life -= dt * 1.5 })
      S.rings = S.rings.filter((r) => r.life > 0)
    }

    // A click on empty background: light spreads out through the network from
    // the dot nearest the click, one ring of neighbours after another.
    function ripple(at) {
      if (!S.screen.length) return
      S.rings.push({ x: at.x, y: at.y, life: 1 })
      let start = 0
      let best = Infinity
      S.screen.forEach((p, i) => {
        const d = Math.hypot(p.x - at.x, p.y - at.y) * (p.depth > 0.4 ? 1 : 2.5)
        if (d < best) { best = d; start = i }
      })
      S.dots[start].flash = 1
      // Breadth-first: level 1 = neighbours, level 2 = their neighbours, …
      const level = new Map([[start, 0]])
      const queue = [start]
      while (queue.length) {
        const here = queue.shift()
        const next = level.get(here) + 1
        if (next > RIPPLE_RINGS) continue
        for (const n of S.neighbours[here] || []) {
          if (!level.has(n)) {
            level.set(n, next)
            queue.push(n)
            // One pulse per link, leaving when the wave reaches `here`.
            S.pulses.push({ path: [here, n], hop: 0, k: -(next - 1) * 0.9, speed: 4, bright: true, target: null })
          }
        }
      }
    }

    // Is this spot "empty background"? Not a button, link, field, card or menu.
    const BUSY_SPOT = 'button, a, input, select, textarea, label, form, nav, [role], .glass, .composer'
    function onPointerMove(e) {
      S.pointer = { x: e.clientX, y: e.clientY, on: true }
    }
    function onPointerLeave() {
      S.pointer.on = false
    }
    function onPointerDown(e) {
      if (!interactiveRef.current || reduced) return
      if (e.target instanceof Element && e.target.closest(BUSY_SPOT)) return
      ripple({ x: e.clientX, y: e.clientY })
      // Fingers don't hover: let the push follow a tap only while touching.
      if (e.pointerType !== 'mouse') S.pointer = { x: e.clientX, y: e.clientY, on: true }
    }
    function onPointerUp(e) {
      if (e.pointerType !== 'mouse') S.pointer.on = false
    }

    // ---- What the app tells us (meshBus) ----------------------------------------
    const centre = () => ({ x: width / 2, y: height * 0.46 })
    function onEvent({ type, point }) {
      const at = point || centre()
      if (type === 'add') {
        if (S.dots.length >= MAX_DOTS) { // full: just light up a dot
          S.dots[Math.floor(Math.random() * S.dots.length)].flash = 1
        } else {
          const p = [rand(-1, 1), rand(-1, 1), rand(-1, 1)]
          const length = Math.hypot(...p) || 1
          const dot = makeDot(p.map((v) => v / length), 1)
          dot.joinFrom = reduced ? null : at
          dot.born = S.clock
          S.dots.push(dot)
          linkDot(S.dots, S.links, S.dots.length - 1)
          rebuildNeighbours()
        }
      } else if (type === 'reject' && !reduced) {
        for (let i = 0; i < 16; i++) {
          const angle = rand(0, Math.PI * 2)
          const speed = rand(30, 110)
          S.sparks.push({ x: at.x, y: at.y, vx: Math.cos(angle) * speed, vy: Math.sin(angle) * speed, life: rand(0.7, 1) })
        }
      } else if (type === 'retrieve' && !reduced && S.screen.length) {
        // The dot nearest the answer (front of the ball) receives the pulses.
        let goal = 0
        let best = Infinity
        S.screen.forEach((p, i) => {
          const d = Math.hypot(p.x - at.x, p.y - at.y) * (p.depth > 0.45 ? 1 : 3)
          if (d < best) { best = d; goal = i }
        })
        for (let n = 0; n < 5; n++) {
          const start = Math.floor(Math.random() * S.dots.length)
          const path = route(S.neighbours, start, goal)
          if (path && path.length > 2) {
            S.pulses.push({ path, hop: 0, k: -n * 0.35, speed: 5, target: at })
          }
        }
      }
      redraw() // a still background has no loop running: show the change
    }

    // ---- Start ---------------------------------------------------------------------
    setUp()
    resize()
    let frame = 0
    let previous = performance.now()

    // Slow device? Measured during the black first half-second, before any dot
    // is visible, so switching to fewer dots can't be seen.
    function checkSpeed(rawDt) {
      if (S.perf.checked || S.mode !== 'intro' || freezeAt !== null) return
      if (S.t < tl.appearFrom - 0.05) {
        S.perf.n += 1
        S.perf.sum += rawDt
        return
      }
      S.perf.checked = true
      const average = S.perf.sum / Math.max(1, S.perf.n)
      if (S.perf.n >= 5 && average > 0.03 && S.dots.length > LOW_COUNT) { // under ~33 fps
        S.lowPower = true
        setUp(LOW_COUNT)
      }
    }

    // Nothing left to move in a still (reduce motion) background: stop the loop.
    const idle = () => reduced && S.mode === 'background' && !S.pulses.length && !S.sparks.length
      && !S.rings.length && !S.beams.length && !S.dots.some((d) => d.joinFrom || d.flash > 0)

    function tick(now) {
      try {
        const rawDt = (now - previous) / 1000
        const dt = Math.min(0.05, rawDt) // no jump after a pause
        previous = now
        if (S.mode === 'intro' && !introRef.current) { S.mode = 'outro'; S.outroAt = S.clock }
        checkSpeed(rawDt)
        step(dt)
        draw()
      } catch (error) {
        // Drawing failed on this device: end the intro, show the app. Never blank.
        console.warn('MemoryMesh: background animation stopped:', error)
        introClock.t = Number.MAX_SAFE_INTEGER
        onCannotDrawRef.current()
        return
      }
      if (idle()) { S.sleeping = true; return }
      frame = requestAnimationFrame(tick)
    }
    function start() {
      cancelAnimationFrame(frame)
      S.sleeping = false
      previous = performance.now()
      frame = requestAnimationFrame(tick)
    }
    // Draw once (still background) or wake the loop up (something new to show).
    const redraw = () => { if (S.sleeping) draw() }

    // Resize and phone rotation: new size, then a fresh picture. Rotation can
    // report the new size a moment late, so check again shortly after.
    const onResize = () => { resize(); draw() }
    const onRotate = () => { onResize(); setTimeout(onResize, 300) }
    // Pause completely while the tab is hidden (saves battery).
    const onVisibility = () => {
      if (document.hidden) cancelAnimationFrame(frame)
      else if (!S.sleeping) start()
    }
    window.addEventListener('resize', onResize)
    window.addEventListener('orientationchange', onRotate)
    document.addEventListener('visibilitychange', onVisibility)
    // "passive": these only watch; they never delay scrolling, clicking or typing.
    window.addEventListener('pointermove', onPointerMove, { passive: true })
    window.addEventListener('pointerdown', onPointerDown, { passive: true })
    window.addEventListener('pointerup', onPointerUp, { passive: true })
    document.documentElement.addEventListener('pointerleave', onPointerLeave)
    window.addEventListener('blur', onPointerLeave)
    const stopListening = onMeshEvent(onEvent)
    redrawRef.current = redraw
    start()

    return () => {
      cancelAnimationFrame(frame)
      redrawRef.current = () => {}
      window.removeEventListener('resize', onResize)
      window.removeEventListener('orientationchange', onRotate)
      document.removeEventListener('visibilitychange', onVisibility)
      window.removeEventListener('pointermove', onPointerMove)
      window.removeEventListener('pointerdown', onPointerDown)
      window.removeEventListener('pointerup', onPointerUp)
      document.documentElement.removeEventListener('pointerleave', onPointerLeave)
      window.removeEventListener('blur', onPointerLeave)
      stopListening()
    }
  }, [reduced, gentle, introKey, freezeAt])

  // A still background has no running loop: redraw by hand when "thinking" changes.
  useEffect(() => { redrawRef.current() }, [thinking])

  return (
    // pointer-events-none: the canvas never blocks a click.
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      {/* A very soft sea-blue light behind the ball, darker towards the edges. */}
      <div ref={lightRef} className="absolute inset-0"
        style={{ background: 'radial-gradient(ellipse at 50% 46%, rgba(14,124,140,0.16), transparent 60%)' }} />
      <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" />
    </div>
  )
}
