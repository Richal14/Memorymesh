"""High-level actions used by the web API: one function per thing a user does.

Each function takes a database connection, uses the existing building blocks
(parser, engine, ask, phrasing) and returns plain dicts and lists, which the
API sends back as JSON. Nothing here decides conflicts itself; that is still
the engine's job.
"""

import logging
import os
import re
from dataclasses import replace
from datetime import date

from memorymesh import ask, db, dependencies, naive, notes, phrasing, temporal
from memorymesh.engine import add_fact, now_iso
from memorymesh.models import ACTIVE, REJECT, REJECTED, SPEAKER, SUPERSEDED, Fact, Memory
from memorymesh.parser import (
    Parsed, ParseError, clean, extract_facts, extract_with_llm, parse_sentence, parse_with_llm,
)
from memorymesh.rules import day, normalize

log = logging.getLogger("memorymesh")

# The last reason the AI reader was skipped, for GET /health, so the owner can
# see what an AI service rejects without reading server logs. Never holds the
# key (it is scrubbed) or anything a visitor typed.
LAST_AI_ERROR: dict = {}


def remember_ai_error(error: Exception) -> None:
    """Keep a short, key-free description of the last AI reader failure."""
    from memorymesh import config  # read now: settings can change while running

    def scrub(text) -> str:
        text = str(text or "")
        key = config.llm_api_key()
        return text.replace(key, "[key hidden]") if key else text

    response = getattr(error, "response", None)
    LAST_AI_ERROR.clear()
    LAST_AI_ERROR.update({
        "at": now_iso(),
        "type": type(error).__name__,
        "message": scrub(error)[:300],
        "http_status": getattr(response, "status_code", None),
        "reply": scrub(getattr(response, "text", ""))[:500],
    })

# "Who said this?" choices -> (source stored in memory, default confidence).
# Same mapping as the Streamlit app.
WHO_SAID = {
    "me": ("user", 0.9),
    "colleague": ("colleague", 0.8),
    "website": ("website", 0.7),
    "unknown": ("unknown", 0.5),
}

NOT_UNDERSTOOD = (
    "Sorry, I didn't understand that. Try a simple sentence like “I live in Pune” "
    "or “Server A's Python version is 3.12”, or send subject, attribute and value."
)

STATUS_COLOUR = {ACTIVE: "green", SUPERSEDED: "grey", REJECTED: "red"}


def default_name() -> str:
    """Who "I" means: "You" (shown as "you"), unless MEMORYMESH_USER_NAME says otherwise.

    Visitors are never given someone else's name. If they tell us theirs
    ("My name is Asha"), cards use it from then on (see known_name).
    """
    return os.getenv("MEMORYMESH_USER_NAME", "").strip() or SPEAKER


def known_name(conn) -> str | None:
    """The visitor's own name, if they told us ("My name is Asha"); else None."""
    for memory in reversed(db.history(conn, SPEAKER, "name")):
        if memory.status == ACTIVE:
            return memory.value
    return None


def use_known_name(conn):
    """Word this request's cards with the visitor's name, if they gave one.

    Returns a token for phrasing.SPEAKER_NAME.reset(); the API calls it at the
    start of every request (each request has its own copy of the setting).
    """
    return phrasing.SPEAKER_NAME.set(known_name(conn))


# ---------------------------------------------------------------------------
# Turning a sentence into a Fact
# ---------------------------------------------------------------------------
def build_fact(
    sentence: str,
    who: str = "me",
    name: str | None = None,
    use_llm: bool = False,
    subject: str | None = None,
    attribute: str | None = None,
    value: str | None = None,
    context: str | None = None,
    confidence: float | None = None,
    valid_from: str | None = None,
) -> Fact:
    """Understand a sentence (plus optional overrides) and build a Fact.

    Raises ParseError with a friendly message if the sentence isn't understood,
    or ValueError if the resulting fact is incomplete.
    """
    name = (name or "").strip() or default_name()
    sentence = (sentence or "").strip()
    source, default_confidence = WHO_SAID[who]
    subject, attribute, value = (x.strip() if x else "" for x in (subject, attribute, value))

    if subject and attribute and value:
        parsed = Parsed(subject, attribute, value)          # overrides win
    elif not sentence:
        raise ParseError("Please send a sentence, e.g. “I live in Pune”.")
    else:
        try:
            parsed = parse_sentence(sentence, name)
        except ParseError as error:
            if error.friendly:
                raise  # e.g. "I can only remember what's true…": already plain English
            parsed = None
            if use_llm:
                try:
                    parsed = parse_with_llm(sentence, name)
                except Exception:
                    parsed = None  # the AI couldn't help either
        if parsed is None:
            raise ParseError(NOT_UNDERSTOOD)
        parsed = replace(
            parsed,
            subject=subject or parsed.subject,
            attribute=attribute or parsed.attribute,
            value=value or parsed.value,
        )

    return Fact(
        subject=parsed.subject,
        attribute=parsed.attribute,
        value=parsed.value,
        text=sentence,
        context=(context or "").strip() or parsed.context,
        source=source,
        confidence=default_confidence if confidence is None else confidence,
        valid_from=valid_from or parsed.valid_from,
        depends_on=parsed.depends_on,  # "Library X needs Python 3.11 on Server A"
    )


# ---------------------------------------------------------------------------
# Remembering a fact
# ---------------------------------------------------------------------------
def remember(conn, fact: Fact, use_llm: bool = False) -> dict:
    """Send a fact through the engine; return the decision, card and updated topic."""
    result = add_fact(conn, fact, use_llm=use_llm)
    decision = result.decision
    memory = db.get_memory(conn, result.memory_id)
    related = db.get_memory(conn, decision.related_memory_id) if decision.related_memory_id else None
    card = phrasing.result_card(decision.action, memory, related, decision.reason, decision.engine)
    if memory.subject == SPEAKER and memory.attribute == "name" and memory.status == ACTIVE:
        # "My name is Asha": from the NEXT card on, say "Asha" instead of "you".
        phrasing.SPEAKER_NAME.set(memory.value)
    return {
        "decision": {
            "action": decision.action,
            "related_memory_id": decision.related_memory_id,
            "engine": decision.engine,
            "reason": decision.reason,
            "llm_fallback": "LLM unavailable" in decision.reason,
        },
        "card": vars(card),
        "memory": memory_dict(memory),
        "topic": topic_view(conn, memory.subject, memory.attribute),
        # Dependency warnings: other facts that may now be wrong because of this one.
        "warnings": [
            {"memory_id": notice.memory_id, "message": notice.message}
            for notice in result.warnings
        ],
    }


def memory_dict(memory: Memory) -> dict:
    """A memory as a dict, plus a friendly "who said it"."""
    data = vars(memory).copy()
    data["who"] = phrasing.who(memory.source)
    return data


# ---------------------------------------------------------------------------
# Topics as short stories
# ---------------------------------------------------------------------------
def topic_view(conn, subject: str, attribute: str, memories=None, conflicts=None) -> dict:
    """One topic: friendly title, timeline lines (oldest first) and a short story."""
    memories = memories if memories is not None else db.list_memories(conn)
    conflicts = conflicts if conflicts is not None else db.list_conflicts(conn)
    history = db.history(conn, subject, attribute)
    conflicts_by_new_id = {c.new_memory_id: c for c in conflicts}
    memories_by_id = {m.id: m for m in memories}
    lines = phrasing.timeline(history, conflicts_by_new_id, memories_by_id)

    # How often each memory was confirmed by a duplicate (the frontend grows
    # that memory's confidence bar when this goes up).
    confirmations = {}
    for c in conflicts:
        new, old = memories_by_id.get(c.new_memory_id), memories_by_id.get(c.existing_memory_id)
        if new and old and c.decision == REJECT and phrasing.is_duplicate(new, old):
            confirmations[old.id] = confirmations.get(old.id, 0) + 1

    # Dependencies: what each memory relies on, and open "needs review" flags.
    reviews = dependencies.open_reviews_by_memory(conn)
    relies_on = {}
    for dependency in db.list_dependencies(conn):
        relies_on[dependency.memory_id] = dependencies.topic_phrase(
            dependency.on_subject, dependency.on_attribute)

    line_dicts = []
    for memory, line in zip(history, lines):  # timeline() gives one line per memory
        conflict = conflicts_by_new_id.get(memory.id)
        related = memories_by_id.get(conflict.existing_memory_id) if conflict else None
        line_dicts.append({
            **vars(line),
            "id": memory.id,
            "confidence": memory.confidence,
            "who": phrasing.who(memory.source),
            "related_id": related.id if related else None,
            "duplicate": bool(related and memory.status == REJECTED
                              and phrasing.is_duplicate(memory, related)),
            "confirmations": confirmations.get(memory.id, 0),
            "depends_on": relies_on.get(memory.id),     # e.g. "what Server A runs"
            "needs_review": memory.id in reviews,
            "review": reviews.get(memory.id),           # the warning, in plain English
        })

    return {
        "subject": history[0].subject if history else subject,
        "attribute": attribute,
        "title": phrasing.topic_title(subject, attribute),
        "story": topic_story(history, lines),
        "current": [line.value for line in lines if line.state == "current"],
        "lines": line_dicts,
    }


def topic_story(history: list[Memory], lines: list[phrasing.Line]) -> str:
    """Tell a topic as a few plain sentences, current facts first.

    Example: "Richal lives in Pune (since Mar 2026). Earlier: Delhi (Jan 2024 –
    Mar 2026). Ignored: Mumbai (older than what I know (since Mar 2026))."
    """
    # timeline() makes exactly one line per memory, in the same order.
    pairs = list(zip(history, lines))
    current = [f"{phrasing.sentence(m)} ({line.note})." for m, line in pairs if line.state == "current"]
    earlier = [f"{line.value} ({line.note})" for _, line in pairs if line.state == "old"]
    ignored = [f"{line.value} ({line.note.removeprefix('ignored: ')})"
               for _, line in pairs if line.state == "rejected"]

    parts = current or ["Nothing is currently believed about this."]
    if earlier:
        parts.append("Earlier: " + "; ".join(earlier) + ".")
    if ignored:
        parts.append("Ignored: " + "; ".join(ignored) + ".")
    return " ".join(parts)


def all_topics(conn) -> list[dict]:
    """Every topic as a story, most recently changed first."""
    memories = db.list_memories(conn)
    conflicts = db.list_conflicts(conn)
    return [
        topic_view(conn, subject, attribute, memories, conflicts)
        for subject, attribute in phrasing.topics_newest_first(memories)
    ]


# ---------------------------------------------------------------------------
# Asking, counting, graphing
# ---------------------------------------------------------------------------
def ask_question(conn, question: str, name: str | None = None, use_llm: bool = False) -> dict:
    """Answer a question from memory and say what the answer was based on."""
    answer = ask.answer(conn, question, (name or "").strip() or default_name(), use_llm=use_llm)
    return {
        "answer": answer.text,
        "engine": answer.engine,
        "based_on_text": ask.based_on_line(answer),
        "based_on": [
            {
                "memory_id": m.id,
                "value": m.value,
                "who": phrasing.who(m.source),
                "since": phrasing.friendly_date(m.valid_from),
            }
            for m in answer.based_on
        ],
    }


def stats(conn) -> dict:
    """The four headline numbers, in plain words."""
    memories = db.list_memories(conn)
    count = {status: sum(1 for m in memories if m.status == status)
             for status in (ACTIVE, SUPERSEDED, REJECTED)}
    return {
        "remembered": count[ACTIVE],
        "updated": count[SUPERSEDED],
        "ignored": count[REJECTED],
        "decisions": len(db.list_conflicts(conn)),
        "topics": len(phrasing.topics_newest_first(memories)),
    }


def graph(conn) -> dict:
    """Nodes (one per memory) and links (one per decision), ready for a chart library."""
    memories = db.list_memories(conn)
    conflicts = db.list_conflicts(conn)
    nodes = [
        {
            "id": m.id,
            "label": m.value + phrasing.context_phrase(m.context),
            "topic": phrasing.topic_title(m.subject, m.attribute),
            "status": m.status,
            "colour": STATUS_COLOUR[m.status],
        }
        for m in reversed(memories)  # oldest first reads naturally
    ]
    links = [
        {
            "source": c.new_memory_id,
            "target": c.existing_memory_id,
            "action": c.decision,
            "label": phrasing.ACTION_VERBS.get(c.decision, ""),
            "kind": "decision",
            "broken": False,
        }
        for c in reversed(conflicts)
    ]
    # Dependency links (drawn dashed): from a fact to the CURRENT memory of the
    # topic it relies on. "broken" = that fact needs a review.
    reviews = dependencies.open_reviews_by_memory(conn)
    by_id = {m.id: m for m in memories}
    for dependency in db.list_dependencies(conn):
        dependent = by_id.get(dependency.memory_id)
        current = db.find_active(conn, dependency.on_subject, dependency.on_attribute)
        if dependent is None or dependent.status != ACTIVE or not current:
            continue
        target = max(current, key=lambda m: (m.valid_from, m.id))
        links.append({
            "source": dependent.id,
            "target": target.id,
            "action": "DEPENDS",
            "label": "needs review" if dependent.id in reviews else "relies on",
            "kind": "dependency",
            "broken": dependent.id in reviews,
        })
    return {"nodes": nodes, "links": links}


def open_reviews(conn) -> list[dict]:
    """Facts that need a review because something they rely on changed."""
    by_id = {m.id: m for m in db.list_memories(conn)}
    return [
        {
            "id": review.id,
            "memory_id": review.memory_id,
            "fact": phrasing.sentence(by_id[review.memory_id]),
            "reason": review.reason,
            "created_at": review.created_at,
        }
        for review in db.list_reviews(conn, open_only=True)
        if review.memory_id in by_id
    ]


def export(conn) -> dict:
    """Everything in one memory, for "Download my memory".

    Readable first (summary + topic stories), then every raw record, so the
    file is useful to a person AND complete. History is included: replaced
    and ignored facts, every decision and its reason.
    """
    topics = all_topics(conn)
    return {
        "app": "MemoryMesh",
        "format_version": 1,
        "exported_at": now_iso(),
        "summary": stats(conn),
        "stories": [{"title": t["title"], "story": t["story"]} for t in topics],
        "memories": [memory_dict(m) for m in reversed(db.list_memories(conn))],
        "decisions": [vars(c) for c in reversed(db.list_conflicts(conn))],
        "dependencies": [vars(d) for d in db.list_dependencies(conn)],
        "reviews": [vars(r) for r in reversed(db.list_reviews(conn))],
    }


# ---------------------------------------------------------------------------
# Chat: one message can hold several facts AND a question
# ---------------------------------------------------------------------------
# A sentence that asks something: ends with "?" or starts like a question.
QUESTION = re.compile(
    r"\?\s*$|^\s*(?:who|what|where|when|why|how|which|whose|does|do|did|is|are|was|were|"
    r"can|could|will|would|should|tell me|show me|list)\b",
    re.I,
)


def is_question(sentence: str) -> bool:
    """True for "Where do I live?" or "tell me about Server A"."""
    return bool(QUESTION.search(sentence))


def fact_from_parsed(parsed: Parsed, text: str, who: str = "me") -> Fact:
    """Turn what the parser understood into a Fact, with who said it."""
    source, confidence = WHO_SAID[who]
    return Fact(
        subject=parsed.subject, attribute=parsed.attribute, value=parsed.value, text=text,
        context=parsed.context, source=source, confidence=confidence,
        valid_from=parsed.valid_from, depends_on=parsed.depends_on,
    )


# How a piece of a message was understood, for the result card.
READ_BY = {
    "ai": "Read by AI",
    "rules": "Read by the built-in patterns",
    "note": "Kept as a note: no fact pattern fitted",
}
FILLER_REASON = "Nothing to remember here (a greeting or filler), so I didn't store it."


def read_with_ai(text: str, name: str) -> list | None:
    """Ask the AI to read one sentence part; None when it can't (slow, unsure, off)."""
    try:
        return [(fact, clean(text), "ai") for fact in extract_with_llm(text, name)]
    except Exception as error:
        # AI unavailable, too slow (config.AI_READ_SECONDS), unsure, or its answer
        # failed the checks: a note is kept instead. Say why in the server log
        # (Render → Logs). Only the kind of error: never the sentence or key.
        log.warning("AI reader not used: %s: %s", type(error).__name__, str(error)[:200])
        remember_ai_error(error)
        return None


def read_sentence(sentence: str, name: str, use_llm: bool) -> tuple[list, list]:
    """Understand one sentence, never storing blindly. Three tries, in order:

    1. the built-in patterns: instant and offline, for the sentences they know
    2. the AI (only with a key), for the parts the patterns couldn't read: any
       sentence -> checked facts (parser.extract_with_llm), within a few seconds
    3. a note: the words as typed, compared with older notes (notes.py)
    The patterns go first because they answer in milliseconds; the AI took
    10-40 s on the free online models. Greetings and filler are skipped.
    Returns ([(Parsed, text, how)], [skipped]).
    """
    found = extract_facts(sentence, name)
    understood = [(fact, text, "rules") for fact, text in zip(found.facts, found.texts)]
    skipped = []
    for text, _reason in found.not_understood:
        if notes.is_filler(text):
            skipped.append({"text": text, "reason": FILLER_REASON})
            continue
        read = read_with_ai(text, name) if use_llm else None
        if read:
            understood.extend(read)
        else:
            understood.append((Parsed(*notes.note_parts(text, name)), text, "note"))
    if not understood and not skipped:
        # Only chat openers ("hi", "hey", "so"): the patterns dropped them entirely.
        skipped.append({"text": sentence.strip(), "reason": FILLER_REASON})
    return understood, skipped


def chat(conn, message: str, who: str = "me", name: str | None = None,
         use_llm: bool = False) -> dict:
    """Handle one chat message: remember everything in it, answer any question.

    "Riya is kind and lives in Pune. Where does Riya live?"
      -> the facts are remembered (in order), then the question is answered.
    Every fact or note goes through the conflict engine, and every result says
    how it was understood (`understood_by`: ai, rules or note).
    """
    name = (name or "").strip() or default_name()
    message = (message or "").strip()
    if not message:
        raise ParseError("Please type something, e.g. “I live in Pune”.")

    # Questions and statements are handled separately, sentence by sentence.
    sentences = [s for s in re.split(r"(?<=[.!?;])\s+|\n+", message) if s.strip()]
    questions = [s for s in sentences if is_question(s)]

    results, skipped = [], []
    for sentence in (s for s in sentences if not is_question(s)):
        understood, left_out = read_sentence(sentence, name, use_llm)
        skipped.extend(left_out)
        for parsed, text, how in understood:
            result = remember(conn, fact_from_parsed(parsed, text, who), use_llm)
            result["understood_by"] = how
            result["read_by"] = READ_BY[how]
            results.append(result)

    # Answer the last question, AFTER the new facts are in memory.
    answer = ask_question(conn, questions[-1], name, use_llm) if questions else None
    # "Nothing stored" is only worth saying when the message did nothing else
    # ("Hey! I moved to Pune" doesn't need a note about the "Hey!").
    if results or questions:
        skipped = []
    return {"results": results, "answer": answer, "not_understood": skipped,
            "question": questions[-1] if questions else None}


# ---------------------------------------------------------------------------
# Time travel: what was true on a given day
# ---------------------------------------------------------------------------
def topics_as_of(conn, when: str) -> list[dict]:
    """Every topic as it was on day `when` (ISO date), newest topic first.

    Facts that hadn't started yet are hidden, rejected facts are hidden (they
    were never believed), and "needs review" flags are left out because they
    are about today. Topics with nothing true on that day are left out.
    """
    memories = db.list_memories(conn)
    conflicts = db.list_conflicts(conn)
    by_id = {m.id: m for m in memories}
    views = []
    for subject, attribute in phrasing.topics_newest_first(memories):
        view = topic_view(conn, subject, attribute, memories, conflicts)
        history = db.history(conn, subject, attribute)
        believed = {m.id for m in temporal.believed_on(history, when)}
        lines = []
        for line in view["lines"]:
            memory = by_id[line["id"]]
            if memory.status == REJECTED or day(memory.valid_from) > when:
                continue
            start = phrasing.friendly_date(memory.valid_from)
            if memory.id in believed:
                state, note = "current", f"since {start}"
            elif memory.valid_to:
                state, note = "old", f"{start} – {phrasing.friendly_date(memory.valid_to)}"
            else:
                state, note = "old", f"from {start}, more detail added later"
            lines.append({**line, "state": state, "note": note,
                          "needs_review": False, "review": None})
        current = [by_id[line["id"]] for line in lines if line["state"] == "current"]
        if not current:
            continue
        label = temporal.label_day(when)
        view.update(
            lines=lines,
            current=[line["value"] for line in lines if line["state"] == "current"],
            story=f"On {label}: " + " ".join(phrasing.sentence(m, past=True) + "." for m in current),
        )
        views.append(view)
    return views


def timeline(conn) -> dict:
    """The range for the time-travel slider: first known date → today, plus change days."""
    days = set()
    for memory in db.list_memories(conn):
        if memory.status == REJECTED:
            continue
        days.add(day(memory.valid_from))
        if memory.valid_to:
            days.add(day(memory.valid_to))
    today = date.today().isoformat()
    ordered = sorted(days)
    return {
        "start": ordered[0] if ordered else today,
        "end": max(ordered[-1], today) if ordered else today,
        "dates": ordered,  # days when something started or stopped being true
    }


# ---------------------------------------------------------------------------
# Compare mode: the same question to MemoryMesh and to a naive memory
# ---------------------------------------------------------------------------
def compare(conn, question: str, name: str | None = None, use_llm: bool = False) -> dict:
    """Answer one question twice, from the SAME conversation:

    * MemoryMesh: its normal answer.
    * A naive append-only memory: the last fact it was told about that topic,
      whoever said it, whatever date it mentions, whatever the context.
      (MemoryMesh keeps every fact it was told, even ignored ones, so this is
      exactly what "newest message wins" would have answered.)
    """
    name = (name or "").strip() or default_name()
    mesh = ask_question(conn, question, name, use_llm)
    parts = ask.understand_question(conn, question, name)
    told = (naive.last_told(parts.memories, parts.subject, parts.attribute)
            if parts.subject and parts.attribute else None)
    if told:
        naive_answer = {
            "answer": phrasing.sentence(told) + ".",
            "based_on_text": f"Based on: the last thing it was told ({phrasing.who(told.source)})",
        }
    else:
        naive_answer = {"answer": "I don't know.", "based_on_text": ""}
    return {
        "question": question,
        "memorymesh": mesh,
        "naive": naive_answer,
        "same": normalize(mesh["answer"]).startswith(normalize(naive_answer["answer"]).rstrip(".")),
    }


# ---------------------------------------------------------------------------
# Reset to demo: a known, complete state in one click (the presenter's safety net)
# ---------------------------------------------------------------------------
def load_demo(conn) -> dict:
    """Erase this memory, then fill it with the whole demo story at once.

    Uses the rules only (no AI), so the result is exactly the same every time.
    Returns the headline numbers afterwards.
    """
    from memorymesh.demo import DEMO_FACTS  # imported here: demo.py is only data

    db.clear_all(conn)
    for fact in DEMO_FACTS:
        add_fact(conn, fact, use_llm=False)
    return stats(conn)
