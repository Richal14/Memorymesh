// The 🎤 button: tap once to start, tap again to stop.
//
// It also stops by itself after 3 s of silence or 30 s in total. While it
// listens, the mic turns red and pulses, a small sound wave follows your voice
// and "Listening…" shows. The words land in the text box so you can check and
// fix them; nothing is ever sent until YOU press send.
//
// Which way it listens is chosen in lib/voice.js ("live" or "record").
import { useEffect, useRef, useState } from 'react'
import { api } from '../lib/api'
import {
  MAX_MS, NO_SPEECH, OFFLINE, Recognition, SILENCE_MS, blockedHelp, canRecord, getVoiceLang,
  joinText, liveIsReliable, micError, pickRecordingType,
} from '../lib/voice'

// Asked once per page: can the server turn recordings into text?
let serverVoice = null
function serverCanTranscribe() {
  serverVoice = serverVoice || api.voiceInfo().then((info) => !!info.available).catch(() => false)
  return serverVoice
}

let liveBroken = false // built-in recognition failed here once: record from now on

function chooseWay(serverOk) {
  if (liveIsReliable() && !liveBroken) return 'live'
  if (canRecord() && serverOk) return 'record'
  if (Recognition && !liveBroken) return 'live' // a weaker built-in one beats nothing
  return null
}

// The little sound wave: five bars that grow with the voice level (0..1).
function Wave({ level }) {
  const shape = [0.5, 0.85, 1, 0.75, 0.45]
  return (
    <span aria-hidden className="flex h-5 items-center gap-[3px]">
      {shape.map((s, i) => (
        <span key={i} className="w-[3px] rounded-full bg-bad transition-[height] duration-100"
          style={{ height: `${Math.round(4 + 16 * Math.min(1, level * s))}px` }} />
      ))}
    </span>
  )
}

export default function VoiceButton({ text, setText, onError, disabled, inputRef }) {
  const [way, setWay] = useState(() => chooseWay(false))
  const [status, setStatus] = useState('idle') // idle | starting | listening | working
  const [level, setLevel] = useState(0)
  const stopRef = useRef(null) // how to stop whatever is running
  const textRef = useRef(text)
  textRef.current = text

  // Browsers that would record: ask the server once whether it can transcribe.
  useEffect(() => {
    if (liveIsReliable()) return
    let alive = true
    serverCanTranscribe().then((ok) => { if (alive) setWay(chooseWay(ok)) })
    return () => { alive = false }
  }, [])

  // Leaving the page while listening: stop and let go of the microphone.
  useEffect(() => () => stopRef.current?.(true), [])

  if (!way) return null // this browser can't do voice at all: no button

  function finished() {
    stopRef.current = null
    setLevel(0)
  }

  function showText(spoken) {
    // Put the cursor in the box so the words can be checked and fixed (not on
    // phones, where that would pop the keyboard over everything).
    if (!window.matchMedia?.('(pointer: coarse)').matches) inputRef?.current?.querySelector('input')?.focus()
    return spoken
  }

  // ----- "live": the browser's own recognition, words appear as you speak -----
  function startLive() {
    const rec = new Recognition()
    rec.lang = getVoiceLang().speech // en-IN by default
    rec.interimResults = true
    // Android's Chrome repeats words in continuous mode; there it stops by itself after a pause.
    rec.continuous = !/Android/.test(navigator.userAgent)
    const before = textRef.current
    const started = Date.now()
    let lastHeard = Date.now()
    let finalText = ''
    let heard = false
    let failed = false

    rec.onresult = (e) => {
      let interim = ''
      for (let i = e.resultIndex; i < e.results.length; i++) {
        if (e.results[i].isFinal) finalText += e.results[i][0].transcript
        else interim += e.results[i][0].transcript
      }
      heard = true
      lastHeard = Date.now()
      setLevel(1)
      setText(joinText(before, finalText + interim))
    }
    rec.onsoundstart = () => { lastHeard = Date.now(); setLevel(0.6) }
    rec.onerror = (e) => {
      failed = true
      if (e.error === 'aborted') return
      if (e.error === 'not-allowed') onError(blockedHelp())
      else if (e.error === 'no-speech') onError(NO_SPEECH)
      else if (e.error === 'audio-capture') onError({ message: "I couldn't find a microphone on this device." })
      else if (!navigator.onLine) onError(OFFLINE)
      else if (canRecord()) {
        // Built-in recognition doesn't work in this browser: switch to recording.
        liveBroken = true
        serverCanTranscribe().then((ok) => setWay(chooseWay(ok)))
        onError({ message: 'Voice typing needed another way on this browser. Tap 🎤 again.' })
      } else onError({ message: "Voice typing didn't work this time. You can still type." })
    }
    rec.onend = () => {
      clearInterval(timer)
      finished()
      setStatus('idle')
      if (heard) showText()
      else if (!failed) onError(NO_SPEECH)
    }
    const timer = setInterval(() => {
      setLevel((l) => l * 0.7) // the wave settles between words
      const now = Date.now()
      if (now - lastHeard > SILENCE_MS || now - started > MAX_MS) rec.stop()
    }, 150)
    stopRef.current = (abort) => (abort ? rec.abort() : rec.stop())
    rec.start()
    setStatus('listening')
  }

  // ----- "record": record a clip, the server turns it into text -----
  async function startRecording() {
    // Made inside the tap itself: iPhones only allow sound processing then.
    const Ctx = window.AudioContext || window.webkitAudioContext
    let audio = null
    try { audio = Ctx ? new Ctx() : null } catch { audio = null }
    setStatus('starting')
    let stream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
    } catch (error) {
      audio?.close?.()
      setStatus('idle')
      onError(micError(error))
      return
    }

    const type = pickRecordingType()
    let recorder
    try { recorder = new MediaRecorder(stream, type ? { mimeType: type } : undefined) } catch { recorder = new MediaRecorder(stream) }
    let chunks = []
    recorder.ondataavailable = (e) => { if (e.data?.size) chunks.push(e.data) }

    // Listen to the loudness: drives the wave and the 3-second silence stop.
    let analyser = null
    if (audio) {
      try {
        audio.resume?.()
        analyser = audio.createAnalyser()
        analyser.fftSize = 1024
        audio.createMediaStreamSource(stream).connect(analyser)
      } catch { analyser = null }
    }
    const samples = new Uint8Array(1024)
    const started = Date.now()
    let lastSound = started
    let heard = !analyser // can't measure loudness: assume speech, stop by tap or 30 s
    let anySignal = false
    let floor = 0.01 // background noise, learned as we go
    let aborted = false

    const timer = setInterval(() => {
      const now = Date.now()
      if (analyser) {
        analyser.getByteTimeDomainData(samples)
        let sum = 0
        for (const v of samples) sum += ((v - 128) / 128) ** 2
        const loud = Math.sqrt(sum / samples.length)
        if (loud > 0) anySignal = true
        floor = loud < floor ? loud : floor + (loud - floor) * 0.01
        if (loud > Math.max(0.02, floor * 2.5)) { heard = true; lastSound = now }
        setLevel(Math.min(1, loud * 6))
        // Some phones give the page silence while recording fine: don't trust it.
        if (!anySignal && now - started > 1500) { analyser = null; heard = true }
      }
      if ((analyser && now - lastSound > SILENCE_MS) || now - started > MAX_MS) stop()
    }, 100)

    function release() {
      clearInterval(timer)
      stream.getTracks().forEach((t) => t.stop()) // the phone's "mic on" light goes off
      audio?.close?.()
      finished()
    }

    function stop(abort = false) {
      aborted = aborted || abort
      if (recorder.state !== 'inactive') recorder.stop()
      else release()
    }

    recorder.onstop = async () => {
      release()
      const kind = recorder.mimeType || type || 'audio/mp4'
      const clip = new Blob(chunks, { type: kind })
      chunks = [] // the recording is only kept until it has been turned into text
      if (aborted) { setStatus('idle'); return }
      if (!heard || !clip.size) { setStatus('idle'); onError(NO_SPEECH); return }
      setStatus('working')
      try {
        const { text: spoken } = await api.transcribe(clip, kind, getVoiceLang().id)
        setText((current) => joinText(current, spoken))
        showText()
      } catch (error) {
        onError(error.offline || !navigator.onLine ? OFFLINE : { message: error.message })
      } finally {
        setStatus('idle')
      }
    }

    stopRef.current = stop
    recorder.start()
    setStatus('listening')
  }

  function toggle() {
    if (status === 'listening') { stopRef.current?.(); return }
    if (status !== 'idle') return
    onError(null)
    if (!navigator.onLine) { onError(OFFLINE); return }
    if (way === 'live') {
      try { startLive() } catch { setStatus('idle'); onError({ message: "Voice typing didn't start. You can still type." }) }
    } else {
      startRecording().catch(() => { setStatus('idle'); onError({ message: "Voice typing didn't start. You can still type." }) })
    }
  }

  const listening = status === 'listening'
  const working = status === 'working' || status === 'starting'
  return (
    <>
      {(listening || status === 'working') && (
        <span role="status" className="flex min-w-0 items-center gap-2 text-sm text-head">
          {listening ? <><Wave level={level} /><span>Listening…</span></> : <span className="text-muted">Turning speech into text…</span>}
        </span>
      )}
      <button type="button" onClick={toggle} disabled={disabled || working}
        aria-label={listening ? 'Stop listening' : 'Speak instead of typing'} aria-pressed={listening}
        data-voice-way={way}
        className={`mic-button relative grid h-10 w-10 shrink-0 place-items-center rounded-full text-lg transition-colors disabled:opacity-40 ${
          listening ? 'mic-live bg-bad text-ink' : 'text-muted hover:bg-white/10 hover:text-head'}`}>
        {working ? <span className="mic-spinner" aria-hidden /> : '🎤'}
      </button>
    </>
  )
}
