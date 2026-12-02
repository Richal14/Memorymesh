# MemoryMesh: the pitch

**One line:** AI assistants believe the last thing they heard. MemoryMesh is a
memory that decides what to believe, and shows why.

---

## 1. The problem

AI assistants now remember things about us: where we live, what we eat, what our
systems run. But most of them keep everything and **trust the newest message**.
They don't know *when* something was true, *who* said it, or *what else depends on it*.

## 2. A normal memory fails

> You tell your assistant: "I moved to Pune in March 2026."
> Later it reads your old CV: "Lived in Mumbai."
> Ask it where you live, and it says **Mumbai**.

The same thing happens when a guess from a chat ("eats meat") overwrites what you
said yourself ("I'm vegetarian"), or when a server is upgraded and nobody notices
that a library depended on the old version.

## 3. MemoryMesh fixes it

Every new fact is checked against what is already known, and gets **one decision,
with a reason in plain English**:

| Decision | Example |
|---|---|
| 🔄 Updated | "moved to Pune" replaces Delhi; Delhi moves to history with its dates |
| ✏️ More detail | "data analyst at Infosys" refines "works at Infosys" |
| 🤝 Both true | tea at home and coffee at work |
| 🚫 Ignored | the old CV (outdated) and the chat guess (weaker source) |
| 💤 Already known | a repeat confirms the fact and makes it more certain |

And it goes further:

- **It never deletes.** Old facts keep their dates, so it can answer "where did I live in 2025?"
- **Knock-on warnings.** When Server A moves to Python 3.12, Library X (which needs 3.11) is flagged.
- **Context.** "What do I drink at work?" and "…at home?" get different, correct answers.
- **Provenance and confidence** on every fact: who said it, and how sure it is.
- **Any sentence.** An AI (Gemini or Groq, free) reads free-form text; every fact it
  finds must use your own words, and still goes through the same decision rules.
  Without internet, built-in patterns and "notes" take over.
- **Private.** Each browser has its own memory; no sign-up.

## 4. The proof: real benchmark numbers

<!-- benchmark:start -->
Tested on **72 conflict stories**; both memories got exactly the same facts:

| | Stories handled correctly |
|---|---:|
| 🧠 **MemoryMesh** (built-in rules, no AI) | **66 / 72 (92%)** |
| 🗑️ Normal memory (the newest message wins) | 25 / 72 (35%) |

Every category, and the stories MemoryMesh still gets wrong, are in [results.md](results.md).
<!-- benchmark:end -->

These numbers are produced by `python -m memorymesh.benchmark` and checked by a
test; nobody types them in. We kept the cases MemoryMesh still fails (pronouns,
unusual wording) in the score on purpose: that's our to-do list.

## 5. Who can use it

- **AI assistant builders:** a drop-in memory layer behind a simple API, so their
  assistant stops contradicting itself.
- **Customer support and CRM tools:** customer details change (address, plan, contact);
  keep the latest, keep the history, and know which source to trust.
- **Health and care notes:** allergies and diets where a wrong guess is dangerous;
  weaker sources never overwrite what the patient said.
- **DevOps teams:** "this service needs Python 3.11 on Server A"; get warned when
  an upgrade breaks a dependency.
- **Anyone:** a personal memory that explains itself, works offline and stays private.

---

## Questions judges may ask

| Question | Short answer |
|---|---|
| Why not just let an LLM decide everything? | It can help (reading sentences, judging hard conflicts), but the rules are free, instant, offline and explainable. If the AI fails, the rules decide. |
| What happens to replaced facts? | Nothing is deleted. They get an end date and move to history; that's how time travel works. |
| How do you know it's better? | The same conflict stories go to both memories, scored by code anyone can run. |
| Where does it fail? | Pronouns ("she"), some unusual wording, some negations. They're in the score on purpose. |
| Can the AI make things up? | Every fact it returns must use words you typed; anything invented is thrown away. |
| Is my data private? | Each browser gets a random ID and its own memory. No names or emails; Download and Clear are one click. |
