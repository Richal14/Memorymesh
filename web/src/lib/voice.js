// Voice typing helpers: which way this browser can listen, plus friendly messages.
//
// Two ways to turn speech into text:
//   "live"   the browser's own speech recognition. Reliable only in real Chrome
//            and Edge (Android and computers): the words appear while you speak.
//   "record" everyone else (iPhone, iPad, Firefox, Safari): record a short clip,
//            send it to our server (/transcribe), get the text back.
// If the server can't do "record" (no Groq key), a browser that has SOME
// built-in recognition (e.g. Safari) still gets "live" as a last resort.

export const SILENCE_MS = 3000 // stop after 3 s without speech
export const MAX_MS = 30000 // and never record longer than 30 s

// ---------------------------------------------------------------------------
// Spoken language (☰ menu → Settings). Remembered in this browser.
// ---------------------------------------------------------------------------
export const VOICE_LANGS = [
  { id: 'en', label: 'English', speech: 'en-IN' },
  { id: 'hi', label: 'हिन्दी · Hindi', speech: 'hi-IN' },
  { id: 'kn', label: 'ಕನ್ನಡ · Kannada', speech: 'kn-IN' },
]
const LANG_KEY = 'mm-voice-lang'

export function getVoiceLang() {
  try {
    const id = localStorage.getItem(LANG_KEY)
    return VOICE_LANGS.find((l) => l.id === id) || VOICE_LANGS[0]
  } catch {
    return VOICE_LANGS[0]
  }
}

export function setVoiceLang(id) {
  try { localStorage.setItem(LANG_KEY, id) } catch { /* storage blocked: use English */ }
}

// ---------------------------------------------------------------------------
// What this device is (only used to pick the way and the help text)
// ---------------------------------------------------------------------------
export function deviceKind() {
  const ua = navigator.userAgent
  // iPadOS pretends to be a Mac; a Mac with a touch screen is an iPad.
  if (/iPad|iPhone|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1)) return 'ios'
  if (/Android/.test(ua)) return 'android'
  return 'computer'
}

export const Recognition = typeof window !== 'undefined'
  ? window.SpeechRecognition || window.webkitSpeechRecognition
  : null

// Built-in recognition we trust: real Chrome or Edge, not on iPhone/iPad (every
// browser there is Safari underneath) and not the look-alikes whose built-in
// recognition exists but fails (Brave, Opera, Samsung Internet, …).
export function liveIsReliable() {
  if (!Recognition || deviceKind() === 'ios') return false
  const ua = navigator.userAgent
  if (/Firefox|FxiOS|OPR\/|Opera|SamsungBrowser|YaBrowser|Vivaldi|DuckDuckGo/.test(ua)) return false
  if (navigator.brave) return false
  return /Chrome\/|Edg\//.test(ua)
}

export function canRecord() {
  return typeof window !== 'undefined' && !!window.MediaRecorder && !!navigator.mediaDevices?.getUserMedia
}

// Recording format. iPhones/Safari: mp4 (AAC). Chrome: webm. Firefox: ogg.
export function pickRecordingType() {
  const apple = deviceKind() === 'ios' || (/Safari\//.test(navigator.userAgent) && !/Chrome|Chromium|Edg/.test(navigator.userAgent))
  const types = apple
    ? ['audio/mp4', 'audio/webm;codecs=opus', 'audio/webm']
    : ['audio/webm;codecs=opus', 'audio/webm', 'audio/ogg;codecs=opus', 'audio/ogg', 'audio/mp4']
  return types.find((t) => MediaRecorder.isTypeSupported?.(t)) || ''
}

// Put spoken words after whatever was already typed.
export function joinText(before, spoken) {
  const a = (before || '').trimEnd()
  const b = (spoken || '').trim()
  return a && b ? `${a} ${b}` : a || b
}

// ---------------------------------------------------------------------------
// Friendly messages
// ---------------------------------------------------------------------------
export const NO_SPEECH = { message: "I didn't hear anything. Tap the microphone and speak a little louder." }
export const OFFLINE = { message: "You're offline. Voice typing needs the internet, but you can still type." }

// The microphone is blocked: simple steps for THIS kind of device.
export function blockedHelp() {
  const steps = {
    ios: [
      'In Safari: tap "aA" in the address bar → Website Settings → Microphone → Allow.',
      'Or open the Settings app → Safari (or Chrome) → Microphone → Allow.',
      'Then reload this page and tap 🎤 again.',
    ],
    android: [
      'Tap the icon left of the web address (🔒 or ⓘ) → Permissions → Microphone → Allow.',
      'Still blocked? Phone Settings → Apps → Chrome → Permissions → Microphone → Allow.',
      'Then reload this page and tap 🎤 again.',
    ],
    computer: [
      'Click the icon left of the web address (🔒) → Microphone → Allow.',
      'Then reload this page and tap 🎤 again.',
    ],
  }[deviceKind()]
  return { message: 'The microphone is blocked, so I can\'t hear you. To allow it:', steps }
}

// getUserMedia failures → a message.
export function micError(error) {
  const name = error?.name
  if (name === 'NotAllowedError' || name === 'SecurityError' || name === 'PermissionDeniedError') return blockedHelp()
  if (name === 'NotFoundError' || name === 'DevicesNotFoundError') return { message: "I couldn't find a microphone on this device." }
  if (name === 'NotReadableError' || name === 'AbortError') return { message: 'Another app is using the microphone. Close it and try again.' }
  return { message: "The microphone didn't start this time. Please try again, or type." }
}
