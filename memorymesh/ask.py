"""Answer plain-English questions from memory: "Where does Richal live?"

answer() works offline: it finds WHO the question is about (a subject we
know) and WHAT it asks (an attribute, found from keywords), then reads the
active memories. If that finds nothing and the LLM is enabled, the LLM gets
a try, using only the stored memories. It only reads memory, never changes it.
"""

import json
import re
from dataclasses import dataclass, field
from datetime import date

from memorymesh import config, db, dependencies, llm, temporal
from memorymesh.models import ACTIVE, SPEAKER, SUPERSEDED, Memory
from memorymesh.parser import _possessive, extract_context
from memorymesh.phrasing import SPEAKER_NAME, context_phrase, friendly_date, sentence, who
from memorymesh.rules import day, normalize

# Question keywords -> attribute. Checked in order, first match wins, so
# "dislike" comes before "like" and "where ... from" before "where".
KEYWORDS = [
    ("depends_on", ["depend"]),
    ("requires", ["need", "require"]),
    ("allergic_to", ["allerg"]),
    ("dislikes", ["dislike", "hate"]),
    ("hometown", ["from", "hometown", "grew", "born"]),
    ("works_at", ["work", "job", "employ", "company", "office"]),
    ("drinks", ["drink", "coffee", "tea"]),
    ("diet", ["diet", "vegetarian", "vegan", "eat", "meat", "food"]),
    ("likes", ["like", "love", "enjoy", "hobby", "hobbies", "fun"]),
    ("speaks", ["speak", "language"]),
    ("age", ["old", "age"]),
    ("runs", ["run", "version"]),
    ("owns", ["own"]),
    ("lives_in", ["live", "living", "stay", "based", "city", "reside", "where"]),
]
KNOWN_ATTRIBUTES = {attribute for attribute, _ in KEYWORDS}
SELF_WORDS = {"i", "me", "my", "mine", "myself"}


@dataclass
class Answer:
    """An answer and the memories it was based on."""

    text: str
    based_on: list[Memory] = field(default_factory=list)
    engine: str = "rules"


def based_on_line(answer: Answer) -> str:
    """"Based on: you, Mar 2026 · a colleague, Jan 2025"."""
    if not answer.based_on:
        return ""
    parts = [f"{who(m.source)}, {friendly_date(m.valid_from)}" for m in answer.based_on]
    line = "Based on: " + " · ".join(parts)
    return line + (" (found by AI)" if answer.engine == "llm" else "")


def find_subject(question: str, subjects: list[str], name: str) -> str | None:
    """Which known subject is the question about? Longest name mentioned wins."""
    padded = f" {question} "
    # "Where does Asha live?" when the visitor told us "My name is Asha".
    own_name = SPEAKER_NAME.get()
    if own_name and f" {normalize(own_name)} " in padded:
        for s in subjects:
            if s == SPEAKER:
                return s
    # "Where does my sister work?" -> the subject "Your sister" (or "Richal's sister").
    owner = normalize(_possessive(name)) + " "
    for s in subjects:
        if normalize(s).startswith(owner) and f" my {normalize(s)[len(owner):]} " in padded:
            return s
    mentioned = [s for s in subjects if normalize(s) and f" {normalize(s)} " in padded]
    if mentioned:
        return max(mentioned, key=len)
    if SELF_WORDS & set(question.split()):
        for s in subjects:
            if normalize(s) == normalize(name):
                return s
        return name
    if len(subjects) == 1:
        return subjects[0]
    return None


def find_attribute(words: list[str], attributes: list[str]) -> str | None:
    """Which attribute does the question ask about?"""
    # 1. Custom attributes named in the question ("python version").
    for attribute in sorted(attributes, key=len, reverse=True):
        if attribute in KNOWN_ATTRIBUTES:
            continue
        parts = [p for p in attribute.split("_") if len(p) > 2]
        if parts and all(any(w.startswith(p) for w in words) for p in parts):
            return attribute
    # 2. Keywords for common attributes.
    for attribute, keywords in KEYWORDS:
        if any(w.startswith(k) for w in words for k in keywords):
            return attribute
    return None


def in_context(memories: list[Memory], context: str | None) -> list[Memory]:
    """Keep the memories for one context ("work"); fall back to "general" ones.

    A general fact ("Richal drinks water") applies everywhere, so it answers
    "at work" questions when nothing work-specific is known.
    """
    if not context:
        return memories
    exact = [m for m in memories if m.context == context]
    return exact or [m for m in memories if m.context == "general"]


def answer_topic(conn, subject: str, attribute: str, context: str | None = None,
                 period: temporal.Period | None = None, today: date | None = None) -> Answer | None:
    """Answer from one topic: now, or during a period; optionally for one context."""
    history = db.history(conn, subject, attribute)
    if period:
        return answer_during(history, subject, context, period, today or date.today())

    active = in_context([m for m in history if m.status == ACTIVE], context)
    if not active:
        if context:
            return Answer(f"I don't know that about {subject} at {context} yet.")
        return None
    text = " ".join(sentence(m) + "." for m in active)
    based_on = list(active)
    past = [m for m in history if m.status == SUPERSEDED and m.valid_to
            and (context is None or m.context == context)]
    if past:
        last = past[-1]
        text += f" Before that: {last.value} (until {friendly_date(last.valid_to)})."
        based_on.append(last)
    # Mention any open "needs review" warning on these facts.
    reviews = dependencies.open_reviews_by_memory(conn)
    warnings = [reviews[m.id] for m in active if m.id in reviews]
    if warnings:
        text += " " + " ".join(warnings)
    return Answer(text, based_on)


def answer_during(history: list[Memory], subject: str, context: str | None,
                  period: temporal.Period, today: date) -> Answer:
    """What the memory believed during a period ("in 2025", "in March 2026")."""
    during = in_context(temporal.believed_during(history, period.start, period.end), context)
    if not during:
        return Answer(f"I don't have anything about that for {period.label}.")
    past = period.end < today.isoformat()
    prefix = "On" if period.start == period.end else "In"
    # Did one fact end inside the period? Then say how it changed.
    changed = any(m.valid_to and period.start <= day(m.valid_to) <= period.end for m in during)
    if changed:
        steps = ", then ".join(
            f"{m.value}{context_phrase(m.context)} (from {friendly_date(m.valid_from)})" for m in during
        )
        text = f"During {period.label} it changed: {steps}."
    else:
        text = f"{prefix} {period.label}: " + " ".join(sentence(m, past=past) + "." for m in during)
    return Answer(text, during)


def overview(memories: list[Memory], subject: str) -> Answer | None:
    """Everything currently believed about one subject."""
    active = [m for m in reversed(memories)
              if m.status == ACTIVE and normalize(m.subject) == normalize(subject)]
    if not active:
        return None
    return Answer(" ".join(sentence(m) + "." for m in active), active)


@dataclass
class QuestionParts:
    """What a question is about, worked out before anything is answered."""

    text: str                      # the question with time/context words removed
    period: temporal.Period | None  # "in 2025" -> that year; None = now
    context: str | None            # "at work" -> "work"; None = any
    memories: list[Memory]         # everything in memory (newest first)
    subjects: list[str]            # every subject the memory knows
    subject: str | None            # who/what it asks about
    attribute: str | None          # what about them ("lives_in"…)


def understand_question(conn, question: str, name: str, today: date | None = None) -> QuestionParts:
    """Find the who / what / when / where of a question.

    Shared by answer() and by Compare mode, so both look at the same topic.
    """
    # Take the time and the context out first, so "at work" in "What does
    # Richal drink at work?" isn't mistaken for a question about jobs.
    text, period = temporal.question_period(question, today)
    text, context = extract_context(text)
    context = None if context == "general" else context
    # Drop "'s" so "Server A's version" mentions the subject "Server A".
    q = normalize(re.sub(r"['’]s\b", "", text))
    memories = db.list_memories(conn) if q else []
    subjects = list({normalize(m.subject): m.subject for m in memories}.values())
    subject = find_subject(q, subjects, name) if memories else None
    attribute = None
    if subject:
        attributes = list({m.attribute for m in memories
                           if normalize(m.subject) == normalize(subject)})
        attribute = find_attribute(q.split(), attributes)
    return QuestionParts(q, period, context, memories, subjects, subject, attribute)


def answer(conn, question: str, name: str, use_llm: bool = False, client=None,
           today: date | None = None) -> Answer:
    """Answer a question from memory, in plain English.

    Understands a time ("in 2025") and a context ("at work") in the question.
    """
    parts = understand_question(conn, question, name, today)
    if not parts.text:
        return Answer("Please type a question.")
    if not parts.memories:
        return Answer("My memory is empty. Tell me something first!")

    result = None
    if parts.subject:
        if parts.attribute:
            result = answer_topic(conn, parts.subject, parts.attribute, parts.context,
                                  parts.period, today)
        else:
            result = overview(parts.memories, parts.subject)

    if result is None and use_llm:
        try:
            result = llm_answer(question, parts.memories, client)
        except Exception:
            result = None  # any LLM problem: fall through to the plain answer

    if result:
        return result
    if parts.subject is None:
        return Answer("Who do you mean? I know about: " + ", ".join(parts.subjects) + ".")
    return Answer(f"I don't know that about {parts.subject} yet.")


LLM_PROMPT = """Answer the question using ONLY the memories below. If they don't
contain the answer, say you don't know. Keep it to one or two short sentences.
Reply with ONLY a JSON object: {"answer": "...", "memory_ids": [ids you used]}"""


def llm_answer(question: str, memories: list[Memory], client=None) -> Answer:
    """Ask the LLM, giving it only the currently believed memories."""
    active = [m for m in memories if m.status == ACTIVE]
    by_id = {m.id: m for m in active}
    facts = "\n".join(
        f"#{m.id}: {sentence(m)} (since {friendly_date(m.valid_from)}, said by {who(m.source)})"
        for m in active
    )
    client = client or llm.make_client()
    reply = llm.ask(client, config.llm_model(), LLM_PROMPT,
                    f"MEMORIES:\n{facts}\n\nQUESTION: {question}", seconds=config.AI_READ_SECONDS)
    match = re.search(r"\{.*\}", reply, re.DOTALL)
    data = json.loads(match.group(0)) if match else {}
    text = str(data.get("answer") or "").strip()
    if not text:
        raise ValueError("LLM gave no answer.")
    ids = [int(i) for i in data.get("memory_ids") or [] if str(i).isdigit()]
    return Answer(text, [by_id[i] for i in ids if i in by_id], engine="llm")
