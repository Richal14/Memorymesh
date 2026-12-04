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


# --- Chat-safe parsing (Phase A) ------------------------------------------------------
# These came from an audit: before, several were "understood" but stored WRONG.

from datetime import date as _date

from memorymesh.parser import NegationError, extract_facts, extract_relative_date

TODAY = _date(2026, 12, 1)


def facts_in(message):
    """(subject, attribute, value, valid_from) for each fact found in a chat message."""
    found = extract_facts(message, "Richal", TODAY)
    return [(f.subject, f.attribute, f.value, f.valid_from) for f in found.facts]


@pytest.mark.parametrize(
    "message, expected",
    [
        ("hey, so I just moved to Pune last week!",
         [("Richal", "lives_in", "Pune", "2026-11-24")]),
        ("I moved to Pune and I work at TCS now",
         [("Richal", "lives_in", "Pune", None), ("Richal", "works_at", "TCS", None)]),
        ("Since January 2025 I've been working at Google",
         [("Richal", "works_at", "Google", "2025-01-01")]),
        ("Hi! I'm vegetarian. Also I speak Hindi",
         [("Richal", "diet", "vegetarian", None), ("Richal", "speaks", "Hindi", None)]),
        ("I drink tea and coffee",                      # no new subject: one fact
         [("Richal", "drinks", "tea and coffee", None)]),
        ("I'm allergic to peanuts",
         [("Richal", "allergic_to", "peanuts", None)]),
    ],
)
def test_extract_facts_from_chat(message, expected):
    assert facts_in(message) == expected


def test_negation_is_refused_politely():
    found = extract_facts("I don't drink coffee anymore", "Richal", TODAY)
    assert found.facts == []
    [(text, reason)] = found.not_understood
    assert "only remember what's true" in reason
    with pytest.raises(NegationError):
        parse_sentence("I no longer live in Delhi", "Richal")


def test_nonsense_is_reported_not_guessed():
    found = extract_facts("lol what", "Richal", TODAY)
    assert found.facts == []
    assert found.not_understood == [("lol what", "I couldn't turn this into a fact.")]


@pytest.mark.parametrize("bad", ["hey, so I", "I don't", "I have been"])
def test_broken_subjects_are_never_returned(bad):
    # Whatever the sentence, a subject like these must never come out.
    for message in ["hey, so I just moved to Pune", "I don't drink coffee",
                    "I have been living in Goa"]:
        for fact in extract_facts(message, "Richal", TODAY).facts:
            assert fact.subject != bad


@pytest.mark.parametrize(
    "text, expected",
    [
        ("I moved yesterday", "2026-11-30"),
        ("I moved last week", "2026-11-24"),
        ("I moved last month", "2026-11-01"),
        ("I moved last year", "2025-01-01"),
        ("I moved 3 months ago", "2026-09-01"),
        ("I moved two years ago", "2024-12-01"),
        ("I moved to Pune", None),
    ],
)
def test_relative_dates(text, expected):
    assert extract_relative_date(text, TODAY)[1] == expected


# --- Dependency sentences --------------------------------------------------------------

@pytest.mark.parametrize(
    "sentence, subject, attribute, value, depends_on",
    [
        ("Library X needs Python 3.11 on Server A",
         "Library X", "requires", "Python 3.11", ("Server A", "runs", "Python 3.11")),
        ("Library X requires Python 3.11",
         "Library X", "requires", "Python 3.11", (None, None, "Python 3.11")),
        ("My gym pass only works in Delhi",
         "Richal's gym pass", "requires", "Delhi", (None, None, "Delhi")),
        ("My commute depends on where I live",
         "Richal's commute", "depends_on", "where Richal lives", ("Richal", "lives_in", None)),
        ("The build depends on Server A's Python version",
         "The build", "depends_on", "Server A's Python version",
         ("Server A", "Python version", None)),
    ],
)
def test_dependency_sentences(sentence, subject, attribute, value, depends_on):
    parsed = parse_sentence(sentence, "Richal")
    assert (parsed.subject, parsed.attribute, parsed.value, parsed.depends_on) == (
        subject, attribute, value, depends_on,
    )


# --- "moved to" + a version number is an upgrade, not a new address ----------------
# Found while recording the demo video: "Server A moved to Python 3.12" was saved as
# where Server A lives, so the Library X dependency warning never appeared.
@pytest.mark.parametrize("sentence, subject, value", [
    ("Server A moved to Python 3.12", "Server A", "Python 3.12"),
    ("Server B switched to Node 20.1", "Server B", "Node 20.1"),
    ("The app moved over to Java 21.0.2", "The app", "Java 21.0.2"),
])
def test_moved_to_a_version_is_what_it_runs(sentence, subject, value):
    parsed = parse_sentence(sentence, "Richal")
    assert (parsed.subject, parsed.attribute, parsed.value) == (subject, "runs", value)


@pytest.mark.parametrize("sentence, value", [
    ("I moved to Pune", "Pune"),
    ("Asha moved back to Sector 21", "Sector 21"),  # a number, but not a version
    ("Ravi shifted to New Delhi", "New Delhi"),
])
def test_moved_to_a_place_is_still_where_you_live(sentence, value):
    parsed = parse_sentence(sentence, "Richal")
    assert (parsed.attribute, parsed.value) == ("lives_in", value)


def test_moved_to_a_new_version_warns_the_things_that_depend_on_it():
    from memorymesh import db, service
    conn = db.connect(":memory:")
    service.chat(conn, "Server A runs Python 3.10")
    service.chat(conn, "Library X needs Python 3.10 on Server A")
    [result] = service.chat(conn, "Server A moved to Python 3.12")["results"]
    assert result["decision"]["action"] == "REPLACE"
    assert "Library X" in result["warnings"][0]["message"]
