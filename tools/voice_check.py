"""Check the 🎤 button with a FAKE microphone (Playwright + Chromium).

    .venv\\Scripts\\python.exe tools\\voice_check.py                       (local: http://localhost:5173)
    .venv\\Scripts\\python.exe tools\\voice_check.py https://memorymesh-five.vercel.app

Chromium can pretend to have a microphone that plays a sound file. We make
small sound files (a "voice" tone, then silence) and check both ways the button
listens:
  - "record" (iPhone, iPad, Firefox, Safari): recording -> /transcribe -> text.
    The server's answer is faked here, so no Groq key is needed and no real
    audio leaves this computer.
  - "live" (Chrome/Edge): the browser's own recognition, faked with a stand-in
    that "hears" words one by one.
And the friendly messages: blocked microphone (iPhone/Android steps), no
speech, offline, server error. Nothing is ever sent by itself.
Screenshots go to screenshots/voice/ (not in git).
"""

import math
import random
import struct
import sys
import tempfile
import time
import wave
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173"
OUT = Path(__file__).resolve().parent.parent / "screenshots" / "voice"
TMP = Path(tempfile.mkdtemp(prefix="mm-voice-"))
SPOKEN = "I moved to Pune"

# Take away the browser's own recognition, so the button must record.
NO_LIVE = "delete window.SpeechRecognition; delete window.webkitSpeechRecognition;"

# A stand-in for Chrome's recognition: "hears" three growing guesses, the last
# one final, then stays quiet (the button must stop by itself after 3 s).
FAKE_LIVE = """
window.__voice = { lang: null, started: 0 };
class FakeRecognition {
  start() {
    window.__voice.lang = this.lang; window.__voice.started++;
    const say = (text, final, ms) => setTimeout(() => {
      const result = [{ transcript: text }]; result.isFinal = final;
      this.onresult && this.onresult({ resultIndex: 0, results: [result] });
    }, ms);
    say('I moved', false, 300); say('I moved to', false, 700); say('I moved to Pune', true, 1100);
  }
  stop() { setTimeout(() => this.onend && this.onend(), 50) }
  abort() { this.stop() }
}
window.webkitSpeechRecognition = FakeRecognition; window.SpeechRecognition = FakeRecognition;
"""

PIXEL = {"user_agent": "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) "
                       "Chrome/130.0.0.0 Mobile Safari/537.36", "viewport": {"width": 412, "height": 839},
         "is_mobile": True, "has_touch": True}
IPHONE = {"user_agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 "
                        "(KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
          "viewport": {"width": 390, "height": 664}, "is_mobile": True, "has_touch": True}


def make_wav(name, parts):
    """Write a 16 kHz mono WAV from (seconds, loudness) parts; 'tone' = a voice-like hum."""
    path = TMP / name
    rate = 16000
    frames = bytearray()
    for seconds, kind in parts:
        for i in range(int(seconds * rate)):
            t = i / rate
            if kind == "tone":
                v = 0.35 * (math.sin(2 * math.pi * 220 * t) + 0.5 * math.sin(2 * math.pi * 440 * t)) / 1.5
            else:  # a quiet room: a little noise, never perfectly silent
                v = random.uniform(-0.002, 0.002)
            frames += struct.pack("<h", int(v * 32767))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    return str(path)


def launch(playwright, wav=None):
    """Chromium with a fake microphone (playing `wav`, if given) that is always allowed."""
    args = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"]
    if wav:
        args.append(f"--use-file-for-fake-audio-capture={wav}")
    return playwright.chromium.launch(args=args)


def open_page(browser, init="", device=None, server=True, reply=None):
    """Open Home (intro skipped), with /transcribe faked. Returns (page, record of requests)."""
    context = browser.new_context(**(device or {"viewport": {"width": 1366, "height": 768}}))
    if init:
        context.add_init_script(init)
    seen = {"posts": [], "chat": 0}

    def info(route):
        route.fulfill(json={"available": server, "languages": {}})

    def fake_transcribe(route):
        request = route.request
        seen["posts"].append({"type": request.headers.get("content-type", ""),
                              "size": len(request.post_data_buffer or b""), "url": request.url})
        if reply:
            route.fulfill(status=reply[0], json=reply[1])
        else:
            route.fulfill(json={"text": SPOKEN})

    context.route("**/api/transcribe", info)
    context.route("**/api/transcribe?*", fake_transcribe)
    page = context.new_page()
    page.on("request", lambda r: seen.__setitem__("chat", seen["chat"] + ("/api/chat" in r.url)))
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)[:150]))
    seen["errors"] = errors
    page.goto(URL, wait_until="domcontentloaded")
    page.get_by_role("button", name="Skip intro").click(timeout=15000)  # straight to the box
    page.locator("[aria-label=Intro]").wait_for(state="detached", timeout=8000)
    page.locator("#composer input").wait_for(state="visible", timeout=15000)
    return page, seen


def mic(page):
    return page.locator("button[data-voice-way]")


def box(page):
    return page.locator("#composer input").input_value()


def alert_text(page):
    alert = page.locator("#composer + [role=alert], [role=alert]:has-text('🎤')")
    return alert.first.inner_text() if alert.count() else ""


# ---------------------------------------------------------------------------
def check_record_stops_on_silence(playwright, wav):
    """iPhone-style recording: speak, go quiet -> stops by itself -> text in the box."""
    browser = launch(playwright, wav)
    page, seen = open_page(browser, NO_LIVE)
    problems = []
    if mic(page).get_attribute("data-voice-way") != "record":
        problems.append(f"expected the record way, got {mic(page).get_attribute('data-voice-way')}")
    mic(page).click()
    start = time.time()
    page.get_by_text("Listening…").wait_for(timeout=4000)
    page.wait_for_timeout(600)
    if mic(page).get_attribute("aria-pressed") != "true" or "bg-bad" not in (mic(page).get_attribute("class") or ""):
        problems.append("the mic is not red / pressed while listening")
    heights = page.evaluate("[...document.querySelectorAll('[role=status] span.bg-bad')].map(b => b.offsetHeight)")
    if not heights or max(heights) <= 6:
        problems.append(f"the sound wave doesn't react to the voice (bar heights {heights})")
    page.screenshot(path=str(OUT / "record-listening.png"))
    page.wait_for_function(f"document.querySelector('#composer input').value === {SPOKEN!r}", timeout=12000)
    took = time.time() - start
    if not 3 <= took <= 7.5:
        problems.append(f"stopped after {took:.1f}s (expected ~1.2 s speech + 3 s silence)")
    if not seen["posts"] or not seen["posts"][0]["type"].startswith("audio/webm") or seen["posts"][0]["size"] < 500:
        problems.append(f"the recording sent looks wrong: {seen['posts']}")
    if seen["chat"]:
        problems.append("the message was SENT by itself")
    page.screenshot(path=str(OUT / "record-text-in-box.png"))
    problems += seen["errors"]
    browser.close()
    return problems, f"auto-stop after {took:.1f}s"


def check_tap_to_stop_and_keep_typed_text(playwright):
    """Tap to start, tap to stop; words go AFTER what was typed; iPhone records mp4."""
    browser = launch(playwright)  # Chromium's own fake mic: beeps, never quiet for 3 s
    page, seen = open_page(browser, NO_LIVE, device=IPHONE)
    page.locator("#composer input").fill("Hello,")
    mic(page).click()
    page.get_by_text("Listening…").wait_for(timeout=4000)
    page.wait_for_timeout(1500)
    mic(page).click()  # tap again = stop
    problems = []
    try:
        page.wait_for_function("document.querySelector('#composer input').value === 'Hello, I moved to Pune'", timeout=6000)
    except Exception:
        problems.append(f"box says {box(page)!r}")
    kind = seen["posts"][0]["type"] if seen["posts"] else ""
    if not kind.startswith("audio/mp4"):
        problems.append(f"an iPhone should record audio/mp4, sent {kind!r}")
    if "lang=en" not in (seen["posts"][0]["url"] if seen["posts"] else ""):
        problems.append("language not sent")
    if seen["chat"]:
        problems.append("the message was SENT by itself")
    browser.close()
    return problems, f"sent {kind}"


def check_silence_only(playwright, wav):
    """Nobody speaks: stops after 3 s, says so, and sends no audio anywhere."""
    browser = launch(playwright, wav)
    page, seen = open_page(browser, NO_LIVE)
    mic(page).click()
    problems = []
    try:
        page.get_by_text("I didn't hear anything").wait_for(timeout=8000)
    except Exception:
        problems.append("no 'didn't hear anything' message")
    if seen["posts"]:
        problems.append("silence was sent to the server")
    page.screenshot(path=str(OUT / "no-speech.png"))
    browser.close()
    return problems, ""


def check_blocked(playwright, device, name, expected):
    """Microphone permission denied: friendly steps for this kind of phone."""
    browser = launch(playwright)
    deny = NO_LIVE + ("navigator.mediaDevices.getUserMedia = () => "
                      "Promise.reject(new DOMException('denied', 'NotAllowedError'));")
    page, seen = open_page(browser, deny, device=device)
    mic(page).click()
    problems = []
    try:
        page.get_by_text("The microphone is blocked").wait_for(timeout=4000)
        if expected not in alert_text(page):
            problems.append(f"steps don't mention {expected!r}: {alert_text(page)!r}")
    except Exception:
        problems.append("no 'microphone is blocked' message")
    page.screenshot(path=str(OUT / f"blocked-{name}.png"))
    browser.close()
    return problems, ""


def check_offline(playwright):
    """No internet: says so straight away."""
    browser = launch(playwright)
    page, seen = open_page(browser, NO_LIVE)
    page.context.set_offline(True)
    mic(page).click()
    problems = []
    try:
        page.get_by_text("You're offline").wait_for(timeout=3000)
    except Exception:
        problems.append("no offline message")
    browser.close()
    return problems, ""


def check_server_error(playwright):
    """The speech service fails: its friendly message shows, the box keeps its text."""
    browser = launch(playwright)
    page, seen = open_page(browser, NO_LIVE, reply=(422, {"detail": "I couldn't turn that into words right now. Please try again, or type."}))
    page.locator("#composer input").fill("keep me")
    mic(page).click()
    page.get_by_text("Listening…").wait_for(timeout=4000)
    page.wait_for_timeout(800)
    mic(page).click()
    problems = []
    try:
        page.get_by_text("couldn't turn that into words").wait_for(timeout=5000)
    except Exception:
        problems.append("no friendly error")
    if box(page) != "keep me":
        problems.append(f"typed text changed: {box(page)!r}")
    browser.close()
    return problems, ""


def check_live(playwright, lang_id, expected_lang):
    """Chrome/Edge: words appear WHILE speaking, in the chosen language, then stop by itself."""
    browser = launch(playwright)
    init = FAKE_LIVE + (f"localStorage.setItem('mm-voice-lang', '{lang_id}');" if lang_id else "")
    page, seen = open_page(browser, init, device=PIXEL)
    problems = []
    if mic(page).get_attribute("data-voice-way") != "live":
        problems.append("expected the live way")
    mic(page).click()
    try:
        page.wait_for_function("document.querySelector('#composer input').value === 'I moved'", timeout=3000)
    except Exception:
        problems.append("words did not appear live (first guess missing)")
    page.wait_for_function(f"document.querySelector('#composer input').value === {SPOKEN!r}", timeout=4000)
    page.screenshot(path=str(OUT / f"live-{lang_id or 'en'}.png"))
    lang = page.evaluate("window.__voice.lang")
    if lang != expected_lang:
        problems.append(f"language {lang!r}, expected {expected_lang!r}")
    try:  # quiet after the last word -> stops after ~3 s
        page.get_by_text("Listening…").wait_for(state="detached", timeout=6000)
    except Exception:
        problems.append("did not stop by itself after 3 s of quiet")
    if seen["chat"] or seen["posts"]:
        problems.append("something was sent by itself")
    browser.close()
    return problems, f"lang {lang}"


def check_hidden_without_any_way(playwright):
    """No built-in recognition and no server speech service: no button at all."""
    browser = launch(playwright)
    page, seen = open_page(browser, NO_LIVE, server=False)
    page.wait_for_timeout(800)
    problems = ["the mic button shows but can't work"] if mic(page).count() else []
    browser.close()
    return problems, ""


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    speech = make_wav("speech.wav", [(1.2, "tone"), (8, "quiet")])
    quiet = make_wav("quiet.wav", [(10, "quiet")])
    failures = 0
    with sync_playwright() as playwright:
        checks = [
            ("record: auto-stop on silence", lambda: check_record_stops_on_silence(playwright, speech)),
            ("record: tap to stop (iPhone)", lambda: check_tap_to_stop_and_keep_typed_text(playwright)),
            ("record: nobody speaks", lambda: check_silence_only(playwright, quiet)),
            ("blocked mic: iPhone steps", lambda: check_blocked(playwright, IPHONE, "iphone", "Website Settings")),
            ("blocked mic: Android steps", lambda: check_blocked(playwright, PIXEL, "android", "Permissions")),
            ("offline", lambda: check_offline(playwright)),
            ("speech service error", lambda: check_server_error(playwright)),
            ("live: English (en-IN)", lambda: check_live(playwright, None, "en-IN")),
            ("live: Hindi (hi-IN)", lambda: check_live(playwright, "hi", "hi-IN")),
            ("live: Kannada (kn-IN)", lambda: check_live(playwright, "kn", "kn-IN")),
            ("no way to listen: no button", lambda: check_hidden_without_any_way(playwright)),
        ]
        for label, run in checks:
            try:
                problems, note = run()
            except Exception as error:
                problems, note = [f"crashed: {str(error).splitlines()[0][:160]}"], ""
            failures += bool(problems)
            print(f"[{'OK  ' if not problems else 'FAIL'}] {label:32} {note}"
                  + ("" if not problems else "  -> " + "; ".join(problems)))
    print(f"\nScreenshots: {OUT}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
