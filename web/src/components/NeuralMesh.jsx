// The faint sea-blue "neural mesh" behind every page.
//
// About 90 dots sit on an invisible ball. Each dot is linked to its 3 nearest
// neighbours, and the ball turns slowly. It's drawn on a <canvas> (one picture
// redrawn ~60 times a second), which is much cheaper than 90 HTML elements.
//
//  - Intro: when the page opens, the dots and links fade in one after another,
//    as if the network were waking up.
//  - Thinking: while MemoryMesh works on a message, little lights travel along
//    the links (`thinking` = true).
//  - Reduce motion (device setting): no turning, no travelling lights; the mesh
//    is drawn once, a little brighter while thinking.
import { useEffect, useRef } from 'react'

const COUNT = 90 // dots
const LINKS_PER_DOT = 3
const TURN_SPEED = 0.05 // radians per second: one full turn in about 2 minutes
const INTRO_MS = 2200
const SEA = '25, 167, 224' // sea blue, as "r, g, b" for rgba()
const LIGHT = '127, 220, 255'

// Dots spread evenly over a ball (the "Fibonacci sphere" trick).
function makeDots() {
  const dots = []
  const golden = Math.PI * (3 - Math.sqrt(5))
  for (let i = 0; i < COUNT; i++) {
    const y = 1 - (i / (COUNT - 1)) * 2
    const r = Math.sqrt(1 - y * y)
    dots.push({ x: Math.cos(golden * i) * r, y, z: Math.sin(golden * i) * r })
  }
  return dots
}

// Link every dot to its nearest neighbours (each pair only once).
function makeLinks(dots) {
  const seen = new Set()
  const links = []
  dots.forEach((a, i) => {
    dots
      .map((b, j) => ({ j, d: (a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2 }))
      .filter((n) => n.j !== i)
      .sort((p, q) => p.d - q.d)
      .slice(0, LINKS_PER_DOT)
      .forEach(({ j }) => {
        const key = i < j ? `${i}-${j}` : `${j}-${i}`
        if (!seen.has(key)) { seen.add(key); links.push([i, j]) }
      })
  })
  return links
}

export default function NeuralMesh({ thinking = false, reduced = false }) {
  const canvasRef = useRef(null)
  const thinkingRef = useRef(thinking)
  thinkingRef.current = thinking
  const redraw = useRef(() => {})

  useEffect(() => {
    const canvas = canvasRef.current
    const ctx = canvas.getContext('2d')
    const dots = makeDots()
    const links = makeLinks(dots)
    const started = performance.now()
    let pulses = [] // lights travelling along links: { link, t, speed }
    let lastSpawn = 0
    let angle = 0.6
    let previous = started
    let frame = 0
    let width = 0
    let height = 0

    function resize() {
      const ratio = Math.min(window.devicePixelRatio || 1, 2)
      width = window.innerWidth
      height = window.innerHeight
      canvas.width = width * ratio
      canvas.height = height * ratio
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0)
    }

    // Turn a dot on the ball into a point on the screen (with a bit of perspective).
    function project(dot, radius, cx, cy) {
      const cos = Math.cos(angle)
      const sin = Math.sin(angle)
      const x = dot.x * cos - dot.z * sin
      const z0 = dot.x * sin + dot.z * cos
      const tilt = 0.35 // look at the ball slightly from above
      const y = dot.y * Math.cos(tilt) - z0 * Math.sin(tilt)
      const z = dot.y * Math.sin(tilt) + z0 * Math.cos(tilt)
      const scale = 2.6 / (2.6 - z)
      return { x: cx + x * radius * scale, y: cy + y * radius * scale, depth: (z + 1) / 2 }
    }

    function draw(now) {
      const intro = reduced ? 1 : Math.min(1, (now - started) / INTRO_MS)
      const busy = thinkingRef.current
      const radius = Math.min(width, height) * (width < 640 ? 0.48 : 0.4)
      const cx = width / 2
      const cy = height * 0.46
      const points = dots.map((d) => project(d, radius, cx, cy))

      ctx.clearRect(0, 0, width, height)
      const glowUp = busy ? 1.6 : 1

      // Links: fade in during the intro, front links brighter than back ones.
      links.forEach(([i, j], n) => {
        const appear = Math.max(0, Math.min(1, intro * 1.4 - (n / links.length) * 0.4))
        if (!appear) return
        const a = points[i]
        const b = points[j]
        const alpha = (0.05 + 0.13 * ((a.depth + b.depth) / 2)) * appear * glowUp
        ctx.strokeStyle = `rgba(${SEA}, ${alpha})`
        ctx.lineWidth = 1
        ctx.beginPath()
        ctx.moveTo(a.x, a.y)
        ctx.lineTo(b.x, b.y)
        ctx.stroke()
      })

      // Dots.
      points.forEach((p, n) => {
        const appear = Math.max(0, Math.min(1, intro * 1.6 - (n / COUNT) * 0.6))
        if (!appear) return
        ctx.fillStyle = `rgba(${SEA}, ${(0.18 + 0.45 * p.depth) * appear * Math.min(glowUp, 1.3)})`
        ctx.beginPath()
        ctx.arc(p.x, p.y, 1 + 1.4 * p.depth, 0, Math.PI * 2)
        ctx.fill()
      })

      // Travelling lights while thinking.
      pulses.forEach((pulse) => {
        const [i, j] = links[pulse.link]
        const a = points[i]
        const b = points[j]
        const x = a.x + (b.x - a.x) * pulse.t
        const y = a.y + (b.y - a.y) * pulse.t
        const fade = Math.sin(Math.PI * pulse.t) // bright in the middle of its trip
        const halo = ctx.createRadialGradient(x, y, 0, x, y, 14)
        halo.addColorStop(0, `rgba(${LIGHT}, ${0.9 * fade})`)
        halo.addColorStop(1, `rgba(${LIGHT}, 0)`)
        ctx.fillStyle = halo
        ctx.beginPath()
        ctx.arc(x, y, 14, 0, Math.PI * 2)
        ctx.fill()
      })
    }

    function tick(now) {
      const seconds = Math.min(0.05, (now - previous) / 1000) // no big jump after a hidden tab
      previous = now
      angle += TURN_SPEED * seconds
      // New lights while thinking; old ones finish their trip.
      if (thinkingRef.current && now - lastSpawn > 90 && pulses.length < 16) {
        pulses.push({ link: Math.floor(Math.random() * links.length), t: 0, speed: 1.2 + Math.random() })
        lastSpawn = now
      }
      pulses = pulses.map((p) => ({ ...p, t: p.t + p.speed * seconds })).filter((p) => p.t < 1)
      draw(now)
      frame = requestAnimationFrame(tick)
    }

    resize()
    redraw.current = () => draw(performance.now())
    const onResize = () => { resize(); draw(performance.now()) }
    window.addEventListener('resize', onResize)
    if (reduced) draw(performance.now())
    else frame = requestAnimationFrame(tick)
    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('resize', onResize)
    }
  }, [reduced])

  // Reduce motion: no animation loop, so redraw by hand when "thinking" changes.
  useEffect(() => { if (reduced) redraw.current() }, [thinking, reduced])

  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      {/* A soft sea-blue light behind the mesh, darker towards the edges. */}
      <div className="absolute inset-0"
        style={{ background: 'radial-gradient(ellipse at 50% 42%, rgba(11,95,143,0.22), transparent 62%)' }} />
      <canvas ref={canvasRef} className="absolute inset-0 h-full w-full" />
    </div>
  )
}
