"""Temporal reasoning: what did the memory believe at a given time?

Every memory has a validity window, valid_from → valid_to (empty = still true).
These helpers answer questions like "Where did Richal live in 2025?" by
looking at which windows overlap the period asked about. The time-travel
slider in the app uses the same idea for a single day.
"""

import re
from dataclasses import dataclass
from datetime import date

from memorymesh.models import REJECTED, SUPERSEDED, Memory
from memorymesh.parser import MONTHS, _safe_date
from memorymesh.rules import day


@dataclass
class Period:
    """A stretch of time, as ISO dates (both ends included), plus how to say it."""

    start: str
    end: str
    label: str  # "2025", "Mar 2025", "1 Mar 2025"


_MONTH_NAMES = "jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec"
EXACT = re.compile(r"\b(?:on\s+)?(\d{4})-(\d{2})-(\d{2})\b", re.I)
DAY_MONTH_YEAR = re.compile(rf"\b(?:on\s+)?(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_NAMES})[a-z]*\.?,?\s+(\d{{4}})\b", re.I)
MONTH_YEAR = re.compile(rf"\b(?:in\s+|during\s+)?({_MONTH_NAMES})[a-z]*\.?,?\s+(\d{{4}})\b", re.I)
YEAR = re.compile(r"\b(?:in\s+|during\s+|back in\s+|by\s+)?((?:19|20)\d{2})\b", re.I)
LAST_YEAR = re.compile(r"\blast year\b", re.I)


def _last_day_of_month(year: int, month: int) -> int:
    """28, 29, 30 or 31."""
    for last in (31, 30, 29, 28):
        if _safe_date(year, month, last):
            return last
    return 28


def question_period(text: str, today: date | None = None) -> tuple[str, Period | None]:
    """Find a time in a question. Returns (question without it, Period or None).

    "Where did Richal live in 2025?" -> ("Where did Richal live ?", Period 2025)
    """
    today = today or date.today()
    match = EXACT.search(text)
    if match and (found := _safe_date(int(match[1]), int(match[2]), int(match[3]))):
        period = Period(found, found, _label_day(found))
    elif (match := DAY_MONTH_YEAR.search(text)) and (
            found := _safe_date(int(match[3]), MONTHS[match[2][:3].lower()], int(match[1]))):
        period = Period(found, found, _label_day(found))
    elif match := MONTH_YEAR.search(text):
        year, month = int(match[2]), MONTHS[match[1][:3].lower()]
        start = _safe_date(year, month, 1)
        end = _safe_date(year, month, _last_day_of_month(year, month))
        period = Period(start, end, f"{match[1][:3].title()} {year}")
    elif match := LAST_YEAR.search(text):
        year = today.year - 1
        period = Period(f"{year}-01-01", f"{year}-12-31", str(year))
    elif match := YEAR.search(text):
        year = int(match[1])
        period = Period(f"{year}-01-01", f"{year}-12-31", str(year))
    else:
        return text, None
    return text[: match.start()] + " " + text[match.end():], period


def _label_day(iso: str) -> str:
    """"2025-03-01" -> "1 Mar 2025"."""
    year, month, day_ = iso.split("-")
    name = [k for k, v in MONTHS.items() if v == int(month)][0].title()
    return f"{int(day_)} {name} {year}"


def believed_during(history: list[Memory], start: str, end: str) -> list[Memory]:
    """Memories that were believed at some point between `start` and `end`.

    `history` is every memory of one topic (any status). Rejected facts were
    never believed, so they never count. A fact that was later given more
    detail (MODIFY) is left out once its more detailed version had started.
    """
    candidates = []
    for memory in history:
        if memory.status == REJECTED:
            continue
        began = day(memory.valid_from)
        ended = day(memory.valid_to) if memory.valid_to else None
        # Overlap: it began by the end of the period, and hadn't ended before it started.
        if began <= end and (ended is None or ended > start):
            candidates.append(memory)

    def refined_before_period(memory: Memory) -> bool:
        """Superseded with no end date = MODIFY: a more detailed version took over."""
        if memory.status != SUPERSEDED or memory.valid_to:
            return False
        return any(
            other.id != memory.id and other.context == memory.context
            and day(other.valid_from) >= day(memory.valid_from)
            and day(other.valid_from) <= start
            for other in candidates
        )

    return sorted(
        (m for m in candidates if not refined_before_period(m)),
        key=lambda m: (m.valid_from, m.id),
    )


def believed_on(history: list[Memory], when: str) -> list[Memory]:
    """Memories believed on one day (the time-travel slider uses this)."""
    return believed_during(history, when, when)
