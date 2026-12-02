"""Notes: sentences that fit no fact pattern are kept as typed, and still checked.

No AI key here: this is what happens offline.
"""

import pytest

from memorymesh import db, notes, service
from memorymesh.models import ADD, COEXIST, MODIFY, REJECT, REPLACE, Fact, Memory
from memorymesh.rules import NOTE, decide, note_words, opposite


def note(id_, value, source="user", confidence=0.9, valid_from="2026-01-01"):
    """An existing note memory."""
    return Memory(id=id_, subject="Riya", attribute=NOTE, value=value, text=value,
                  context="general", source=source, confidence=confidence,
                  valid_from=valid_from, valid_to=None, created_at=valid_from, status="active")


def new_note(value, source="user", confidence=0.9, valid_from="2026-02-01"):
    """A new note fact."""
    return Fact("Riya", NOTE, value, context="general", source=source,
                confidence=confidence, valid_from=valid_from)


# --- Word helpers ----------------------------------------------------------------
def test_note_words_ignore_small_words_and_spot_negation():
    assert note_words("Riya isn't a good girl!") == ({"riya", "good", "girl"}, True)
    assert note_words("riya is a good girl") == ({"riya", "good", "girl"}, False)


@pytest.mark.parametrize("old, new, expected", [
    ("Riya is a good girl", "Riya is a bad girl", True),       # opposite words
    ("Riya is kind", "Riya is not kind", True),                # negation
    ("Riya isn't kind", "Riya is kind", True),                 # contraction
    ("Riya is kind", "Riya plays the violin", False),          # just different
    ("Riya is a good girl", "Riya is a good student", False),  # not opposites
])
def test_opposites(old, new, expected):
    assert bool(opposite(old, new)) is expected


# --- The conflict engine on notes ----------------------------------------------------
def test_first_note_is_added():
    assert decide(new_note("Riya is a good girl"), []).action == ADD


def test_same_words_are_a_duplicate():
    decision = decide(new_note("RIYA is a good girl!!"), [note(1, "riya is a good girl")])
    assert decision.action == REJECT and "Duplicate" in decision.reason


def test_opposite_note_replaces_the_old_one():
    decision = decide(new_note("Riya is a bad girl"), [note(1, "Riya is a good girl")])
    assert decision.action == REPLACE and decision.related_memory_id == 1
    assert "opposites" in decision.reason


def test_opposite_note_from_a_weak_source_is_ignored():
    decision = decide(new_note("Riya is not kind", source="unknown", confidence=0.5),
                      [note(1, "Riya is kind")])
    assert decision.action == REJECT and "Weaker evidence" in decision.reason


def test_older_opposite_note_is_ignored():
    decision = decide(new_note("Riya is not kind", valid_from="2025-01-01"), [note(1, "Riya is kind")])
    assert decision.action == REJECT and "Outdated" in decision.reason


def test_more_words_add_detail():
    decision = decide(new_note("Riya is a good girl at school"), [note(1, "Riya is a good girl")])
    assert decision.action == MODIFY


def test_different_notes_are_kept_side_by_side():
    decision = decide(new_note("Riya plays the violin"), [note(1, "Riya is kind")])
    assert decision.action == COEXIST


# --- Who a note is about, and what isn't worth storing --------------------------------
@pytest.mark.parametrize("text, subject", [
    ("riya is a good girl", "Riya"),
    ("Riya plays the violin beautifully", "Riya"),
    ("Mumbai trains are crowded", "Mumbai trains"),
    ("Server A crashed yesterday", "Server A"),
    ("I can't swim", "Richal"),
    ("It rained a lot", "Richal"),  # a pronoun: filed under the speaker
])
def test_note_subject(text, subject):
    assert notes.note_subject(text, "Richal") == subject


@pytest.mark.parametrize("text", ["hi", "Thanks!", "lol what", "ok cool", "hey"])
def test_filler_is_not_stored(text):
    assert notes.is_filler(text)


def test_real_sentences_are_not_filler():
    assert not notes.is_filler("riya is a good girl")


# --- The whole chat flow, offline -------------------------------------------------------
@pytest.fixture
def conn():
    return db.connect(":memory:")


def test_any_sentence_is_stored_and_explained(conn):
    reply = service.chat(conn, "riya is a good girl")
    [result] = reply["results"]
    assert result["understood_by"] == "note"
    assert result["read_by"] == "Kept as a note: no fact pattern fitted"
    assert result["card"]["title"] == "Noted: “riya is a good girl”."
    assert result["topic"]["title"] == "Notes about Riya"
    assert reply["not_understood"] == []


def test_notes_are_checked_for_repeats_and_contradictions(conn):
    service.chat(conn, "riya is a good girl")
    repeat = service.chat(conn, "Riya is a good girl!")["results"][0]
    assert repeat["decision"]["action"] == REJECT and repeat["card"]["colour"] == "grey"
    flip = service.chat(conn, "Riya is a bad girl")["results"][0]
    assert flip["decision"]["action"] == REPLACE
    assert "contradicts the older note" in flip["card"]["detail"]


def test_known_patterns_still_use_the_built_in_rules(conn):
    [result] = service.chat(conn, "I live in Pune")["results"]
    assert result["understood_by"] == "rules" and result["memory"]["attribute"] == "lives_in"


def test_never_says_it_could_not_turn_it_into_a_fact(conn):
    for message in ["riya is a good girl", "lol what", "hi", "The sky looks strange today",
                    "I don't drink coffee anymore", "Server A crashed yesterday"]:
        assert "couldn't turn" not in str(service.chat(conn, message))
