"""A naive, append-only memory: the baseline MemoryMesh is compared against.

This is how many chatbots "remember": every fact is kept in a list, and when
you ask, the most recently TOLD fact about that thing wins. It does not look
at who said it, at the dates mentioned, at context ("at work"), or at how
facts depend on each other.

It is deliberately fair, not a straw man:
  * it gets exactly the same understood facts as MemoryMesh (same parser),
  * "newest wins" gets ordinary updates RIGHT (e.g. moving cities),
  * duplicates do it no harm.
It only fails where real memories get hard: rumours, old news arriving late,
two things true at once, questions about the past, and knock-on effects.
"""

from memorymesh.models import Fact, Memory
from memorymesh.rules import normalize


class NaiveMemory:
    """Keep every fact; the last one told about a subject + attribute wins."""

    def __init__(self):
        self.facts: list[Fact] = []

    def tell(self, fact: Fact) -> None:
        """Append the fact. Nothing is ever compared, replaced or rejected."""
        self.facts.append(fact)

    def _about(self, subject: str, attribute: str) -> list[Fact]:
        """Every fact told about this subject + attribute, in the order told."""
        return [f for f in self.facts
                if normalize(f.subject) == normalize(subject) and f.attribute == attribute]

    def current(self, subject: str, attribute: str, context: str | None = None) -> set[str]:
        """What it believes now: the last value told (context is ignored)."""
        about = self._about(subject, attribute)
        return {about[-1].value} if about else set()

    def as_of(self, subject: str, attribute: str, day: str) -> set[str]:
        """What it says was true on a day: it has no idea of time, so the same as now."""
        return self.current(subject, attribute)

    def needs_review(self, subject: str, attribute: str) -> bool:
        """It doesn't know that facts depend on each other, so it never warns."""
        return False


def last_told(memories: list[Memory], subject: str, attribute: str) -> Memory | None:
    """The naive answer from MemoryMesh's own records: the last one told.

    Used by Compare mode. MemoryMesh keeps EVERY fact it was told (even the
    ones it ignored), so replaying them "newest wins" shows exactly what an
    append-only memory would have answered from the same conversation.
    """
    told = [m for m in memories
            if normalize(m.subject) == normalize(subject) and m.attribute == attribute]
    return max(told, key=lambda m: m.id) if told else None
