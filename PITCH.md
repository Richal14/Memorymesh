# MemoryMesh: the pitch

**One line:** AI assistants believe the last thing they heard. MemoryMesh is a
memory that decides what to believe, and shows why.

---

## 1. The problem (30 seconds)

> "Imagine telling your assistant you moved to Pune. Next week it reads your old
> CV, which says Mumbai, and now it believes you live in Mumbai. Or a chat
> guesses you eat meat, and it forgets you said you're vegetarian.
>
> Most AI memories keep everything and trust the newest message. They have no
> idea *when* something was true, *who* said it, or what else depends on it."

## 2. The solution (30 seconds)

> "MemoryMesh checks every new fact against what it already knows and makes one
> of five decisions: new, updated, more detail, both true, or ignored, always
> with a reason in plain English.
>
> It never deletes: old facts move to history with dates, so it can answer
> *where did I live in 2025?* And when a fact changes, it warns about the facts
> that depended on it."

## 3. The demo (90 seconds)

Follow [DEMO.md](DEMO.md): Story mode → Compare with a normal memory → Time travel →
Proof. The key moment: **same question, same facts. The normal memory says
Mumbai, MemoryMesh says Pune.**

## 4. The proof (20 seconds)

<!-- benchmark:start -->
Tested on **72 conflict stories**; both memories got exactly the same facts:

| | Stories handled correctly |
|---|---:|
| 🧠 **MemoryMesh** (built-in rules, no AI) | **66 / 72 (92%)** |
| 🗑️ Normal memory (the newest message wins) | 25 / 72 (35%) |

Every category, and the stories MemoryMesh still gets wrong, are in [results.md](results.md).
<!-- benchmark:end -->

> "These numbers come from a test we run, not a slide. And we left in the cases we
> still fail, like pronouns, because that's our honest to-do list."

## 5. Why it's different (20 seconds)

- **Explainable:** every decision has a readable reason and a full history.
- **Works offline, no AI key:** fast, free and predictable. AI is an optional helper.
- **Time-aware and dependency-aware:** it knows *when* facts were true and
  *what breaks* when they change.
- **Private:** each visitor has their own memory; nothing to sign up for.

## 6. What's next (10 seconds)

Pronouns and richer sentences (with the optional AI parser), a plug-in for chat
assistants, and per-user "review" inboxes for knock-on warnings.

---

## Questions judges may ask

| Question | Short answer |
|---|---|
| Why not just use an LLM to decide? | It can (switch on "Let AI help"), but rules are free, instant, offline and explainable. If the AI fails or times out, the rules decide anyway. |
| What happens to replaced facts? | Nothing is deleted. They get an end date and move to history, which is how time travel works. |
| How do you know it's better? | 72 conflict stories, the same facts to both memories, scored by a test (`python -m memorymesh.benchmark`). |
| Where does it fail? | Pronouns ("she"), unusual wording ("turned 31"), some negations. They're in the *hard cases* on purpose. |
| Is my data private? | Each browser gets a random ID and its own memory. No names or emails; Download and Clear are one click. |
| Does it scale? | Each lookup only reads one topic's active facts (indexed), so a decision costs the same at 10 or 10,000 memories. |
