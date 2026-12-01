"""Tests for temporal reasoning (memorymesh/temporal.py)."""

from datetime import date

import pytest

from memorymesh import db, temporal
from memorymesh.demo import DEMO_FACTS
from memorymesh.engine import add_fact


@pytest.mark.parametrize(
    "question, start, end, label",
    [
        ("Where did Richal live in 2025?", "2025-01-01", "2025-12-31", "2025"),
        ("Where did Richal live in March 2025?", "2025-03-01", "2025-03-31", "Mar 2025"),
        ("Where did Richal live in Feb 2024?", "2024-02-01", "2024-02-29", "Feb 2024"),
        ("Where was Richal on 2026-06-01?", "2026-06-01", "2026-06-01", "1 Jun 2026"),
        ("Where was Richal on 5 Jan 2025?", "2025-01-05", "2025-01-05", "5 Jan 2025"),
        ("Where did Richal live last year?", "2025-01-01", "2025-12-31", "2025"),
    ],
)
def test_question_period(question, start, end, label):
    _, period = temporal.question_period(question, date(2026, 12, 1))
    assert (period.start, period.end, period.label) == (start, end, label)


def test_no_period_in_question():
    assert temporal.question_period("Where does Richal live?")[1] is None


@pytest.fixture
def lives_history():
    """Delhi (2024) -> Pune (Mar 2026), plus an outdated Mumbai that was rejected."""
    conn = db.connect(":memory:")
    for fact in DEMO_FACTS[:3]:
        add_fact(conn, fact)
    yield db.history(conn, "Richal", "lives_in")
    conn.close()


@pytest.mark.parametrize(
    "when, values",
    [
        ("2023-06-01", []),           # before anything was known
        ("2024-06-01", ["Delhi"]),
        ("2026-02-28", ["Delhi"]),
        ("2026-03-01", ["Pune"]),     # the day of the move: the new fact
        ("2026-12-01", ["Pune"]),
        ("2020-06-01", []),           # Mumbai was rejected, so never believed
    ],
)
def test_believed_on(lives_history, when, values):
    assert [m.value for m in temporal.believed_on(lives_history, when)] == values


def test_more_detail_replaces_old_version_in_time():
    conn = db.connect(":memory:")
    for fact in DEMO_FACTS[3:5]:  # Infosys (Jun 2024) -> Infosys as a data analyst (Jan 2025)
        add_fact(conn, fact)
    history = db.history(conn, "Richal", "works_at")
    assert [m.value for m in temporal.believed_on(history, "2024-08-01")] == ["Infosys"]
    assert [m.value for m in temporal.believed_on(history, "2025-06-01")] == ["Infosys as a data analyst"]
