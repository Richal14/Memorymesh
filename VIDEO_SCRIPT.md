# MemoryMesh — demo video script

Under 4 minutes, 1920x1080. Recorded on the live site
(https://memorymesh-five.vercel.app) with an empty, fresh browser memory.

How to read this file:

- Each `##` heading is one scene. The word in backticks is the scene's id
  (the recording script uses it).
- **On screen** = what happens in the browser. **Caption** = the small sea-blue box.
  **Voice** = the narration (the voiceover reads exactly this).
- `{memorymesh}`, `{naive}` and `{stories}` are filled in from
  `benchmark_results.json` when the video is built, so the scores are always the
  real ones (never typed by hand).
- Want to record your own voice? Use `demo_video_silent.mp4` and read the Voice
  lines; each scene is long enough for them at a calm pace.

---

## 1. Intro · `intro`

**On screen:** The site opens and the intro animation plays: dots drift in, link up and
form a glowing ball.
**Caption:** (none, just the animation)
**Voice:** AI assistants remember things, but they don't notice when things change.
MemoryMesh is a memory that notices.

## 2. The problem · `problem`

**On screen:** The empty front page. A card explains what a normal memory does with the
Chennai and Pune example.
**Caption:** The problem: normal AI memory keeps every fact and never notices a change
**Voice:** Here's the problem. I say: I live in Chennai. Later: I moved to Pune. A normal memory
keeps both, and may still say Chennai. And if someone wrongly says I live in Mumbai, it believes
that too.

## 3. A new fact · `chennai`

**On screen:** Type "I live in Chennai since 2022" and send. A green "New" card appears.
**Caption:** Step 1 · Nothing known yet → New memory added
**Voice:** Let's try it live, with an empty memory. I type: I live in Chennai, since 2022. Nothing is
known yet, so MemoryMesh adds a new memory.

## 4. Things change · `pune`

**On screen:** Type "I moved to Pune in March 2026" and send. The card says "Updated";
Chennai is struck through and moves to History.
**Caption:** Step 2 · Newer fact → Updated. Chennai moves to history, never deleted
**Voice:** Now: I moved to Pune in March 2026. Same topic, newer fact. MemoryMesh updates it, and
Chennai moves to history. Nothing is deleted.

## 5. A rumour · `mumbai`

**On screen:** Change "Who said this?" to Unknown. Type "I live in Mumbai" and send.
A red "Ignored" card explains why.
**Caption:** Step 3 · Unknown source contradicts you → Ignored, with the reason
**Voice:** Now someone unknown says: I live in Mumbai. That contradicts what I told it myself, and it
comes from a weaker source. So it is ignored, with the reason.

## 6. Ask · `ask`

**On screen:** Change "Who said this?" back to Me. Ask "Where do I live?". The answer
says Pune, and shows what it is based on.
**Caption:** Step 4 · Ask → answered from what is true now, with its source
**Voice:** Where do I live? Pune, with Chennai as the past, and the memory the answer is based on.
The rumour is not used.

## 7. Knock-on effects · `server`

**On screen:** Three messages: "Server A runs Python 3.10 since 2024",
"Library X needs Python 3.10 on Server A", "Server A migrated to Python 3.12".
The last one shows a ⚠️ warning about Library X.
(Say "migrated", not "moved": "moved to" is read as a place, like "moved to Pune".)
**Caption:** Facts depend on each other → a change raises a warning
**Voice:** It works for systems too. Server A runs Python 3.10. Library X needs Python 3.10 on
Server A. Then Server A is upgraded to Python 3.12. MemoryMesh updates the server, and warns that
Library X may break.

## 8. Memory graph · `graph`

**On screen:** Menu → My memory. Scroll to the memory graph.
**Caption:** My memory: every topic, and how the facts are linked
**Voice:** The My memory page shows every topic. The graph shows how the facts are linked, including
Library X's dependency on Server A.

## 9. Time travel · `timetravel`

**On screen:** The time travel slider goes back to the first day, then steps forward
change by change to today.
**Caption:** Time travel: what was true on any day
**Voice:** Time travel shows what was true on any day. In 2022, I lived in Chennai. Step through
each change to today: Pune, and Python 3.12.

## 10. Compare · `compare`

**On screen:** Menu → Compare. Ask both memories "Where do I live?". MemoryMesh says Pune;
the normal memory says Mumbai.
**Caption:** Same question, two memories
**Voice:** Compare asks both memories the same question. MemoryMesh says Pune. A normal memory,
where the last thing told always wins, says Mumbai. It believed the rumour.

## 11. The benchmark · `benchmark`

**On screen:** Scroll down to the results: two big numbers and a bar per category.
**Caption:** Benchmark: MemoryMesh {memorymesh}/{stories} · normal memory {naive}/{stories}
**Voice:** On {stories} test stories, MemoryMesh got {memorymesh} right; the normal memory got
{naive}. The few it misses, like pronouns, are honest known limits.

## 12. Ending · `ending`

**On screen:** End card: MemoryMesh, who it is for, the live link and the GitHub link.
**Caption:** (the end card)
**Voice:** It's for any AI that must keep facts up to date: personal assistants, support bots,
health and study helpers, and teams tracking their systems. It works offline, and uses AI when
it is available. Try it live, or see the code on GitHub. Thank you.

---

Links shown on the end card:

- Live: https://memorymesh-five.vercel.app
- Code: https://github.com/Richal14/Memorymesh
