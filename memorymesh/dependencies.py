"""Dependency relationships: facts that rely on other facts.

Example
    "Server A runs Python 3.11"                      (a fact)
    "Library X needs Python 3.11 on Server A"        (relies on what Server A runs)
    "Server A migrated to Python 3.12"               (REPLACE)
 -> "⚠️ Library X may break on Server A after the upgrade to Python 3.12
     (it needs Python 3.11)."  and Library X is marked "needs review".

A dependency points at a TOPIC (subject + attribute, e.g. "what Server A
runs"), not at one memory, because the topic's current memory changes over
time. engine.add_fact() calls the two public functions here:

    link()             when a fact that depends on something is saved
    on_topic_changed() when a topic gets a REPLACE or MODIFY

Nothing here deletes anything: reviews are resolved, never removed.
"""

import re
import sqlite3

from memorymesh import db, phrasing
from memorymesh.models import ACTIVE, Memory, ReviewNotice
from memorymesh.rules import is_refinement, normalize


def normalize_attribute(attribute: str) -> str:
    """"Python Version" -> "python_version" (the same way Fact does it)."""
    return "_".join(attribute.strip().lower().split())


def compatible(expected: str, actual: str) -> bool:
    """Does `actual` still satisfy `expected`?

    "Python 3.11" vs "python 3.11" -> yes (same value)
    "Infosys" vs "Infosys as a data analyst" -> yes (just more detail)
    "Python 3.11" vs "Python 3.12" -> no
    """
    return normalize(expected) == normalize(actual) or is_refinement(expected, actual)


def change_word(old_value: str | None, new_value: str) -> str:
    """"upgrade" / "downgrade" when only a version number changed, else "change".

    "Python 3.11" -> "Python 3.12" is an upgrade; "Delhi" -> "Pune" is a change.
    """
    if not old_value:
        return "change"
    number = re.compile(r"\d+(?:\.\d+)*")
    old_nums, new_nums = number.findall(old_value), number.findall(new_value)
    same_words = number.sub("", old_value).strip().lower() == number.sub("", new_value).strip().lower()
    if not (old_nums and new_nums and same_words):
        return "change"
    as_tuple = lambda text: tuple(int(part) for part in text.split("."))  # noqa: E731
    if as_tuple(new_nums[0]) > as_tuple(old_nums[0]):
        return "upgrade"
    if as_tuple(new_nums[0]) < as_tuple(old_nums[0]):
        return "downgrade"
    return "change"


# ---------------------------------------------------------------------------
# Plain-English warnings
# ---------------------------------------------------------------------------
def topic_phrase(subject: str, attribute: str) -> str:
    """"what Server A runs" / "where Richal lives" (a lower-case topic title)."""
    title = phrasing.topic_title(subject, attribute)
    first = title.split(" ", 1)[0]
    if first in {"Where", "What", "Languages"}:
        return title[0].lower() + title[1:]
    return title


def changed_warning(dependent: Memory, expected: str | None, new: Memory, old: Memory | None) -> str:
    """Warning when a topic that `dependent` relies on has just changed."""
    if expected and new.attribute == "runs":
        verb = change_word(old.value if old else None, new.value)
        return (f"⚠️ {dependent.subject} may break on {new.subject} after the {verb} "
                f"to {new.value} (it needs {expected}).")
    if expected:
        return (f"⚠️ {phrasing.sentence(dependent)}, but {phrasing.sentence(new, now=True)}. "
                f"Please review.")
    return (f"⚠️ {phrasing.sentence(dependent)}, and {topic_phrase(new.subject, new.attribute)} "
            f"just changed to {new.value}. Please review.")


def mismatch_warning(dependent: Memory, expected: str, current: Memory) -> str:
    """Warning when a new fact relies on something that is ALREADY different."""
    if current.attribute == "runs":
        return (f"⚠️ {dependent.subject} may break on {current.subject}: it needs {expected}, "
                f"but {current.subject} runs {current.value}.")
    return f"⚠️ {phrasing.sentence(dependent)}, but {phrasing.sentence(current)}. Please review."


# ---------------------------------------------------------------------------
# Called by the engine
# ---------------------------------------------------------------------------
def _find_topic_by_value(conn: sqlite3.Connection, value: str, exclude_id: int) -> Memory | None:
    """The newest active memory whose value is `value` (for "Library X needs Python 3.11")."""
    for memory in db.list_memories(conn, status=ACTIVE):  # newest first
        if memory.id != exclude_id and normalize(memory.value) == normalize(value):
            return memory
    return None


def link(conn: sqlite3.Connection, memory_id: int,
         depends_on: tuple[str | None, str | None, str | None], created_at: str) -> list[ReviewNotice]:
    """Save that memory `memory_id` relies on a topic; warn if it's already broken.

    Returns the warnings raised (empty when everything is fine).
    """
    on_subject, on_attribute, expected = depends_on
    if not on_subject or not on_attribute:
        # Only a value was given ("needs Python 3.11"): find which topic holds it.
        if not expected:
            return []
        target = _find_topic_by_value(conn, expected, exclude_id=memory_id)
        if target is None:
            return []  # nothing known holds that value yet, so nothing to link
        on_subject, on_attribute = target.subject, target.attribute
    on_attribute = normalize_attribute(on_attribute)

    db.insert_dependency(conn, memory_id, on_subject, on_attribute, expected, created_at)

    # Is it already broken? (e.g. the library needs 3.11 but the server runs 3.12)
    current = db.find_active(conn, on_subject, on_attribute)
    if not current or not expected:
        return []
    if any(compatible(expected, m.value) for m in current):
        return []
    dependent = db.get_memory(conn, memory_id)
    newest = max(current, key=lambda m: (m.valid_from, m.id))
    message = mismatch_warning(dependent, expected, newest)
    db.insert_review(conn, memory_id, newest.id, message, created_at)
    return [ReviewNotice(memory_id, message)]


def on_topic_changed(conn: sqlite3.Connection, new: Memory, old: Memory | None,
                     created_at: str) -> list[ReviewNotice]:
    """A topic just got a new value: check everything that relies on it.

    Facts whose expectation is broken get a "needs review" flag and a warning.
    Facts whose expectation is met again get their open reviews resolved.
    """
    notices = []
    for dependency in db.dependencies_on(conn, new.subject, new.attribute):
        dependent = db.get_memory(conn, dependency.memory_id)
        if dependent is None or dependent.status != ACTIVE:
            continue  # the dependent fact itself was replaced; its new version links itself
        expected = dependency.expected_value
        if expected and compatible(expected, new.value):
            db.resolve_reviews(conn, dependent.id, created_at, f"back to {new.value}")
            continue
        # Keep one open review per fact: the newest warning replaces the older one.
        db.resolve_reviews(conn, dependent.id, created_at, "replaced by a newer warning")
        message = changed_warning(dependent, expected, new, old)
        db.insert_review(conn, dependent.id, new.id, message, created_at)
        notices.append(ReviewNotice(dependent.id, message))
    return notices


def open_reviews_by_memory(conn: sqlite3.Connection) -> dict[int, str]:
    """{memory id: reason} for every open review (newest reason wins)."""
    reasons = {}
    for review in reversed(db.list_reviews(conn, open_only=True)):  # oldest first
        reasons[review.memory_id] = review.reason
    return reasons
