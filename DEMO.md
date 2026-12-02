# MemoryMesh demo script

A 3-minute live demo for judges, the checklist before it, and what to do if
something goes wrong. Everything works **offline, without an AI key**; with a
key, the AI also reads free-form sentences.

---

## 1. Pre-demo checklist (10 minutes before)

**Running it on your laptop**

```powershell
.\.venv\Scripts\python.exe demo_check.py
```

All lines must say `[OK  ]`. Then start the app:

```powershell
.\.venv\Scripts\python.exe dev.py --open
```

Wait for **`MemoryMesh is READY`**; the browser opens by itself.

**Running it online (the public link)**

- [ ] **Server awake:** open the link **2 minutes before** you present. If you see
      "😴 Waking up the server…", wait until the box appears (up to a minute).
      Type `hi` once to be sure it answers.

**In the app (both ways)**

- [ ] **Reduce motion OFF:** ☰ (top right) → Settings → **Reduce motion** switched
      off. This laptop asks for less motion, so without this the animations stand still.
- [ ] **Reset to demo:** ☰ → **My memory** → **↺ Reset to demo** → OK. Compare needs it.
      Then ☰ → **Home**.
- [ ] **AI (optional):** with the key in `.env` (or in Render's settings online), the
      cards say "🤖 Read by AI". Without internet they say "⚙️ Read by the built-in
      patterns" or "📝 Kept as a note", and everything still works.
- [ ] Browser zoom 100% (`Ctrl+0`), full screen (`F11`), notifications off, charger in.
- [ ] Backup tab open with `results.md` and the `screenshots/` folder.

---

## 2. The 3-minute demo

| Time | Do this | Say this |
|---|---|---|
| **0:00** | Click the **MemoryMesh** logo (or press **R**). The intro plays. | "AI assistants remember things about you, but most of them believe the last thing they heard. Watch what happens to a memory that doesn't." |
| **0:15** | ☰ → **Story mode** → **▶ Play the story**. Press **⏭ Next** on facts you don't talk about. | "This is Richal's story, one fact at a time. For each one, MemoryMesh makes one decision and explains it." |
| **0:25** | *Fact 2, "I moved to Pune in March 2026".* Point at the crossed-out Delhi. | "Delhi isn't deleted. It moves to history with its dates. Nothing is ever lost." |
| **0:35** | *Fact 3, the old CV says Mumbai.* | "Old news arriving late. A normal memory would believe it; MemoryMesh checks the date and ignores it, with the reason." |
| **0:45** | *Fact 7, coffee at work.* | "Tea at home and coffee at work are both true, so it keeps both, linked." |
| **0:55** | *Fact 9, a guess from a chat.* | "A weak guess contradicts something Richal said directly. The source isn't trusted enough, so it's ignored." |
| **1:10** | *Fact 15, Server A upgraded.* Point at the amber card. | "Facts depend on each other. Library X needed Python 3.11; the server just moved to 3.12, so MemoryMesh warns: Library X may break." |
| **1:25** | The summary appears → **Explore this memory**. Drag the **🕰️ Time travel** slider back to 2025. | "It knows *when* things were true. In 2025, Richal lived in Delhi." |
| **1:45** | ☰ → **Compare** → **Ask both**. | "Same facts, same question. The normal memory says **Mumbai**, the old CV. MemoryMesh says **Pune**, and that it was Delhi before." |
| **2:05** | Scroll to the two big numbers and the bars. | "We measured it on the same conflict stories for both memories." *Read the two percentages on screen.* "These come from a test we run, not a slide. The last row is the cases we still get wrong, like pronouns: our honest to-do list." |
| **2:25** | ☰ → **Home**. Type `Riya is kind and lives in Pune`, press Enter. | "It also takes normal sentences. One sentence, two facts, each with a reason." **No internet / no key?** Type `Riya is kind` instead (it's kept as a note), so the next step still shows the contradiction. |
| **2:40** | Type `Riya is not kind`, press Enter. | "And it catches a contradiction, in plain English." |
| **2:50** | Click on empty background (a ripple of light). | "Works offline, explains every decision, keeps history, and every visitor's memory is private. Thank you!" |

**Extra if there's time:** ask `Where did Richal live in 2025?` on Home; open
☰ → My memory and point at "from you · 100% sure" (where each fact came from and
how sure it is) and at the memory graph.

---

## 3. If something goes wrong

| Problem | Do this |
|---|---|
| "😴 Waking up the server…" (online) | Normal after 15 quiet minutes. Wait up to a minute. |
| The page says it can't reach the backend (laptop) | Look at the PowerShell window. If it closed, run `.\.venv\Scripts\python.exe dev.py --open` again. |
| `Port 8765 is already in use` | MemoryMesh is already running in another window: use that one. |
| Animations don't move | ☰ → Settings → **Reduce motion: off**. |
| The intro is taking too long | **Skip intro ›** (top right) or **Esc**. |
| Story mode paused by itself | It pauses when you switch windows. Press **▶ Play**. |
| Compare says it doesn't know | ☰ → My memory → **↺ Reset to demo**, then ask again. |
| The memory got messy | ☰ → My memory → **↺ Reset to demo**: the whole story back in one click. |
| No internet / the AI is slow | Nothing to do: it falls back to the built-in patterns by itself. |
| Nothing works (laptop, projector) | Show `results.md` and the `screenshots/` folder. |
