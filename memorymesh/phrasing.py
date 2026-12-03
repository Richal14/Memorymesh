"""Plain-English wording for the UI, so people never see jargon like "lives_in".

These functions only READ facts and decisions; they never change memory.
They work with both Fact and Memory objects, since both have subject,
attribute, value, context, source, confidence and valid_from.
"""

import re
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime

from memorymesh.models import (
    ACTIVE, ADD, COEXIST, MODIFY, REJECT, REJECTED, REPLACE, SPEAKER, SUPERSEDED,
)
from memorymesh.rules import (
    DEFAULT_TRUST, REJECT_MARGIN, SOURCE_TRUST, day, is_refinement, normalize, strength,
)

# attribute -> (topic title, sentence). {s} = subject, {sp} = "Richal's", {v} = value.
TOPICS = {
    "lives_in": ("Where {s} lives", "{s} lives in {v}"),
    "works_at": ("Where {s} works", "{s} works at {v}"),
    "drinks": ("What {s} drinks", "{s} drinks {v}"),
    "diet": ("{sp} diet", "{s} is {v}"),
    "likes": ("What {s} likes", "{s} likes {v}"),
    "dislikes": ("What {s} dislikes", "{s} dislikes {v}"),
    "speaks": ("Languages {s} speaks", "{s} speaks {v}"),
    "age": ("{sp} age", "{s} is {v} years old"),
    "hometown": ("Where {s} is from", "{s} is from {v}"),
    "runs": ("What {s} runs", "{s} runs {v}"),
    "owns": ("What {s} owns", "{s} owns {v}"),
    "allergic_to": ("What {s} is allergic to", "{s} is allergic to {v}"),
    # Dependency facts ("Library X needs Python 3.11 on Server A").
    "requires": ("What {s} needs", "{s} needs {v}"),
    "depends_on": ("What {s} depends on", "{s} depends on {v}"),
    # What someone is like (the AI reader uses this): "Riya is kind".
    "description": ("What {s} is like", "{s} is {v}"),
    # Notes: sentences kept exactly as typed (see notes.py).
    "note": ("Notes about {s}", "“{v}”"),
}

# Past tense, for questions about an earlier date ("Where did Richal live in 2025?").
PAST = {
    "lives_in": "{s} lived in {v}",
    "works_at": "{s} worked at {v}",
    "drinks": "{s} drank {v}",
    "diet": "{s} was {v}",
    "likes": "{s} liked {v}",
    "dislikes": "{s} disliked {v}",
    "speaks": "{s} spoke {v}",
    "age": "{s} was {v} years old",
    "hometown": "{s} was from {v}",
    "runs": "{s} ran {v}",
    "owns": "{s} owned {v}",
    "allergic_to": "{s} was allergic to {v}",
    "requires": "{s} needed {v}",
    "depends_on": "{s} depended on {v}",
    "description": "{s} was {v}",
    "note": "“{v}”",
}

# Who said it, in words. Anything not listed is shown with underscores removed.
SOURCE_LABELS = {
    "user": "you",
    "colleague": "a colleague",
    "website": "a website",
    "unknown": "an unknown source",
    "document": "a document",
    "chat_inference": "a guess from chat",
    "other": "another source",
}

# Contexts that read naturally as "at work", "at home".
PLACE_CONTEXTS = {"work", "home", "school", "college", "office"}

# Short verbs for the graph's arrows.
ACTION_VERBS = {
    REPLACE: "replaced", MODIFY: "added detail to", COEXIST: "kept alongside",
    REJECT: "ignored in favour of",
}


# ---------------------------------------------------------------------------
# The speaker: "I" is stored as "You". Until the visitor tells us their name,
# sentences about them are in the second person ("You now live in Pune",
# "Where you live"). Once they do ("My name is Asha"), the API puts the name
# here for that request, and the same facts read "Asha now lives in Pune".
# ---------------------------------------------------------------------------
SPEAKER_NAME: ContextVar[str | None] = ContextVar("speaker_name", default=None)

# Third person -> second person for the verb after "you": "lives" -> "live".
IRREGULAR = {"is": "are", "was": "were", "has": "have", "does": "do"}


def second_person(verb: str) -> str:
    """"lives" -> "live", "is" -> "are", "studies" -> "study", "lived" -> "lived"."""
    lower = verb.lower()
    if lower in IRREGULAR:
        return IRREGULAR[lower]
    if not lower.endswith("s") or lower.endswith(("ss", "us")) or len(lower) < 3:
        return verb  # past tense ("lived"), or not a verb at all
    if lower.endswith("ies"):
        return verb[:-3] + "y"
    if lower.endswith(("shes", "ches", "xes", "zes", "oes", "sses")):
        return verb[:-2]
    return verb[:-1]


def speak(text: str, subject: str) -> str:
    """Word a sentence or title about the speaker properly.

    "You lives in Pune" -> "You live in Pune";  "Where You lives" -> "Where you live";
    "You's diet" -> "Your diet". With a known name: "Asha lives in Pune".
    Only the first mention is changed, so a value containing "You" is left alone.
    """
    if not (subject == SPEAKER or subject.startswith("Your ")):
        return text
    name = SPEAKER_NAME.get()
    if name:
        text = re.sub(r"\bYou's\b|\bYour\b", possessive(name), text, count=1)
        return re.sub(r"\bYou\b", name, text, count=1)
    if subject.startswith("Your "):  # "Your brother": third person, just the right case
        return re.sub(r"(?<=\w )Your\b", "your", text, count=1)

    def fix(match: re.Match) -> str:
        start = match.start() == 0
        if match.group(1):  # "You's" -> "Your"
            return "Your" if start else "your"
        now, verb = match.group(2) or "", match.group(3) or ""
        word = "You" if start else "you"
        return word + now + (" " + second_person(verb) if verb else "")

    return re.sub(r"\bYou(?:('s)|( now)?(?: (\w+))?)", fix, text, count=1)


def who(source: str) -> str:
    """"user" -> "you", "colleague" -> "a colleague"."""
    return SOURCE_LABELS.get(source, source.replace("_", " "))


def possessive(name: str) -> str:
    """"Richal" -> "Richal's", "James" -> "James'" (the speaker: "You's", fixed by speak())."""
    return name + ("'" if name.endswith("s") else "'s")


def friendly_date(iso: str | None) -> str:
    """"2026-03-01" -> "Mar 2026"."""
    if not iso:
        return ""
    try:
        return datetime.strptime(iso[:10], "%Y-%m-%d").strftime("%b %Y")
    except ValueError:
        return iso[:10]


def context_phrase(context: str) -> str:
    """"work" -> " at work", "weekends" -> " (weekends)", "general" -> ""."""
    if not context or context == "general":
        return ""
    if context in PLACE_CONTEXTS:
        return f" at {context}"
    return f" ({context})"


def is_verb(attribute: str) -> bool:
    """A one-word attribute that reads as a verb: "plays", "teaches", "studies".

    The AI reader uses the sentence's own verb for actions ("Asha plays the
    violin"), so "Asha plays the violin" reads right instead of "Asha's plays is…".
    Words like "status" or "address" end in "s" too, so they are left out.
    """
    return (attribute.isalpha() and len(attribute) > 3 and attribute.endswith("s")
            and not attribute.endswith(("ss", "us", "is")))


def topic_title(subject: str, attribute: str) -> str:
    """A friendly card title, e.g. "Where Richal lives" or "Server A's python version"."""
    if attribute in TOPICS:
        title = TOPICS[attribute][0].format(s=subject, sp=possessive(subject))
    elif is_verb(attribute):
        title = f"What {subject} {attribute}"  # "What Asha plays"
    else:
        title = f"{possessive(subject)} {attribute.replace('_', ' ')}"
    title = speak(title, subject)
    return title[:1].upper() + title[1:]


def sentence(item, now: bool = False, past: bool = False) -> str:
    """Describe a fact or memory as a sentence: "Richal lives in Pune".

    now=True adds "now": "Richal now lives in Pune".
    past=True uses past tense: "Richal lived in Pune".
    """
    attribute = item.attribute
    eats = attribute == "diet" and normalize(item.value).split()[:1] in (["eats"], ["eat"])
    if past:
        if eats:
            template = "{s} {v}"                   # "Richal eats meat" reads fine either way
        elif attribute not in PAST and is_verb(attribute):
            template = "{s} {attr} {v}"            # "Asha plays the violin" (no safe past tense)
        else:
            template = PAST.get(attribute, "{sp} {attr} was {v}")
        now = False
    elif eats:
        template = "{s} {v}"                       # "Richal eats meat"
    elif attribute in TOPICS:
        template = TOPICS[attribute][1]
    elif is_verb(attribute):
        template = "{s} {attr} {v}"                # "Asha plays the violin"
    else:
        template = "{sp} {attr} is {v}"            # "Server A's python version is 3.12"

    if now:
        if " is {v}" in template:
            template = template.replace(" is {v}", " is now {v}")
        elif template.startswith("{s} "):
            template = "{s} now " + template[4:]

    # User text goes in as format() arguments, so braces in it can't break anything.
    text = template.format(
        s=item.subject, sp=possessive(item.subject), v=item.value,
        attr=attribute.replace("_", " "),
    )
    return speak(text, item.subject) + context_phrase(item.context)


def clean_reason(reason: str) -> str:
    """Remove the technical fallback note the engine adds when the LLM failed."""
    return (reason or "").split(" (LLM unavailable")[0].strip()


def is_duplicate(new, old) -> bool:
    """True when two facts say the same value (ignoring case and punctuation)."""
    return normalize(new.value) == normalize(old.value)


def reject_reason(new, old, reason: str = "", engine: str = "rules") -> str:
    """Explain in a few plain words why `new` was ignored in favour of `old`."""
    if engine == "llm" and clean_reason(reason):
        return clean_reason(reason)  # the LLM already wrote plain English
    if is_duplicate(new, old):
        return "already known"
    if is_refinement(new.value, old.value):
        return f"I already know more detail (“{old.value}”)"
    if new.valid_from and old.valid_from and day(new.valid_from) < day(old.valid_from):
        return f"older than what I know (since {friendly_date(old.valid_from)})"
    if strength(new.confidence, new.source) < strength(old.confidence, old.source) - REJECT_MARGIN:
        new_trust = SOURCE_TRUST.get(new.source, DEFAULT_TRUST)
        old_trust = SOURCE_TRUST.get(old.source, DEFAULT_TRUST)
        if new_trust < old_trust:
            return f"{who(new.source)} is less reliable than {who(old.source)}"
        return "less certain than what I already know"
    return clean_reason(reason) or "it conflicts with what I already know"


@dataclass
class Card:
    """A big result card: colour, icon, headline and one line of detail."""

    colour: str   # green, blue, red or grey
    icon: str
    title: str
    detail: str


def note_card(action: str, new, old=None, reason: str = "", engine: str = "rules") -> Card:
    """The result card for a note (a sentence kept as typed): what was stored and why."""
    said = f"“{new.value}”"
    if action == ADD or old is None:
        return Card("green", "📝", f"Noted: {said}.",
                    "No fact pattern fitted, so I kept your words as a note. "
                    "I'll compare it with your future notes.")
    if action == REPLACE:
        return Card("green", "🔄", f"Updated note: {said}.",
                    f"It contradicts the older note “{old.value}”, which moved to history.")
    if action == MODIFY:
        return Card("green", "✏️", f"More detail: {said}.",
                    f"This adds to the earlier note “{old.value}”.")
    if action == COEXIST:
        return Card("blue", "📝", f"Noted: {said}.",
                    f"Kept next to the note “{old.value}”: they don't contradict each other.")
    if is_duplicate(new, old) or "Duplicate" in (reason or ""):
        return Card("grey", "💤", f"Already noted: “{old.value}”.", "Same words as before; nothing changed.")
    why = reject_reason(new, old, reason, engine)
    return Card("red", "🚫", f"Ignored: {said}.", f"Why: {why[:1].upper()}{why[1:]}.")


def result_card(action: str, new, old=None, reason: str = "", engine: str = "rules") -> Card:
    """Describe a decision in one friendly card."""
    if new.attribute == "note":
        return note_card(action, new, old, reason, engine)
    if action == ADD or old is None:
        return Card("green", "✨", f"New: {sentence(new)}.",
                    "This is the first thing I know about this.")
    if action == REPLACE:
        return Card("green", "🔄", f"Updated: {sentence(new, now=True)}.",
                    f"“{old.value}” is moved to history.")
    if action == MODIFY:
        return Card("green", "✏️", f"More detail: {sentence(new)}.",
                    f"This adds to the earlier “{old.value}”.")
    if action == COEXIST:
        return Card("blue", "🤝", f"Kept both: {sentence(new)}.",
                    f"“{old.value}”{context_phrase(old.context)} is still true too.")
    # REJECT
    if is_duplicate(new, old):
        return Card("grey", "💤", f"Already known: {sentence(old)}.", "Nothing changed.")
    why = reject_reason(new, old, reason, engine)
    return Card("red", "🚫", f"Ignored: {sentence(new)}.", f"Why: {why[:1].upper()}{why[1:]}.")


@dataclass
class Line:
    """One line of a topic's timeline."""

    state: str   # "current", "old" or "rejected"
    value: str
    note: str


def timeline(history, conflicts_by_new_id: dict, memories_by_id: dict) -> list[Line]:
    """Turn a topic's history (oldest first) into readable timeline lines."""
    lines = []
    for memory in history:
        value = memory.value + context_phrase(memory.context)
        from_who = "" if memory.source == "user" else f" · from {who(memory.source)}"
        start = friendly_date(memory.valid_from)

        if memory.status == ACTIVE:
            lines.append(Line("current", value, f"since {start}{from_who}"))
        elif memory.status == SUPERSEDED:
            if memory.valid_to:
                note = f"{start} – {friendly_date(memory.valid_to)}"
            else:
                note = f"from {start}, more detail added later"
            lines.append(Line("old", value, note))
        elif memory.status == REJECTED:
            conflict = conflicts_by_new_id.get(memory.id)
            old = memories_by_id.get(conflict.existing_memory_id) if conflict else None
            why = reject_reason(memory, old, conflict.reason, conflict.engine) if old else "not accepted"
            lines.append(Line("rejected", value, f"ignored: {why}"))
    return lines


def topics_newest_first(memories) -> list[tuple[str, str]]:
    """Unique (subject, attribute) pairs, most recently changed topic first.

    `memories` must be newest first (as db.list_memories returns them).
    """
    seen = {}
    for memory in memories:
        key = (memory.subject.lower(), memory.attribute)
        if key not in seen:
            seen[key] = (memory.subject, memory.attribute)
    return list(seen.values())


def graph_dot(memories, conflicts) -> str:
    """Build a Graphviz picture: one box per memory, grouped by topic, arrows for decisions."""
    fill = {ACTIVE: "#bbf7d0", SUPERSEDED: "#e5e7eb", REJECTED: "#fecaca"}

    def quote(text: str) -> str:
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'

    lines = [
        "digraph memory {",
        'rankdir=LR; bgcolor="transparent";',
        'node [shape=box, style="rounded,filled", fontname="Helvetica", fontsize=11, '
        'color="#9ca3af", fontcolor="#111827"];',
        'edge [fontname="Helvetica", fontsize=9, color="#9ca3af", fontcolor="#9ca3af"];',
    ]
    for index, (subject, attribute) in enumerate(topics_newest_first(memories)):
        lines.append(f"subgraph cluster_{index} {{")
        lines.append(f'label={quote(topic_title(subject, attribute))}; '
                     'fontcolor="#9ca3af"; color="#9ca3af"; style="rounded";')
        for m in memories:
            if (m.subject.lower(), m.attribute) == (subject.lower(), attribute):
                label = m.value + context_phrase(m.context)
                lines.append(f"m{m.id} [label={quote(label)}, fillcolor=\"{fill[m.status]}\"];")
        lines.append("}")
    for c in conflicts:
        lines.append(f"m{c.new_memory_id} -> m{c.existing_memory_id} "
                     f"[label={quote(ACTION_VERBS.get(c.decision, ''))}];")
    lines.append("}")
    return "\n".join(lines)
