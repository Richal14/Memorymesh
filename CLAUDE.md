# MemoryMesh

Conflict-aware long-term memory for AI assistants. Built for the SpectoV SNH'26
hackathon, challenge **SNH-AI-03**.

The owner is a beginner. Keep code simple, explicit and well commented; prefer
plain functions and dataclasses over clever abstractions. Explain changes in
plain language.

## What it does

When a new fact arrives, MemoryMesh compares it with existing memories and
picks exactly one decision (`ADD` is used when there is nothing to compare with):

| Decision   | Meaning                                                      | Example (existing → new)                                   |
|------------|--------------------------------------------------------------|------------------------------------------------------------|
| `ADD`      | Nothing known about this subject + attribute yet.            | (none) → "Lives in Delhi"                                  |
| `REPLACE`  | New fact supersedes the old one. Old one is closed, not deleted. | "Lives in Delhi" → "Moved to Pune in March 2026"        |
| `MODIFY`   | New fact refines or adds detail to the old one.              | "Works at Infosys" → "Works at Infosys as a data analyst" |
| `COEXIST`  | Both can be true at once (different context or scope).       | "Likes tea" → "Drinks coffee at work"                      |
| `REJECT`   | New fact is weaker than what is known (low confidence, unreliable source, duplicate). | "Is vegetarian" (user, 0.95) → "Eats meat" (guess, 0.3) |

Every memory tracks:

- **Validity window**: `valid_from` / `valid_to` (`NULL` = still true). Replaced
  facts get `valid_to` set, so history is never lost.
- **Source**: where it came from (e.g. `user`, `chat_inference`, `document`).
- **Confidence**: `0.0`–`1.0`.
- **Context**: the scope it applies to (e.g. `work`, `home`, `general`).
- **Contradictions**: links between conflicting memories, with the decision and reason.

## Core rule: works with no API key

The rule-based engine is the default and must always work offline. The LLM is
an optional upgrade:

- If `LLM_API_KEY` is empty, or any LLM call fails or times out
  (`LLM_TIMEOUT_SECONDS` = 20), fall back to the rule-based decision. Never
  crash because the LLM is unavailable.
- The UI shows which engine made each decision (`rules` or `llm`).
- Tests must not need network access or an API key.

## Tech stack

- Python 3.14 in a local virtual environment (`.venv/`)
- Streamlit for the UI
- SQLite via the built-in `sqlite3` module (no ORM)
- pytest for tests
- `openai` client pointed at an OpenAI-compatible endpoint (Groq or Gemini)
- `python-dotenv` to load `.env`

## Layout

```
dev.py                  ONE command for everything: `python dev.py` starts the API
                        (port 8765) + the React frontend (5173), npm-installs on first
                        run, stops both on Ctrl+C (taskkill /T on Windows). Pre-flight:
                        packages, free ports; prints "MemoryMesh is READY" only when
                        both answer; `--open` opens the browser
demo_check.py           Pre-flight for presenting: plays the whole demo on a throwaway
                        DB via TestClient, prints [OK  ]/[FAIL] (ASCII) + a checklist
DEMO.md                 The 3-minute demo script, checklist and "if it goes wrong" table
README.md / PITCH.md    For judges. Score tables between <!-- benchmark:start/end -->
                        markers are WRITTEN by the benchmark (never type them)
DEPLOY.md               Step-by-step: GitHub → Neon → Render → Vercel
render.yaml             Render Blueprint for the API (secrets: sync:false, set in dashboard)
web/                    React 19 + Vite 8 + Tailwind 4 + Framer Motion frontend (the
                        main UI). Talks to the API through Vite's /api proxy
  src/App.jsx           Pages (#/memory, #/compare, #/story, #/about; Home = no hash),
                        play(): the step-by-step animation story; Home's send, Story
                        mode, time travel, Clear / Reset to demo
  src/lib/meshBus.js    App → background network events (add / reject / retrieve) + introClock
  src/components/       NeuralMesh (canvas: intro + background), Intro (intro words, Skip),
                        Home (title + box + chips →
                        result), Composer (the box: input, who-said-it <select>, voice,
                        send, example chips), Menu (☰ + PAGES), Pages (Page frame,
                        ComparePage, AboutPage), Reply (ResultCard, AnswerBubble,
                        CompareCard, Thinking), BrainPanel (stats, TimeTravel, topic
                        cards, graph), TopicCard (Now/History/Ignored + all animations),
                        Stats, TimeTravel, DemoBar, FlyingFact, MemoryGraph, StoryBar +
                        StorySummary, HowItWorks, MemoryToolbar, Results, WakingUp
  src/lib/api.js        Every fetch to the backend; withRetry (≈90 s for a sleeping server)
  vercel.json           Vercel: build settings + /api/* rewrite to the Render API
  src/lib/look.js       Neon colours + plain-English captions
api.py                  FastAPI backend: create_app(db_path) + module-level `app`.
                        POST /chat, POST /facts, GET /topics (?as_of=), GET /timeline,
                        POST /ask, POST /compare, GET /benchmark, GET /stats, GET /graph,
                        GET/POST /transcribe (voice → text, never stored),
                        GET /demo, POST /demo/next, GET /reviews, GET /export,
                        POST /reset; ?space=main|demo; X-Visitor-Id header
app.py                  Streamlit UI (kept as a backup front end; works on its own).
                        One column, no tabs/sidebar: numbers, ▶ demo,
                        1. Tell me something, result card, 2. Your memories (topic
                        cards), 3. Ask; graph / decision log / settings in expanders
memorymesh/
  parser.py             Sentence -> Parsed(subject, attribute, value, context, valid_from,
                        depends_on) via ordered regex PATTERNS; extract_facts() for whole
                        chat messages; optional parse_with_llm() fallback
  phrasing.py           Plain-English wording: topic titles, sentences, result cards,
                        timelines, reject reasons, Graphviz DOT. Read-only
  ask.py                answer(conn, question, name): keyword/subject matching over
                        active memories; optional LLM fallback; based_on_line()
  dependencies.py       Dependency relationships: link() when a fact that relies on a
                        topic is saved; on_topic_changed() after REPLACE/MODIFY flags
                        dependents "needs review" with a plain warning
  temporal.py           question_period() ("in 2025", "last year"…) and
                        believed_during()/believed_on(): what was true when
  service.py            What the API does, as plain functions returning dicts:
                        build_fact, remember, topic_view/topic_story, all_topics,
                        ask_question, stats, graph. Orchestrates; decides nothing
  models.py             Dataclasses: Fact (input), Memory, Decision, Conflict, AddResult;
                        decision and status constants
  rules.py              decide(fact, active_memories) -> Decision. Pure, no database
  db.py                 All SQL: connect(), insert/find/close memories, log conflicts,
                        history(), list_topics(), clear_all() (reset button only).
                        A postgresql:// location → pg.PgConnection
  pg.py                 PostgreSQL (online) connection that behaves like sqlite3's
  ratelimit.py          RateLimiter (per visitor address, per minute) + client_address
  notes.py              Notes (sentences no pattern fits): is_filler, note_subject, note_parts
  engine.py             add_fact(conn, fact): look up, decide, save, log in one transaction
  voice.py              transcribe(audio, type, lang): Whisper (Cloudflare or Groq) for
                        the mic's "record" way; VoiceError = friendly message; no storage
  llm.py                Optional LLM engine: decide() asks an OpenAI-compatible API,
                        validates the JSON reply strictly, raises LLMError on any problem
  config.py             Reads settings from environment / .env (read on each call)
  naive.py              NaiveMemory: the append-only baseline (newest told wins);
                        last_told() for Compare mode
  scenarios.py          72 benchmark stories in 10 categories, with expected answers
  benchmark.py          Runs both memories on the stories; writes results.md and
                        benchmark_results.json (python -m memorymesh.benchmark)
  demo.py               DEMO_FACTS: 15 facts that trigger every decision type;
                        DEMO_CAPTIONS: one Story mode caption per fact
tests/
  conftest.py           Autouse fixture blanks LLM_API_KEY so no test hits a real API
  test_rules.py         Decision logic, one test per decision type plus edge cases
  test_engine.py        add_fact() end to end against an in-memory database
  test_llm.py           LLM reply parsing (FakeClient) and engine fallback to rules
  test_demo.py          Demo facts still produce their expected decisions (rules engine)
  test_parser.py        Sentences -> expected subject/attribute/value/context/date
  test_phrasing.py      Wording, card colours for the whole demo, no jargon on screen
  test_ask.py           Questions -> answers and "based on" lines; LLM fallback
  test_app.py           Streamlit AppTest: sentence flow, cards, ask, step-by-step demo,
                        erase, AI switch + fallback
  test_api.py           FastAPI TestClient: every endpoint, bad input (422), spaces,
                        demo stepping, reset, AI fallback, dependencies, reviews
  test_dependencies.py  Links, warnings, resolving, one open review per fact
  test_temporal.py      Question periods and "believed on" for any day
  test_visitors.py      Private memories: isolation, clear, ids, upgrading old databases
  test_benchmark.py     ≥60 stories, results.md + README/PITCH scores match a fresh run
  test_ratelimit.py     Limiter, 429s, separate addresses, input size limits, /health
  test_notes.py         Note words/opposites, note decisions, note subjects, filler, chat offline
  test_ai_reader.py     extract_with_llm with a FakeClient: several facts, grounding, broken
                        replies, chat AI → patterns → note, no AI call without a key
  test_voice.py         /transcribe with fake Cloudflare/Groq: formats, languages, limits,
                        no key (503), friendly errors, nothing stored
  test_pg.py            pg helpers; REAL PostgreSQL tests run only if
                        MEMORYMESH_TEST_DATABASE_URL is set (random visitor, cleaned up)
pytest.ini              Lets tests import memorymesh from the project root
.claude/launch.json     Starts the app for Claude's browser preview (port 8501)
screenshots/            Screenshots of the app (for README / pitch)
results.md              Benchmark report (GENERATED; never edit numbers by hand)
benchmark_results.json  Benchmark scores the test compares against
```

### Private memory per visitor (`db.py` owner column)

- Every table has `owner`. `db.Connection` (a `sqlite3.Connection` subclass) carries
  `conn.owner`; EVERY query in `db.py` filters/inserts by it. Default owner is
  `db.LOCAL_OWNER` = "local" (Streamlit, tests, curl without a header).
- Old databases are upgraded in `connect()`: missing `owner` columns are added with
  default "local", so existing memories stay yours. Owner indexes are created after.
- API: the `X-Visitor-Id` header (8–64 letters/digits/"-", else 400) → `visitor_id()`
  dependency `VISITOR`. `memory(space, visitor)` takes the lock, sets `conn.owner`,
  and resets it to "local" afterwards. The demo space is per visitor too.
- By-id updates (`close_memory`, `resolve_review`, `get_memory`) also check owner, so
  guessing another visitor's id does nothing.
- `clear_all()` deletes only this owner's rows; id counters reset only when the whole
  database is empty.
- Frontend: `lib/api.js` `visitorId()` makes a random ID once (localStorage
  `mm-visitor`, in-memory fallback) and sends it on every request.
  `MemoryToolbar` shows "🔒 Private to this browser", ⬇ Download (`GET /export`,
  saved as `memorymesh-YYYY-MM-DD.json`, no visitor ID inside) and 🗑 Clear (confirms).
- Tests that open two connections to one FILE must commit writes (`with conn:`),
  or the second connection gets "database is locked". The API shares one connection.

### Minimal UI (redesign, replaces the Phase C split screen)

- Theme (index.css `@theme` + look.js `NEON`, same names): `ink` #000 background,
  `panel` #050B14 cards (`.glass`, border rgba(30,200,224,.15)), `sea` #1EC8E0, `teal`
  #0E7C8C, `glow` #AAF5FF, text `head` #E1FAFF / `muted` #8FB8C4. Decision colours by
  MEANING: `fresh` (new/updated = sea), `both` (kept both = light cyan), `bad` (ignored
  #FF5C7A), `known` (grey), `review` (amber). Glows are soft (`glow()` ≈60% strength).
  Never use raw `text-white`: `text-head` / `text-muted`.
- Home (front page) shows ONLY: ☰ menu icon, "MemoryMesh" (`.title-glow`), one line,
  the `Composer` box, 3 example chips and the small "↻ Replay intro" pill (bottom
  right, `.replay-pill` soft pulse every 4.5 s; icon only on phones). No stats, tabs,
  compare or benchmark there. Settings (Reduce motion, Replay intro) are in the ☰ menu.
- Replaying the intro, five ways: the logo (`.logo-button`: brighter glow + "↻ Replay"
  tooltip on hover/focus), the pill, the R key (ignored while typing in a field, with
  Ctrl/Alt/⌘, during the intro or Story mode), ☰ → Replay intro, About → Replay.
  A replay is asked for, so it plays in FULL motion even when reduce motion is on
  (`introForced`; kept 1.5 s after the end so the shrink still animates).
- After the very first intro in a browser: "Tip: click the logo to replay" under the
  title for 4 s (localStorage `mm-replay-tip`, then never again).
- Home only (`interactive`): dots within 140 px of the cursor ease away (max 26 px) and
  drift back; a pointerdown on EMPTY background (not a button, link, field, label,
  form, nav, [role], .glass or .composer) → a ring + a wave of pulses spreading 4
  link-steps by BFS from the nearest dot. Taps do the same. Listeners are passive, so
  typing, scrolling and clicking are never delayed. Not in reduce motion.
- Hidden browser pane / background tab = 0 animation frames: test motion in a visible
  tab (the preview pane must be shown).
- Send → `POST /chat` (`service.chat`): statements go through `extract_facts` and are
  remembered in order; the LAST question is answered. App keeps ONE `turn` (the last
  message + reply; not saved). Home: title exits, the box (one `motion.div layout`)
  glides to the top and stays (`sticky top-14`, under the menu icon), then
  ResultCard(s), the touched topics' TopicCards (from `topics`, so `play()` animates
  them: strikethrough → fly from the box → land), or an AnswerBubble with "📎 Based
  on…", plus "🤔" lines. "Home" in the menu while home → empty front page again.
- Intro: autoplays on EVERY page load that lands on Home (`introNeeded`: no hash);
  page changes never reload, deep links (#/compare…) skip it. ONE canvas
  (`NeuralMesh`) draws both the intro and the background, so the ball really shrinks
  into the background. Timeline in `INTRO` (NeuralMesh.jsx): black → 100 dots drift in →
  proximity links (closer = brighter) → glide onto a Fibonacci sphere (back = smaller,
  dimmer) → pulses from 6.5 s → `OUTRO` 1.2 s shrink. `Intro.jsx` = the HTML title,
  tagline and "Skip intro" (Esc too); it reads `introClock.t` (meshBus) so words and
  drawing stay in sync and both pause with the tab. App is `inert` + invisible during
  the intro, then fades in; focus goes to the box. Replays: see "Replaying the intro".
- Reduce motion → the GENTLE timeline (NeuralMesh.jsx `GENTLE`, 5 s): dots fade in ON
  the ball (no gliding), slow turn (0.03 rad/s), 3 soft pulses, title 2.4 s. It still
  autoplays (owner's choice). A replay the visitor asks for plays the full version.
- Every device (tools/device_check.py checks it): 60 dots under 640 px wide, 50 if
  the black first 0.5 s averages < 33 fps (`checkSpeed`), DPR ≤ 2, redraw on resize +
  `orientationchange` (+300 ms), `viewport-fit=cover` + `.safe-top-right` /
  `.safe-bottom-right` / `.safe-bottom` (notch, home bar), `.intro-title` /
  `.intro-tagline` sizes by clamp(vw, vh). Skip button ≥ 44 px. `.replay-pill` hides
  under 500 px height (landscape phones). `.source-select` = own arrow (Safari).
- Never a blank screen: no 2D canvas, or an error while drawing → `onCannotDraw` ends
  the intro; Intro.jsx also ends itself after its length + 4 s (safety timer).
- While the intro plays, `api.health()` wakes the free Render server; the memory
  itself starts loading at once too, so the box is ready when the intro ends.
- tools/device_check.py (Playwright, dev-only: pip install playwright; playwright
  install chromium webkit): iPhone 13 (+landscape), iPad, Pixel 7, laptop × motion
  on/off; screenshots at 1 s, 4 s, end in screenshots/devices/ (not in git); checks
  Skip ≥ 44 px, intro ends by itself, box visible, no overflow, no page errors, a
  no-canvas browser, and a phone rotated mid-intro. WebKit on Windows renders on the
  CPU, so its intros run slower (~13 s) than on real iPhones.
- `?intro=3` freezes the intro at 3 s (for screenshots). Canvas: `pointer-events-none`,
  DPR ≤ 2, rAF stopped while `document.hidden`. Measured 60 fps in the preview.
- The mesh is part of the product (lib/meshBus.js): `play()` calls `meshAdd` (a new dot
  flies in from the box and links up; cap 170 dots, then a dot just flashes),
  `meshReject` (red sparks), or `meshRetrieve` toward the known fact's chip (repeat);
  `sendMessage` calls `meshRetrieve` toward `#answer` (pulses route along the links
  by BFS to the dot nearest the answer, then a short beam). The result cards and
  topic captions say the same thing in words. Background pulses are rare and faint;
  `thinking` adds many. Dev only: `mmMesh.meshAdd({x,y})` in the console.
- Reduce motion = the ☰ menu switch if used (localStorage `mm-motion`: reduce/full),
  else the device setting. Reduced: the gentle intro, then a still background (the
  loop stops once nothing moves, `idle()`; `redraw()` draws changes); events add dots
  without animation.
  NOTE: this development laptop has Windows "reduce motion" ON, so by default you
  see the still version; use the switch (or `localStorage mm-motion=full`) to test motion.
- Menu pages: My memory (BrainPanel + toolbar), Compare ("Ask both" box → `/compare`
  on the main memory, then `Results`), Story mode (▶ Play / Step through; last demo
  fact as a ResultCard; BrainPanel of the demo space; StoryBar; summary), About.
  Leaving the Story page by ANY route (menu or Back) runs `exitStory()` (effect on
  `page`), else Home would write into the demo memory (found while testing).
- Time travel: `TimeTravel` slider over `GET /timeline` (first true day → today, with
  dots on change days, ◀ ▶ jump between them, debounced 140 ms). `GET /topics?as_of=`
  → `service.topics_as_of`: hides facts not yet true and rejected ones, recomputes
  Now/History for that day, drops "needs review" (about today), past-tense story.
  Stats and the graph stay "today" (a note says so).
- The fly-in is skipped when either end is hidden (`offsetParent` null), e.g. Story
  mode has no box.
- BrainPanel needs `min-w-0`: otherwise the 640px graph widens the page and phones
  zoom out (it happened: 681px page on a 375px phone).
- Voice (`VoiceButton.jsx` + `lib/voice.js`): tap to start, tap to stop; also stops
  after 3 s of silence (`SILENCE_MS`) or 30 s (`MAX_MS`). Red pulsing mic, a 5-bar wave
  from the loudness, "Listening…". Text goes INTO the box (after what was typed),
  never sent by itself. Two ways: "live" = built-in recognition, only where reliable
  (`liveIsReliable`: real Chrome/Edge, not iOS/Brave/Opera/Samsung), lang from ☰ →
  "🎤 I speak" (en-IN / hi-IN / kn-IN, localStorage `mm-voice-lang`), words appear
  while speaking; Android uses continuous=false (it repeats words otherwise).
  "record" = MediaRecorder (iOS/Safari: audio/mp4; Chrome webm; Firefox ogg) →
  `POST /transcribe?lang=` (raw audio body) → `voice.py` → Whisper large-v3-turbo on
  Cloudflare Workers AI (`CLOUDFLARE_ACCOUNT_ID` + `CLOUDFLARE_API_TOKEN`, JSON with
  base64 audio, reply in `result.text`; used first, free daily) or Groq
  (`GROQ_API_KEY`). Render only. `/health` `voice` shows the service + a scrubbed
  `last_error`. (Groq's sign-up page failed for the owner, hence Cloudflare.) Never stored; silence is
  never uploaded. AudioContext is made INSIDE the tap (iOS). If the analyser hears
  exact zeros for 1.5 s it's distrusted (some phones), then only tap / 30 s stop.
  No Groq key → Safari/iOS fall back to their built-in recognition; no way at all →
  no button. A live "network" error switches to "record" (`liveBroken`).
  Friendly messages: blocked mic with iPhone / Android / computer steps, no speech,
  offline, server error. `tools/voice_check.py` (Playwright, fake mic WAVs, faked
  /transcribe) checks all of it; Playwright's WebKit on Windows has no MediaRecorder
  and its Firefox is blocked by Windows here, so those were checked by feature only.
- Accessibility: skip link to the box, the reply area is `aria-live=polite`, typed
  answers give screen readers the full text once (`sr-only`), "Who said this?" is a
  labelled native <select>, menu: `aria-expanded`, Esc closes, focus goes to the first
  item, slider has `aria-valuetext`, visible `:focus-visible` ring everywhere.

### Benchmark and Compare mode (Phase D)

- Baseline (`naive.py`): append-only, "the last fact told wins". Ignores source,
  dates, context and dependencies. Fair on purpose: it gets ordinary updates and
  repeats right (100% in those categories).
- `benchmark.py` parses each story's sentences ONCE (shared parser) and gives the
  same facts to both memories; MemoryMesh runs rules-only in `:memory:`. Checks:
  `now` (optionally per context), `on` (a past day), `review` (dependencies).
  Sentences nobody understands are dropped for both and listed.
- "hard" category = realistic known limits (pronouns, "turned 31", "has 32 GB RAM",
  "don't like … anymore", "in the morning"). MemoryMesh fails them today; they are
  kept so the score shows limits too. Current real run: MemoryMesh 66/72, naive 25/72.
- NEVER type benchmark numbers anywhere. After changing rules, parser or stories,
  run `python -m memorymesh.benchmark`; `tests/test_benchmark.py` fails if
  results.md / benchmark_results.json don't match a fresh run.
- API: `GET /benchmark` runs it for real on first request (≈0.1 s) and caches it;
  `POST /compare` answers a question from the visitor's memory twice: MemoryMesh,
  and `naive.last_told()` over every stored memory (incl. rejected). `/chat` returns
  `question` so the UI can compare it. `ask.understand_question()` is shared.
- UI: menu → Compare: "Ask both" → side-by-side `CompareCard` (red if the answers
  differ), then `Results`: two big numbers, bar pairs per category, all stories expandable.
  Bars animate from ONE `useInView` on the chart: a 0-width bar can't be "seen"
  by itself, so per-bar `whileInView` left some bars empty.

### Bulletproof demo (Phase E)

- Demo = 15 facts (`demo.py`); the last three are Server A / Library X, so Story mode
  ends on a dependency warning. Summary counts "knock-on warning(s)".
- `POST /demo/load` (`service.load_demo`): "↺ Reset to demo" in `MemoryToolbar`
  replaces ONLY this visitor's main memory with the full demo story (rules only).
- Pins: exact versions in `requirements.txt` and `web/package.json` (no `^`).
- `api.withRetry()`: the page retries while the backend starts ("⏳ Starting up…")
  instead of showing "Can't reach backend". 5xx counts as "not up yet" too.
- Rehearsals (3 full runs: desktop, Reset/typing/second start, phone + Motion off).
  Findings fixed:
  1. Page opened before the API was up → stuck error. Fixed with `withRetry`.
  2. Summary covered the last fact's warning after ~1 s → `LAST_FACT_MS` (4 s) wait.
  3. Stats "Ignored 3" vs summary "2 ignored + 1 duplicate" → hint says "incl. repeats".
  4. Cyan "both true" link dangled in narrow cards on wide screens (2 card columns):
     the Now row now uses a container query (`@container` + `@sm:`), not `sm:`.
  5. Phone: after a reply the chat panel's header vanished and a gap appeared under
     the input. `sr-only` copies (position:absolute) escaped the scrolling log and the
     browser scrolled the `overflow-hidden` panel. Log is now `relative`.
- Starting `dev.py` twice prints a friendly "Port 8765 is already in use" and exits.

### Online (Phase F): Vercel + Render + Neon

- Vercel serves `web/` and rewrites `/api/*` to `https://memorymesh-api-rllx.onrender.com`
  (`web/vercel.json`), so the browser stays same-origin: no CORS changes needed.
  If Render gives a different address, update BOTH rewrites.
- Render runs `uvicorn api:app` (`render.yaml`, Python 3.14.3, region singapore).
  `DATABASE_URL` / `LLM_API_KEY` are set in Render's dashboard only.
- `config.db_path()`: `DATABASE_URL` wins over `MEMORYMESH_DB_PATH`. `db.connect()`
  sends postgresql:// addresses to `pg.PgConnection`, one schema per space
  (`mm_main`, `mm_demo`; tests use `mm_test`). It mimics sqlite3: `?` → `%s`,
  INSERT gets `RETURNING id` (lastrowid), rows by name/index/dict, `with conn:` =
  transaction (nested = savepoint), autocommit outside it. CITEXT replaces
  COLLATE NOCASE; DOUBLE PRECISION replaces REAL (PG's REAL rounds 0.9).
- Neon drops idle connections: `PgConnection` reconnects and retries once, but
  only OUTSIDE a transaction. "-pooler." is stripped from the address (a pooler
  would mix up `SET search_path` between clients).
- `clear_all` resets ids with `ALTER SEQUENCE … RESTART` on PostgreSQL.
- `tests/conftest.py` deletes `DATABASE_URL`, so tests never touch the online DB.
- Rate limits (`ratelimit.py`, middleware in `create_app`): per address
  (first X-Forwarded-For entry), POST 60/min, everything 600/min, 429 + Retry-After
  + friendly `detail`. `create_app(..., writes_per_minute=, reads_per_minute=)`
  for tests. Inputs: message ≤ 2000 chars, sentence/question ≤ 500 (422).
- `GET /health` never touches the database: Render polls it, and that would keep
  Neon awake (using its free compute hours).
- Frontend: `WakingUp` replaces the old "Starting up" banner (online text +
  seconds + bar). `withRetry` shows it after 2.5 s even if the request just hangs,
  and retries for ~90 s. Online only, an open page pings `/health` every 10 min so
  Render (sleeps after 15 min) stays awake. `import.meta.env.DEV` picks texts.
- `app.py` (Streamlit) stays SQLite-only (its demo uses a demo.db file).

### Dependencies (`dependencies.py`, step 5 of `engine.add_fact`)

- A dependency points at a TOPIC (subject + attribute), not one memory, because the
  topic's current memory changes. `expected_value` NULL = any change matters.
- Sentences: "X needs V on S" → relies on (S, runs, V); "X needs V" / "X only works
  in V" → finds the topic holding V; "X depends on where I live"; "X depends on S's A".
- After REPLACE/MODIFY: dependents whose expectation broke get a review + warning
  (one open review per fact; older ones resolved). Back to a compatible value →
  reviews resolved. A replaced fact's own reviews are resolved. Never deleted.
- `compatible()`: same value, or more detail (MODIFY). `change_word()` says
  upgrade/downgrade for version numbers.
- Surfaced as: `AddResult.warnings`, `/facts` `warnings`, topic line `needs_review`/
  `review`/`depends_on`, graph links `kind="dependency"` (dashed; amber if `broken`),
  `GET /reviews`, `POST /reviews/{id}/resolve`, and the warning inside `/ask` answers.

### Reading ANY sentence (chat: `service.read_sentence`)

- Order, per statement sentence: (1) the built-in patterns `extract_facts` (instant),
  (2) for each part they can't read, the AI `parser.extract_with_llm` (only with a key
  and `use_llm`; HARD deadline `config.AI_READ_SECONDS` = 5 via `llm.ask(seconds=)`,
  a thread + future, because the client timeout only limits each wait for data and
  free models took 10–165 s; `max_retries=0`), (3) otherwise the part
  becomes a NOTE (attribute `note`, value = the words as typed, subject from
  `notes.note_subject`). Filler ("hi", "lol what", "thanks") is never stored; the
  "nothing to remember" line is shown only if the message stored and asked nothing.
- "Never store blindly" (AI): JSON `{"facts": [...]}`, max 8; every value AND subject
  must be `grounded` (all their words appear in the sentence; plural ≈ singular), "I"
  → the speaker's name, attribute must be snake_case, bad dates dropped. Nothing
  trustworthy left → ParseError → the patterns try. AI never decides conflicts here.
- Notes go through the engine like facts: `rules.decide_note` → same words = duplicate
  REJECT; opposite (`opposite`: one negated, or a pair from `OPPOSITES` like good/bad)
  = contradiction settled by `settle_contradiction` (outdated / weaker → REJECT, else
  REPLACE); more words = MODIFY; fewer = REJECT; otherwise COEXIST.
- `description` (what someone is like) is multi-valued: "kind" and "a doctor" coexist.
- Chat results carry `understood_by` (ai / rules / note) and `read_by` (words shown on
  the card). `phrasing.note_card` words note decisions. The old "I couldn't turn this
  into a fact" never reaches the UI (a test checks). `/facts` (single sentence, used
  by Streamlit) is unchanged: unknown sentences still get a 422 there.
- The benchmark uses only the patterns, so its numbers are unaffected.

### The speaker is "you" (`models.SPEAKER` = "You")

- "I/my" are stored under the subject "You" (`service.default_name()`; the env
  MEMORYMESH_USER_NAME overrides; tests/conftest.py sets it to "Richal" because the older
  tests were written about Richal; tests/test_speaker.py removes it). The demo / Story
  mode is still explicitly about Richal (demo.py).
- `phrasing.speak()` words it: "You live in Pune", "Where you live", "Your diet",
  "Where your brother lives" (`second_person()` verbs). Only the first mention changes.
- "My name is Asha" → (You, name, Asha). `service.known_name()`; the API sets
  `phrasing.SPEAKER_NAME` (a ContextVar) per request in `memory()`, and `remember()` sets
  it right after a name fact, so later cards say "Asha lives in Pune". `ask.find_subject`
  maps "Asha" in a question to "You". Each visitor has their own name.
- `parser.looks_valid` lets "You"/"Your …" through the pronoun guard.
- Other people are filed under THEM: "my sister …" → "Your sister" (patterns, AI and
  notes alike); "my friend Ravi …" → "Ravi" (`resolve_subject`). The AI often answers
  "your sister" / "You's sister": `parser.ai_subject` accepts that when "my sister" was
  typed (it used to fail the grounding check → a note under "you"). Notes use
  `notes.RELATIONS`. "Where does my sister work?" → `ask.find_subject` maps "my X".
  Job patterns: "got a job at", "started working at", "got hired by" → works_at.

### Speed (live site)

- Measured: AI reading 9–38 s per message (OpenRouter free models, even 165 s), the rest
  0.4 s. Fixes: patterns first, AI only for unread parts, 5 s hard deadline, and the AI
  runs on Cloudflare Workers AI when CLOUDFLARE_ACCOUNT_ID + CLOUDFLARE_API_TOKEN are set
  (`config.llm_service()`: OpenAI-compatible `/ai/v1`, model
  `@cf/meta/llama-3.3-70b-instruct-fp8-fast`, `CLOUDFLARE_LLM_MODEL` overrides,
  `LLM_USE_CLOUDFLARE=false` keeps LLM_API_KEY's service). `Thinking` shows
  "Checking with AI…" after 0.9 s.

### First-time visitors (`Explainer.jsx`)

- Under the chips on the empty Home: "What is this? (20 sec)" (dialog: 4 points, Esc/✕/
  backdrop close, "Try it in 3 steps") and "Show me in 3 steps". The guide (`GUIDE`):
  I live in Delhi → I moved to Pune → Where do I live?; the chips show only the current
  step's sentence; `GuideBar` under the box; a successful send advances; ✕ stops.

### Parser safety (`parser.py`)

- Refuse instead of guessing: `looks_valid()` rejects broken subjects ("hey, so I",
  "I don't") and values holding a second clause ("Pune and I work at TCS").
- `clean()` strips chat openers (hey, so, btw…) and filler (now, anymore…), and
  turns "have been working" into "working".
- Relative dates ("last week", "3 months ago") use `today` (tests pass a fixed day).
- Negations ("I don't drink coffee") raise `NegationError` with a friendly message:
  memory stores what IS true.
- `extract_facts(message)` splits sentences, then "…and I…" (only before a new
  subject), and falls back to the whole sentence if a split part fails.

### Questions (`ask.py`)

- The time ("in 2025") and context ("at work") are removed from the question BEFORE
  keyword matching, so "at work" isn't read as a job question.
- Context: exact context first, else "general" facts (they apply everywhere).
- Time: `temporal.believed_during()`; past tense when the period is over; "During
  2026 it changed: …" when a fact ended inside the period. Rejected facts never count.

### LLM engine (`llm.py`, wired in `engine.choose_decision`)

- Used only when a key is set and `use_llm` is true ("Let AI help" in Settings; default on).
  Also reads chat sentences FIRST (see "Reading ANY sentence") and is the fallback for
  answering questions.
  Never asked for `ADD` (nothing to compare), which saves API calls.
- `parse_reply` rejects: no/broken JSON, unknown action, `ADD`, a
  `related_memory_id` that wasn't in the prompt, empty reason, and `REPLACE`
  with an older fact (would break the timeline).
- Any exception from the LLM → rules decide, and the reason gets
  "(LLM unavailable, used rules: ...)". Decisions record `engine` = `llm` or `rules`.
- Tests fake the client (`FakeClient`) or monkeypatch `llm.decide`; the one
  "real client" test points at closed local port `127.0.0.1:9`.

### Web frontend notes (`web/`)

- Animation stages (see the top of `TopicCard.jsx`): `leaving` (REPLACE/MODIFY:
  strikethrough before anything moves) → `arriving` (new data shown, incoming chip
  hidden while `FlyingFact` flies from the input) → `landed` (pop / snap + cyan link /
  pulse + bar grows / shake) → `settled` (rejected chip slides into the Ignored pile).
- Chips use `layoutId="mem-<id>"` so the same fact animates between Now, History and
  Ignored. The API's topic `lines` carry `id`, `related_id`, `duplicate`,
  `confirmations` for exactly this.
- Colours: green = new/updated, cyan = kept both (backend "blue"), red = ignored,
  grey = already known. Duplicates are hidden from the Ignored pile and shown as
  "confirmed N×" on the original.
- Reduce motion: menu switch, else the device setting (see Minimal UI). `<html data-motion>`
  drives the CSS animations, `MotionConfig` drives Framer. `fly()` always has a 1.6 s
  timeout so it can't hang.
- CSS keyframes are prefixed `mm-`: Tailwind's own `spin` keyframes rotate the
  element, and a name clash once made the whole input box spin.
- Effects must use braces: `useEffect(() => { el.scrollIntoView() })`. New browsers
  return a Promise from scrollIntoView, which React treats as a broken clean-up.
- Check it builds: `cd web; npm run build`. Node lives in `C:\Program Files\nodejs`
  (may be missing from an old terminal's PATH; dev.py finds it anyway).
- `.claude/launch.json` "memorymesh-web" runs dev.py against `data/preview/` so
  previews never touch the real memory.
- Story mode (`App.jsx`, "Story mode" section): resets the demo space, then a loop
  shows `next_caption` from `GET /demo` for `CAPTION_MS`, calls `/demo/next`,
  runs `play(result, 'demo')`, waits `BETWEEN_MS`. Pause/Play/Next/Exit work through
  refs (`storyPlaying`, `storyRunning`, `storyCancelled`, `skipWait`) so the loop
  sees them at once. It auto-pauses when the page is hidden. The summary counts
  come from the demo memory (rejected lines split into ignored vs `duplicate`).
- Captions live in `memorymesh/demo.py` `DEMO_CAPTIONS`, one per `DEMO_FACTS` entry
  (`tests/test_demo.py` checks they line up).
- `afterPaint()` races requestAnimationFrame against 150 ms: hidden tabs draw no
  frames, and an un-raced wait froze Story mode.

### API notes (`api.py`)

- Module names used in conversation map to files: memory_store = `db.py`,
  conflict_engine = `engine.py` + `rules.py`, fact_parser = `parser.py`,
  retrieval = `ask.py`.
- Spaces: `main` (default) and `demo` (`demo.db` next to the main DB). `/demo/next`
  always writes to `demo`, always with the rules, and works out its step from the
  number of demo memories (no extra state). `/reset?space=demo` restarts it.
- `source` is one of me / colleague / website / unknown (same mapping as the app).
  Unparseable sentences return 422 with a friendly `detail`.
- One SQLite connection per space, guarded by a `threading.Lock`, because FastAPI
  runs sync endpoints on several threads.
- CORS allows only `localhost` / `127.0.0.1` origins (any port), so other websites
  can't read or erase memory. Online, the website reaches the API through Vercel's
  rewrite (same origin), so CORS stays this strict. No login: privacy comes from
  the random visitor ID.
- Tests use `create_app(str(tmp_path / "test.db"))`; importing `api` doesn't open a DB.
- Windows PowerShell 5.1's `Invoke-RestMethod` shows the UTF-8 replies garbled
  (`â¨`); the API is fine — check in a browser or with `curl.exe`.

### UI notes (`app.py`)

- Goal: a non-technical person understands it in 10 seconds. Never show raw
  attribute names (`lives_in`), action codes or rule jargon. All wording comes
  from `phrasing.py`; `tests/test_phrasing.py` checks for jargon.
- Colours: green = new/updated, blue = kept both, red = ignored, grey = already known.
- "Who said this?" maps to (source, default confidence): Me → user 0.9,
  A colleague → colleague 0.8, A website → website 0.7, Unknown → unknown 0.5.
  Non-`user` sources get `DEFAULT_TRUST` in the rules.
- Advanced fields override what the parser understood; all three of
  About/Topic/Value filled in skips parsing entirely.
- ▶ Play demo uses a SEPARATE database (`demo.db` next to the main one), so it
  never touches real memories. Facts are added one at a time with "Next fact ▶".
- User text inside HTML goes through `e()` (html.escape, quote=False).
- Buttons use `on_click` callbacks so data changes happen before the page
  redraws (counters stay accurate).
- The DB connection is cached per path with `@st.cache_resource`. After changing
  a `memorymesh/` module, restart the app: Streamlit may keep the old module loaded.
- If you change `DEMO_FACTS` or the rules, update `EXPECTED` in `tests/test_demo.py`
  and the colour list in `tests/test_phrasing.py`.

Update this section when the structure changes.

## How the rules decide (`rules.py`)

Facts are structured as subject + attribute + value (`Richal`, `lives_in`,
`Pune`). Only ACTIVE memories with the same subject and attribute are compared.
First matching rule wins:

1. None found → `ADD`
2. Same value in the same context (ignoring case/punctuation) → `REJECT` (duplicate)
3. Only other contexts found → `COEXIST`
4. New value keeps all old words and adds more (no negation) → `MODIFY`;
   the reverse (vaguer) → `REJECT`
5. Attribute is in `MULTI_VALUED_ATTRIBUTES` (likes, skills...) → `COEXIST`
6. Real contradiction: new fact dated earlier → `REJECT` (outdated); evidence
   (`confidence × SOURCE_TRUST`) weaker by more than `REJECT_MARGIN` → `REJECT`;
   otherwise → `REPLACE`

What each decision does to storage (`engine.py`):

- `REPLACE`: old memory → `superseded`, `valid_to` = new fact's `valid_from`.
- `MODIFY`: old memory → `superseded`, `valid_to` stays `NULL` (still true, just less detailed).
- `REJECT`: new fact is stored with status `rejected`; old memory untouched.
- Every decision except `ADD` is logged in `conflicts`.

## Data model (SQLite)

- Every table also has `owner` (the visitor; "local" by default).
- `memories`: `id`, `subject`, `attribute`, `value`, `text`, `context`, `source`,
  `confidence`, `valid_from`, `valid_to`, `created_at`, `status`
  (`active` / `superseded` / `rejected`)
- `conflicts`: `id`, `new_memory_id`, `existing_memory_id`, `decision`,
  `reason`, `engine`, `created_at`
- `dependencies`: `id`, `memory_id` (the fact that relies), `on_subject`,
  `on_attribute`, `expected_value` (NULL = any change), `created_at`
- `reviews`: `id`, `memory_id`, `caused_by_id`, `reason`, `created_at`,
  `resolved_at` (NULL = open), `resolution`

New tables are created with `CREATE TABLE IF NOT EXISTS`, so old databases
upgrade themselves on start.

Store dates as ISO-8601 text (`2026-11-27T10:00:00`). Always use `?`
placeholders in SQL, never string formatting.

## Commands (PowerShell, from the project root)

```powershell
.\.venv\Scripts\Activate.ps1                 # activate the virtual environment
python -m pip install -r requirements.txt    # install dependencies
python dev.py                                # start EVERYTHING; open http://localhost:5173
python dev.py --open                         # same, and open the browser when READY
python demo_check.py                         # pre-flight check before presenting
uvicorn api:app --reload                     # API only; try it at http://127.0.0.1:8000/docs
streamlit run app.py                         # start the (backup) app at http://localhost:8501
python -m pytest                             # run all tests
Copy-Item .env.example .env                  # create local settings (optional)
```

If activation is blocked, run once:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Conventions

- Comment the *why*, and add a short docstring to every function.
- Never delete memories; close them with `valid_to` and a status so history is
  auditable. The only exception is the explicit "Reset database" button (`db.clear_all`).
- Every decision stores a human-readable `reason`.
- Add or update a test whenever decision logic changes.
- Never commit `.env`, API keys or `.db` files.
