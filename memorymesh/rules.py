"""Rule-based conflict detection: the default engine, works fully offline.

The main function is decide(new_fact, existing_memories). It is a "pure"
function: it only looks at its inputs and returns a Decision. It never touches
the database. That makes it easy to test and easy to swap for an LLM later.

The rules are checked in this order (the first match wins):

  1. Nothing known about this subject + attribute  -> ADD
  2. Same value already stored (same context)      -> REJECT (duplicate)
  3. Only memories from other contexts              -> COEXIST
  4. New value adds detail to an old value          -> MODIFY
     New value is a vaguer version of an old value  -> REJECT
  5. Attribute can hold several values ("likes")    -> COEXIST
  6. Real contradiction on a single-valued attribute:
       new fact describes an earlier date           -> REJECT (outdated)
       new fact has much weaker evidence            -> REJECT (weaker)
       otherwise                                    -> REPLACE
"""

import re

from memorymesh.models import (
    ADD,
    COEXIST,
    MODIFY,
    REJECT,
    REPLACE,
    Decision,
    Fact,
    Memory,
)

# How much we trust each source, from 0.0 to 1.0. Something the user said
# directly beats something the assistant guessed from a conversation.
SOURCE_TRUST = {
    "user": 1.0,
    "document": 0.8,
    "chat_inference": 0.6,
}
DEFAULT_TRUST = 0.5  # Used for any source not listed above.

# A new fact is rejected only if its evidence is weaker by MORE than this.
# Without a margin, a tiny difference (0.90 vs 0.88) would block real updates.
REJECT_MARGIN = 0.2

# Attributes where a person can have many values at once. "Likes tea" and
# "likes coffee" do not contradict each other; "lives in Delhi" and "lives in
# Pune" do. Anything not listed here is treated as single-valued.
MULTI_VALUED_ATTRIBUTES = {
    "likes", "dislikes", "hobby", "hobbies", "interest", "interests",
    "skill", "skills", "speaks", "language", "languages",
    "friend", "friends", "owns", "allergic_to",
}

# Words that flip a meaning. "not vegetarian" contains the word "vegetarian",
# but it is the opposite, not a more detailed version.
NEGATION_WORDS = {"not", "no", "never", "non", "isn't", "doesn't", "don't", "without"}


def normalize(text: str) -> str:
    """Lower-case text and strip punctuation and extra spaces, for comparing.

    Example: "  Pune, India! " -> "pune india"
    """
    text = re.sub(r"[^\w\s']", " ", text.lower())
    return " ".join(text.split())


def words(text: str) -> set[str]:
    """Return the set of normalized words in a piece of text."""
    return set(normalize(text).split())


def is_refinement(old_value: str, new_value: str) -> bool:
    """True if new_value keeps every word of old_value and adds more detail.

    "Infosys" -> "Infosys as a data analyst" is a refinement.
    "vegetarian" -> "not vegetarian" is NOT: it adds a negation word.
    """
    old_words = words(old_value)
    new_words = words(new_value)
    added_words = new_words - old_words
    if added_words & NEGATION_WORDS:
        return False
    # "<" on sets means "is a proper subset": every old word is in the new
    # value, and the new value has at least one extra word.
    return old_words < new_words


def strength(confidence: float, source: str) -> float:
    """Combine confidence and source trust into one evidence score (0.0 to 1.0)."""
    return confidence * SOURCE_TRUST.get(source, DEFAULT_TRUST)


def day(iso_text: str) -> str:
    """Return just the date part of an ISO timestamp ("2026-03-01T10:00" -> "2026-03-01").

    Comparing dates only keeps things simple: "2026-03-01" and
    "2026-03-01T10:00:00" count as the same day.
    """
    return iso_text[:10]


def decide(fact: Fact, existing: list[Memory]) -> Decision:
    """Decide what to do with a new fact.

    `existing` must be the ACTIVE memories with the same subject and attribute
    as `fact` (the engine looks them up from the database).
    """
    who = f"{fact.subject}'s {fact.attribute}"

    # Rule 1: nothing to compare against.
    if not existing:
        return Decision(ADD, f"No existing memory about {who}; stored as new.")

    # Split memories into the same context (e.g. both "work") and other contexts.
    same_context = [m for m in existing if m.context == fact.context]
    other_context = [m for m in existing if m.context != fact.context]

    # Rule 2: exact duplicate (ignoring case and punctuation).
    for memory in same_context:
        if normalize(memory.value) == normalize(fact.value):
            return Decision(
                REJECT,
                f"Duplicate: memory #{memory.id} already says {who} is "
                f"'{memory.value}'.",
                memory.id,
            )

    # Rule 3: only other contexts are known, so both facts can be true.
    if not same_context:
        other = other_context[0]
        return Decision(
            COEXIST,
            f"Memory #{other.id} ('{other.value}') applies to context "
            f"'{other.context}'; this fact applies to '{fact.context}', so both "
            f"can be true.",
            other.id,
        )

    # Rule 4: one value is a more (or less) detailed version of the other.
    for memory in same_context:
        if is_refinement(memory.value, fact.value):
            return Decision(
                MODIFY,
                f"Adds detail to memory #{memory.id}: '{memory.value}' -> "
                f"'{fact.value}'.",
                memory.id,
            )
        if is_refinement(fact.value, memory.value):
            return Decision(
                REJECT,
                f"Less detailed than memory #{memory.id} ('{memory.value}'), "
                f"which already covers it.",
                memory.id,
            )

    # Rule 5: attributes like "likes" can hold several values at once.
    if fact.attribute in MULTI_VALUED_ATTRIBUTES:
        memory = same_context[0]
        return Decision(
            COEXIST,
            f"'{fact.attribute}' can have several values, so '{fact.value}' "
            f"is kept alongside memory #{memory.id} ('{memory.value}').",
            memory.id,
        )

    # Rule 6: a real contradiction. Compare against the most recent memory.
    current = max(same_context, key=lambda m: m.valid_from)

    # 6a: the new fact describes an earlier time than what we already know.
    if fact.valid_from and day(fact.valid_from) < day(current.valid_from):
        return Decision(
            REJECT,
            f"Outdated: this fact is from {day(fact.valid_from)}, but memory "
            f"#{current.id} ('{current.value}') is from {day(current.valid_from)}.",
            current.id,
        )

    # 6b: the new fact's evidence is clearly weaker.
    new_strength = strength(fact.confidence, fact.source)
    old_strength = strength(current.confidence, current.source)
    if new_strength < old_strength - REJECT_MARGIN:
        return Decision(
            REJECT,
            f"Weaker evidence: new fact scores {new_strength:.2f} "
            f"({fact.source}, confidence {fact.confidence:.2f}) vs "
            f"{old_strength:.2f} for memory #{current.id} ('{current.value}').",
            current.id,
        )

    # 6c: newer, comparably trustworthy information wins.
    return Decision(
        REPLACE,
        f"Newer information: {who} changed from '{current.value}' to "
        f"'{fact.value}'. Memory #{current.id} is closed, not deleted.",
        current.id,
    )
