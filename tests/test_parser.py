"""Tests for turning sentences into facts (memorymesh/parser.py)."""

from types import SimpleNamespace

import pytest

from memorymesh.parser import ParseError, extract_date, parse_sentence, parse_with_llm


@pytest.mark.parametrize(
    "sentence, subject, attribute, value, context, valid_from",
    [
        ("I moved to Pune in March 2026", "Richal", "lives_in", "Pune", "general", "2026-03-01"),
        ("I live in Delhi.", "Richal", "lives_in", "Delhi", "general", None),
        ("I'm living in Bangalore", "Richal", "lives_in", "Bangalore", "general", None),
        ("I lived in Mumbai in 2020", "Richal", "lives_in", "Mumbai", "general", "2020-01-01"),
        ("Asha lives in Goa since 5 Jan 2025", "Asha", "lives_in", "Goa", "general", "2025-01-05"),
        ("I work at Infosys", "Richal", "works_at", "Infosys", "general", None),
        ("I'm a data analyst at Infosys", "Richal", "works_at",
         "Infosys as a data analyst", "general", None),
        ("I drink coffee at work", "Richal", "drinks", "coffee", "work", None),
        ("I'm vegetarian", "Richal", "diet", "vegetarian", "general", None),
        ("Richal eats meat", "Richal", "diet", "eats meat", "general", None),
        ("I also enjoy chess", "Richal", "likes", "chess", "general", None),
        ("I don't like mushrooms", "Richal", "dislikes", "mushrooms", "general", None),
        ("I speak Hindi", "Richal", "speaks", "Hindi", "general", None),
        ("I am 24 years old", "Richal", "age", "24", "general", None),
        ("Server A's Python version is 3.12", "Server A", "Python version", "3.12", "general", None),
        ("The Python version of Server A is 3.11", "Server A", "Python version", "3.11", "general", None),
        ("My favourite colour is blue", "Richal", "favourite colour", "blue", "general", None),
        ("My brother lives in Goa", "Richal's brother", "lives_in", "Goa", "general", None),
        ("Server B runs Ubuntu 24.04 since 2025-02-10", "Server B", "runs", "Ubuntu 24.04",
         "general", "2025-02-10"),
        ("Server A migrated to Python 3.12", "Server A", "runs", "Python 3.12", "general", None),
        ("Server A was upgraded to Python 3.13 in June 2026", "Server A", "runs", "Python 3.13",
         "general", "2026-06-01"),
    ],
)
def test_parse_sentence(sentence, subject, attribute, value, context, valid_from):
    parsed = parse_sentence(sentence, name="Richal")
    assert (parsed.subject, parsed.attribute, parsed.value, parsed.context, parsed.valid_from) == (
        subject, attribute, value, context, valid_from,
    )


def test_unknown_sentence_raises():
    with pytest.raises(ParseError):
        parse_sentence("Hello there", name="Richal")


def test_impossible_date_is_ignored():
    text, found = extract_date("I moved on 2026-02-30")
    assert found is None


def test_parse_with_llm_uses_reply():
    reply = ('{"subject": "Richal", "attribute": "plays", "value": "guitar", '
             '"context": "general", "valid_from": null}')
    message = SimpleNamespace(content=reply)
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
        create=lambda **kwargs: SimpleNamespace(choices=[SimpleNamespace(message=message)])
    )))
    parsed = parse_with_llm("I've been strumming the guitar", "Richal", client=client)
    assert (parsed.attribute, parsed.value, parsed.valid_from) == ("plays", "guitar", None)
