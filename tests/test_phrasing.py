"""Tests for the plain-English wording (memorymesh/phrasing.py).

The UI promises: no jargon. These tests check the words people actually see.
"""

from memorymesh import db, phrasing
from memorymesh.demo import DEMO_FACTS
from memorymesh.engine import add_fact
from memorymesh.models import Fact


def fact(attribute, value, **kwargs):
    """A Fact about Richal."""
    return Fact("Richal", attribute, value, **kwargs)


def test_topic_titles():
    assert phrasing.topic_title("Richal", "lives_in") == "Where Richal lives"
    assert phrasing.topic_title("Server A", "python_version") == "Server A's python version"
    assert phrasing.topic_title("James", "diet") == "James' diet"


def test_sentences():
    assert phrasing.sentence(fact("lives_in", "Pune")) == "Richal lives in Pune"
    assert phrasing.sentence(fact("lives_in", "Pune"), now=True) == "Richal now lives in Pune"
    assert phrasing.sentence(fact("drinks", "coffee", context="work")) == "Richal drinks coffee at work"
    assert phrasing.sentence(fact("diet", "eats meat")) == "Richal eats meat"
    assert phrasing.sentence(fact("diet", "vegetarian")) == "Richal is vegetarian"
    server = Fact("Server A", "python_version", "3.12")
    assert phrasing.sentence(server, now=True) == "Server A's python version is now 3.12"


def test_friendly_date():
    assert phrasing.friendly_date("2026-03-01") == "Mar 2026"
    assert phrasing.friendly_date("2026-03-01T10:00:00") == "Mar 2026"
    assert phrasing.friendly_date(None) == ""


def test_braces_in_user_text_are_safe():
    assert phrasing.sentence(fact("lives_in", "{v}")) == "Richal lives in {v}"


def demo_cards():
    """Play the whole demo and return the card for every fact."""
    conn = db.connect(":memory:")
    cards = []
    for f in DEMO_FACTS:
        result = add_fact(conn, f)
        d = result.decision
        new = db.get_memory(conn, result.memory_id)
        old = db.get_memory(conn, d.related_memory_id) if d.related_memory_id else None
        cards.append(phrasing.result_card(d.action, new, old, d.reason, d.engine))
    conn.close()
    return cards


def test_demo_cards_use_plain_english_and_right_colours():
    cards = demo_cards()
    colours = [c.colour for c in cards]
    assert colours == [
        "green", "green", "red",      # new, updated, ignored (outdated)
        "green", "green",             # new, more detail
        "green", "blue",              # new, kept both
        "green", "red",               # new, ignored (weaker source)
        "green", "blue", "grey",      # new, kept both, already known
        "green", "green", "green",    # server, library, server upgraded
    ]
    assert cards[1].title == "Updated: Richal now lives in Pune."
    assert cards[1].detail == "“Delhi” is moved to history."
    assert cards[2].detail == "Why: Older than what I know (since Mar 2026)."
    assert "less reliable than you" in cards[8].detail
    assert cards[11].title.startswith("Already known")

    # No raw attribute names or rule jargon anywhere.
    for card in cards:
        text = card.title + card.detail
        for jargon in ("lives_in", "works_at", "supersede", "REPLACE", "strength", "#"):
            assert jargon not in text


def test_timeline_reads_oldest_to_newest():
    conn = db.connect(":memory:")
    for f in DEMO_FACTS[:3]:  # Delhi, Pune, Mumbai (outdated)
        add_fact(conn, f)
    history = db.history(conn, "Richal", "lives_in")
    memories = {m.id: m for m in db.list_memories(conn)}
    conflicts = {c.new_memory_id: c for c in db.list_conflicts(conn)}
    lines = phrasing.timeline(history, conflicts, memories)
    conn.close()

    assert [(l.state, l.value) for l in lines] == [
        ("rejected", "Mumbai"), ("old", "Delhi"), ("current", "Pune"),
    ]
    assert lines[1].note == "Jan 2024 – Mar 2026"
    assert lines[2].note.startswith("since Mar 2026")
    assert lines[0].note.startswith("ignored: older than")


def test_graph_has_a_box_per_memory_and_arrow_per_decision():
    conn = db.connect(":memory:")
    for f in DEMO_FACTS:
        add_fact(conn, f)
    decisions = db.list_conflicts(conn)
    dot = phrasing.graph_dot(db.list_memories(conn), decisions)
    conn.close()
    assert dot.startswith("digraph")
    assert dot.count("fillcolor") == len(DEMO_FACTS)
    assert dot.count("->") == len(decisions) == 8
    assert '"Where Richal lives"' in dot
