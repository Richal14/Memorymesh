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
    assert reply.text == "Server A's python version is 3.12."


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
