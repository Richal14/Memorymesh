"""Facts about other people ("my sister", "my friend Ravi") are filed under THEM.

Found on the live site: "my sister got a job at TCS last month" became a note
under "Notes about you". The AI answered with the subject "your sister", which
the "only your words" check refused because the visitor typed "my". These
tests use a fake AI, so they need no internet and no key.
"""

from datetime import date

import pytest

from memorymesh import db, llm, notes, service
from memorymesh.parser import ai_subject, extract_with_llm, parse_sentence
from tests.test_ai_reader import fact, reply
from tests.test_llm import FakeClient

TODAY = date(2026, 12, 4)
SISTER = "my sister got a job at TCS last month"


@pytest.fixture(autouse=True)
def speaker_is_you(monkeypatch):
    """Like the live site: the visitor is "You" (conftest sets "Richal")."""
    monkeypatch.delenv("MEMORYMESH_USER_NAME", raising=False)


@pytest.fixture
def conn():
    return db.connect(":memory:")


# --- The built-in patterns (instant, no AI) -----------------------------------------
@pytest.mark.parametrize("sentence, subject, value", [
    (SISTER, "Your sister", "TCS"),
    ("my friend Ravi started working at Wipro", "Ravi", "Wipro"),
    ("Asha got hired by Google", "Asha", "Google"),
    ("I got a new job at Infosys", "You", "Infosys"),
    ("my brother began work at Zoho", "Your brother", "Zoho"),
])
def test_job_sentences_are_read_by_the_patterns(sentence, subject, value):
    parsed = parse_sentence(sentence, "You", TODAY)
    assert (parsed.subject, parsed.attribute, parsed.value) == (subject, "works_at", value)


def test_last_month_becomes_the_date():
    assert parse_sentence(SISTER, "You", TODAY).valid_from == "2026-11-01"


def test_chat_files_the_sisters_job_under_the_sister(conn):
    result = service.chat(conn, SISTER)
    [fact_result] = result["results"]
    assert fact_result["memory"]["subject"] == "Your sister"
    assert fact_result["topic"]["title"] == "Where your sister works"
    assert fact_result["card"]["title"] == "New: Your sister works at TCS."
    assert fact_result["understood_by"] == "rules"


def test_my_job_and_my_sisters_job_do_not_clash(conn):
    service.chat(conn, "I work at Infosys")
    [result] = service.chat(conn, SISTER)["results"]
    assert result["decision"]["action"] == "ADD"  # a different person: no conflict


def test_questions_about_my_sister_find_her(conn):
    service.chat(conn, "I work at Infosys. " + SISTER)
    assert service.chat(conn, "Where does my sister work?")["answer"]["answer"] == "Your sister works at TCS."
    assert "Infosys" in service.chat(conn, "Where do I work?")["answer"]["answer"]


@pytest.mark.parametrize("sentence", [
    "my best friend Meera is a doctor in Chennai",  # was You / best_friend_meera (live)
    "my sister is a doctor",
])
def test_my_relation_is_x_is_not_an_attribute_of_mine(conn, sentence):
    [result] = service.chat(conn, sentence)["results"]
    assert result["memory"]["subject"] != "You"
    assert "friend" not in result["memory"]["attribute"] and "sister" not in result["memory"]["attribute"]


def test_my_things_still_work():
    parsed = parse_sentence("my favourite colour is blue", "You", TODAY)
    assert (parsed.subject, parsed.attribute, parsed.value) == ("You", "favourite colour", "blue")


# --- The AI reader ------------------------------------------------------------------
@pytest.mark.parametrize("ai_said", ["your sister", "Your sister", "You's sister", "my sister", "sister"])
def test_the_ais_ways_of_naming_the_sister_are_all_accepted(ai_said):
    assert ai_subject(ai_said, SISTER, "You") == "Your sister"


@pytest.mark.parametrize("ai_said", ["Meera", "Your best friend, Meera", "your best friend Meera",
                                     "my best friend Meera", "Meera (your best friend)"])
def test_a_named_friend_is_filed_under_her_name(ai_said):
    sentence = "my best friend Meera is a doctor in Chennai"
    assert ai_subject(ai_said, sentence, "You") == "Meera"


def test_the_health_reason_says_which_check_failed_without_the_words():
    from memorymesh.parser import ParseError
    client = FakeClient(reply(fact("Priya", "works_at", "TCS")))
    with pytest.raises(ParseError) as error:
        extract_with_llm(SISTER, "You", TODAY, client)
    assert "subject not in your words" in str(error.value)
    assert "Priya" not in str(error.value) and "TCS" not in str(error.value)


def test_the_ais_job_format_with_as_is_accepted(conn, monkeypatch):
    """Seen live: the AI answered works_at "Chennai as a doctor" ("as" wasn't typed)."""
    sentence = "my best friend Meera is a doctor in Chennai"
    client = FakeClient(reply(fact("Meera", "works_at", "Chennai as a doctor")))
    monkeypatch.setattr(llm, "make_client", lambda: client)
    [result] = service.chat(conn, sentence, use_llm=True)["results"]
    assert (result["understood_by"], result["memory"]["subject"]) == ("ai", "Meera")


def test_the_ai_still_cannot_invent_a_job_with_as():
    client = FakeClient(reply(fact("Meera", "works_at", "Apollo as a doctor")))
    from memorymesh.parser import ParseError
    with pytest.raises(ParseError) as error:
        extract_with_llm("my best friend Meera is a doctor in Chennai", "You", TODAY, client)
    assert "apollo" in str(error.value)  # the AI's invented word is named for /health


def test_ai_subject_still_refuses_invented_people():
    assert ai_subject("Priya", SISTER, "You") is None
    assert ai_subject("your brother", SISTER, "You") is None  # no "my brother" was typed


def test_ai_sister_with_the_old_default_name():
    assert ai_subject("Richal's sister", SISTER, "Richal") == "Richal's sister"


def test_ai_fact_about_the_sister_is_stored_under_her(conn, monkeypatch):
    sentence = "my sister plays the violin every Sunday"
    client = FakeClient(reply(fact("your sister", "plays", "the violin every Sunday")))
    monkeypatch.setattr(llm, "make_client", lambda: client)
    [result] = service.chat(conn, sentence, use_llm=True)["results"]
    assert result["understood_by"] == "ai"
    assert result["memory"]["subject"] == "Your sister"


def test_the_prompt_says_to_keep_my_sister():
    client = FakeClient(reply(fact("my sister", "works_at", "TCS")))
    [parsed] = extract_with_llm(SISTER, "You", TODAY, client)
    assert parsed.subject == "Your sister"
    assert '"my sister"' in client.calls[0]["messages"][0]["content"]


# --- Notes (no pattern, no AI) --------------------------------------------------------
@pytest.mark.parametrize("sentence, expected", [
    ("my sister plays the violin every Sunday", "Your sister"),
    ("my little brother is so funny", "Your little brother"),
    ("my best friend Ravi loves cricket", "Ravi"),
    ("my dog sleeps all day", "Your dog"),
    ("I can't swim", "You"),
])
def test_notes_about_other_people_go_under_them(sentence, expected):
    assert notes.note_subject(sentence, "You") == expected


def test_a_note_about_the_sister_without_ai(conn):
    [result] = service.chat(conn, "my sister plays the violin every Sunday")["results"]
    assert result["understood_by"] == "note"
    assert result["memory"]["subject"] == "Your sister"
