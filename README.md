# 🧠 MemoryMesh

**AI memory that never gets confused.**
Built for SpectoV SNH'26, challenge **SNH-AI-03** (conflict-aware long-term memory).

**▶ Live demo: [memorymesh-five.vercel.app](https://memorymesh-five.vercel.app)** · works on phones · no sign-up
(free hosting: the first visit after a quiet spell can take up to a minute to wake the server)

![The intro: a sea-blue neural network forms a sphere](screenshots/intro-7s.jpg)

![MemoryMesh: one box in front of the network](screenshots/main-desktop.jpg)

![After a fact: what changed, and the topic's story](screenshots/redesign-2-after-a-fact.jpg)

## The problem, in 10 seconds

AI assistants remember things about you. Most simply **keep the newest message**:
an old CV that says "lives in Mumbai" overwrites "moved to Pune last month", and
a random guess overwrites what you said yourself. The memory gets confused, and
nobody can see why.

## What MemoryMesh does

Every new fact is compared with what it already knows, and it picks **one
decision, with a reason you can read**:

| Decision | When | Example (known → new) |
|---|---|---|
| ✅ **New** | Nothing known yet | (none) → "Lives in Delhi" |
| 🔄 **Updated** | The new fact replaces the old one (old one kept in history) | "Lives in Delhi" → "Moved to Pune in March 2026" |
| ➕ **More detail** | The new fact refines the old one | "Works at Infosys" → "Works at Infosys as a data analyst" |
| 🔗 **Both true** | Different context, or several values | "Likes tea at home" → "Drinks coffee at work" |
| 🚫 **Ignored** | Weaker source, older news, or a repeat | "Is vegetarian" (you) → "Eats meat" (a guess) |

It also:

- **Never deletes.** Replaced facts move to history with their dates.
- **Time travel:** "Where did I live in 2025?" gets the answer for 2025.
- **Knock-on warnings:** "Library X needs Python 3.11 on Server A". When Server A is
  upgraded, Library X is flagged *needs review*.
- **Private per visitor:** each browser gets its own memory (no sign-up).
- **Works offline, no AI key.** Built-in rules decide; an AI model (Groq / Gemini)
  is an optional helper with automatic fallback.

## Proof: does it really work?

<!-- benchmark:start -->
Tested on **72 conflict stories**; both memories got exactly the same facts:

| | Stories handled correctly |
|---|---:|
| 🧠 **MemoryMesh** (built-in rules, no AI) | **66 / 72 (92%)** |
| 🗑️ Normal memory (the newest message wins) | 25 / 72 (35%) |

Every category, and the stories MemoryMesh still gets wrong, are in [results.md](results.md).
<!-- benchmark:end -->

These numbers are written by `python -m memorymesh.benchmark`, never by hand,
and a test fails if they go out of date. The last category, *hard cases*,
contains things MemoryMesh can't do yet (like "she" or "I turned 31"), kept on
purpose so the score shows the limits too.

## Try it on your laptop

Needs Python 3.14 and Node.js. In PowerShell, from this folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe dev.py --open
```

The browser opens at http://localhost:5173. Type something in the box, or open the
menu (☰, top right) → **Story mode** for the guided demo.
Run the tests with `.\.venv\Scripts\python.exe -m pytest`.

## How it works

```
"Hey! I moved to Pune last week"         (chat message)
        │  parser.py        sentence → facts: (Richal, lives_in, Pune, since 2026-11-…)
        ▼
  engine.py ── rules.py     compare with active facts on the same topic → ONE decision + reason
        │                   (optional: llm.py asks an AI; any problem → rules decide)
        ▼
  db.py                     save: new fact, old one closed (valid_to), decision logged
        │  dependencies.py  facts that relied on this topic → "needs review"
        ▼
  ask.py / temporal.py      answer questions, for today or any past day
```

| Part | Technology |
|---|---|
| Website | React 19, Vite, Tailwind CSS 4, Framer Motion (`web/`) |
| API | Python 3.14, FastAPI (`api.py`) |
| Memory logic | Plain Python, no AI needed (`memorymesh/`) |
| Storage | SQLite on a laptop; PostgreSQL (Neon) online |
| Tests | pytest: rules, parser, API, privacy, time travel, benchmark, rate limits |

Online it runs on Vercel (website) + Render (API) + Neon (database); see
[DEPLOY.md](DEPLOY.md). The API is rate-limited per visitor, and secrets live
only in the host's settings.

## More

- [DEMO.md](DEMO.md): the 3-minute demo script and checklist
- [PITCH.md](PITCH.md): the pitch
- [results.md](results.md): the full benchmark
- `CLAUDE.md`: detailed notes on every part of the code
