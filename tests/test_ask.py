"""Tests for answering questions from memory (memorymesh/ask.py)."""

from types import SimpleNamespace

import pytest

from memorymesh import ask, db
from memorymesh.demo import DEMO_FACTS
from memorymesh.engine import add_fact
from memorymesh.models import Fact


@pytest.fixture
def conn():
    """A memory filled with the demo story, plus a server fact."""
    connection = db.connect(":memory:")
    for fact in DEMO_FACTS:
        add_fact(connection, fact)
    add_fact(connection, Fact("Server A", "python_version", "3.12", valid_from="2026-01-01"))
    yield connection
    connection.close()


@pytest.mark.parametrize(
    "question, expected",
    [
        ("Where does Richal live?", "Richal lives in Pune. Before that: Delhi (until Mar 2026)."),
        ("Where do I live?", "Richal lives in Pune."),
        ("Where does Richal work?", "Richal works at Infosys as a data analyst."),
        ("What does Richal drink?", "Richal drinks tea at home. Richal drinks coffee at work."),
        ("Does Richal eat meat?", "Richal is vegetarian."),
        ("What is Server A's Python version?", "Server A's python version is 3.12."),
    ],
)
def test_answers(conn, question, expected):
    reply = ask.answer(conn, question, name="Richal")
    assert reply.text.startswith(expected)
    assert reply.based_on  # every real answer says what it was based on


def test_based_on_line(conn):
    reply = ask.answer(conn, "Where does Richal live?", name="Richal")
    assert ask.based_on_line(reply) == "Based on: you, Mar 2026 · you, Jan 2024"


def test_overview_when_no_topic_named(conn):
    reply = ask.answer(conn, "Tell me about Server A", name="Richal")
    # The demo story also mentions Server A (its last chapter upgrades it).
    assert reply.text == "Server A runs Python 3.12. Server A's python version is 3.12."


def test_unknown_subject(conn):
    reply = ask.answer(conn, "Where does Bob live?", name="Richal")
    assert reply.text.startswith("Who do you mean?")
    assert reply.based_on == []


def test_empty_memory():
    connection = db.connect(":memory:")
    assert "empty" in ask.answer(connection, "Where do I live?", name="Richal").text


def test_llm_helps_when_rules_find_nothing(conn):
    reply_text = '{"answer": "Richal plays chess.", "memory_ids": [11]}'
    message = SimpleNamespace(content=reply_text)
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **kwargs: SimpleNamespace(choices=[SimpleNamespace(message=message)])
    )))
    reply = ask.answer(conn, "Which board game?", name="Richal", use_llm=True, client=client)
    assert reply.engine == "llm"
    assert reply.text == "Richal plays chess."
    assert [m.value for m in reply.based_on] == ["chess"]


def test_llm_failure_falls_back_quietly(conn):
    def broken(**kwargs):
        raise TimeoutError("down")

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=broken)))
    reply = ask.answer(conn, "Which board game?", name="Richal", use_llm=True, client=client)
    assert reply.engine == "rules"
    assert reply.text.startswith("Who do you mean?")


# --- Context- and time-aware answers (Phase A) -------------------------------------------

from datetime import date as _date

TODAY = _date(2026, 12, 1)


@pytest.mark.parametrize(
    "question, expected",
    [
        # Context: "at work" picks the work fact, and "work" isn't read as a job question.
        ("What does Richal drink at work?", "Richal drinks coffee at work."),
        ("What does Richal drink at home?", "Richal drinks tea at home."),
        ("Where does Richal work?", "Richal works at Infosys as a data analyst."),
        # Time: answers from that period, in past tense.
        ("Where did Richal live in 2025?", "In 2025: Richal lived in Delhi."),
        ("Where did Richal live in March 2025?", "In Mar 2025: Richal lived in Delhi."),
        ("Where did Richal live on 2026-06-01?", "On 1 Jun 2026: Richal lived in Pune."),
        ("Where did Richal live in 2026?",
         "During 2026 it changed: Delhi (from Jan 2024), then Pune (from Mar 2026)."),
        ("Where did Richal live last year?", "In 2025: Richal lived in Delhi."),
        ("Where did Richal live in 2019?", "I don't have anything about that for 2019."),
        # Rejected facts are never "believed", even in their own period.
        ("Where did Richal live in 2020?", "I don't have anything about that for 2020."),
    ],
)
def test_context_and_time_answers(conn, question, expected):
    assert ask.answer(conn, question, name="Richal", today=TODAY).text == expected


def test_context_falls_back_to_general_facts(conn):
    # Nothing work-specific about diet, so the general fact answers.
    reply = ask.answer(conn, "What does Richal eat at work?", name="Richal", today=TODAY)
    assert reply.text == "Richal is vegetarian."


def test_unknown_context_says_so(conn):
    reply = ask.answer(conn, "Where does Richal live at school?", name="Richal", today=TODAY)
    assert reply.text.startswith("Richal lives in Pune")  # general facts apply everywhere
    connection = db.connect(":memory:")
    add_fact(connection, Fact("Richal", "drinks", "tea", context="home"))
    reply = ask.answer(connection, "What does Richal drink at work?", name="Richal")
    assert reply.text == "I don't know that about Richal at work yet."


def test_answer_includes_needs_review_warning():
    connection = db.connect(":memory:")
    add_fact(connection, Fact("Server A", "runs", "Python 3.11", valid_from="2025-01-01"))
    add_fact(connection, Fact("Library X", "requires", "Python 3.11", valid_from="2025-02-01",
                              depends_on=("Server A", "runs", "Python 3.11")))
    add_fact(connection, Fact("Server A", "runs", "Python 3.12", valid_from="2026-06-01"))
    reply = ask.answer(connection, "What does Library X need?", name="Richal")
    assert reply.text == ("Library X needs Python 3.11. ⚠️ Library X may break on Server A "
                          "after the upgrade to Python 3.12 (it needs Python 3.11).")
