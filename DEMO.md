# MemoryMesh demo script

A 3-minute live demo for judges, plus the checklist and the backup plan.
Everything below works **offline, without an AI key**.

---

## 1. Before you present (10 minutes before)

Run these in PowerShell from the project folder:

```powershell
.\.venv\Scripts\python.exe demo_check.py
```

All lines must say `[OK  ]`. If one says `[FAIL]`, read its message and fix it first.

```powershell
.\.venv\Scripts\python.exe dev.py --open
```

Wait for **`MemoryMesh is READY`**; the browser opens by itself at http://localhost:5173.

Then check by hand:

- [ ] The background network turns slowly. **This laptop asks for less motion**, so by
      default it stands still: open **☰ → Settings → Reduce motion** and switch it
      **off** (the browser remembers it). The animations are the point of the demo.
- [ ] Want the 8-second intro for the judges? Click the **MemoryMesh logo** (or press
      **R**) right before you start. It plays in full even if the laptop asks for less
      motion. Bonus while talking: click empty background to send a ripple of light.
- [ ] Browser zoom is 100% (`Ctrl+0`), full screen (`F11`), notifications off.
- [ ] Laptop is charging, and the projector shows the whole page.
- [ ] A second browser tab has `results.md` open (the backup if anything misbehaves).
- [ ] **Needed for Compare:** menu **☰ → My memory → ↺ Reset to demo → OK**. Your own
      memory now holds the demo story, so Compare has something to answer from.
      Then **☰ → Home** for a clean front page.

---

## 2. The 3-minute demo

| Time | Do this | Say this |
|---|---|---|
| **0:00** | Show the front page (just the box). | "AI assistants forget, or worse, they believe the last thing they heard. MemoryMesh is a memory that never gets confused: every new fact is checked against what it already knows." |
| **0:15** | Menu **☰ → Story mode → ▶ Play the story**. Let it play; don't click anything. | "This is Richal's story, told one fact at a time. Watch the memory decide." |
| **0:25** | *Fact 2: "moved to Pune".* Point at the strikethrough. | "Delhi isn't deleted; it slides into history with its dates. Nothing is ever lost." |
| **0:40** | *Fact 3: "old CV says Mumbai".* | "That's old news arriving late. A normal memory would believe it; MemoryMesh sees the date and ignores it." |
| **0:55** | *Fact 7: "coffee at work".* | "Both are true, so it keeps both, linked." |
| **1:05** | *Fact 9: "a chat guess".* | "A weak guess contradicts something Richal said directly. It's ignored, with the reason." |
| **1:20** | *Fact 15: "Server A gets upgraded".* Point at the amber card. | "Facts depend on each other. The library needed Python 3.11; the server just moved to 3.12, so MemoryMesh warns: *Library X may break*." |
| **1:35** | The summary appears. | "15 facts, every decision explained, nothing deleted." Click **Explore this memory**. |
| **1:45** | Scroll to **🕰️ Time travel** and drag the slider back to 2025. | "It also knows *when* things were true: in 2025, Richal lived in Delhi." |
| **2:00** | Menu **☰ → Compare**. The question is already filled in: press **Ask both**. | "Same facts, same question. A normal memory trusts the last thing it heard, which was that old CV, so it says **Mumbai**. MemoryMesh says **Pune**, and remembers Delhi before that." |
| **2:20** | Scroll down to the two big numbers. | "We didn't just build it, we measured it: the same conflict stories for both memories." *Read the two percentages on screen.* "These numbers come from a test we run, not from a slide." |
| **2:40** | Point at the *Hard cases* bar. | "And we show where it still fails, like pronouns. That's our honest to-do list." |
| **2:50** | Menu **☰ → Home**. | "It works offline, explains every decision, and keeps each visitor's memory private. Thank you!" |

**If you have more time:** on Home, type a real sentence, e.g.
`Hey! I moved to Mumbai last week and I work at Infosys now`: the box glides up
and both facts appear with their cards. Then ask `Where do I live?` in the same box.

---

## 3. If something goes wrong

| Problem | Do this |
|---|---|
| The page is empty or says it can't reach the backend | Look at the PowerShell window. If it closed, run `.\.venv\Scripts\python.exe dev.py --open` again. |
| `Port 8765 is already in use` | MemoryMesh is already running in another window: use that one, or close it and start again. |
| Animations don't move | **☰ → Settings → Reduce motion: off.** |
| The intro is taking too long | **Skip intro ›** (top right) or press **Esc**. |
| Story mode paused by itself | It pauses when you switch windows. Press **▶ Play**. |
| The memory got messy during questions | **☰ → My memory → ↺ Reset to demo** restores the full story in one click. |
| Compare says it knows nothing | Your memory is empty: **☰ → My memory → ↺ Reset to demo**, then ask again. |
| The web app won't start at all | Backup app: `.\.venv\Scripts\python.exe -m streamlit run app.py` and use **▶ Play demo** there. |
| Nothing works (laptop, projector) | Show `results.md` and the `screenshots/` folder. |

---

## 4. Rehearsal log

The full demo was run 3 times end to end before writing this script (see
`CLAUDE.md` → *Bulletproof demo*). Problems found and fixed are listed there.
