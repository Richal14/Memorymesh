"""Private memory per visitor: storage-level tests (memorymesh/db.py).

Two visitors share one database file, but every query filters by `owner`,
so neither can see, change or erase the other's memories.
"""

import sqlite3

import pytest

from memorymesh import db, dependencies
from memorymesh.engine import add_fact
from memorymesh.models import Fact


@pytest.fixture
def path(tmp_path):
    """A database file both 'visitors' open."""
    return str(tmp_path / "shared.db")


def as_visitor(path, owner):
    """Open the shared database as one visitor."""
    return db.connect(path, owner=owner)


def test_each_visitor_sees_only_their_own_memories(path):
    alice, bob = as_visitor(path, "alice-0001"), as_visitor(path, "bob-00002")
    add_fact(alice, Fact("Richal", "lives_in", "Delhi", valid_from="2024-01-01"))
    add_fact(bob, Fact("Richal", "lives_in", "Mumbai", valid_from="2024-01-01"))

    assert [m.value for m in db.list_memories(alice)] == ["Delhi"]
    assert [m.value for m in db.list_memories(bob)] == ["Mumbai"]
    assert db.list_topics(alice) == [("Richal", "lives_in")]


def test_decisions_happen_inside_one_memory(path):
    alice, bob = as_visitor(path, "alice-0001"), as_visitor(path, "bob-00002")
    add_fact(alice, Fact("Richal", "lives_in", "Delhi", valid_from="2024-01-01"))
    # Bob's first fact about Richal is NEW for Bob, not a conflict with Alice's.
    result = add_fact(bob, Fact("Richal", "lives_in", "Pune", valid_from="2026-03-01"))
    assert result.decision.action == "ADD"
    assert db.list_conflicts(alice) == [] and db.list_conflicts(bob) == []

    # Alice's own update replaces only Alice's fact.
    update = add_fact(alice, Fact("Richal", "lives_in", "Goa", valid_from="2026-05-01"))
    assert update.decision.action == "REPLACE"
    assert [m.status for m in db.list_memories(bob)] == ["active"]


def test_get_by_id_cannot_reach_another_visitor(path):
    alice, bob = as_visitor(path, "alice-0001"), as_visitor(path, "bob-00002")
    memory_id = add_fact(alice, Fact("Richal", "likes", "chess")).memory_id
    assert db.get_memory(alice, memory_id) is not None
    assert db.get_memory(bob, memory_id) is None


def test_dependencies_and_reviews_are_private(path):
    alice, bob = as_visitor(path, "alice-0001"), as_visitor(path, "bob-00002")
    for conn in (alice, bob):
        add_fact(conn, Fact("Server A", "runs", "Python 3.11", valid_from="2025-01-01"))
        add_fact(conn, Fact("Library X", "requires", "Python 3.11", valid_from="2025-02-01",
                            depends_on=("Server A", "runs", "Python 3.11")))
    # Only Alice upgrades: only Alice gets a warning.
    upgrade = add_fact(alice, Fact("Server A", "runs", "Python 3.12", valid_from="2026-06-01"))
    assert len(upgrade.warnings) == 1
    assert len(dependencies.open_reviews_by_memory(alice)) == 1
    assert dependencies.open_reviews_by_memory(bob) == {}

    # Bob can't close Alice's review by guessing its id. (`with conn:` commits,
    # like the API does; otherwise Bob's open transaction would lock the file.)
    [review] = db.list_reviews(alice)
    with bob:
        assert db.resolve_review(bob, review.id, "2026-07-01", "nope") is False
    with alice:
        assert db.resolve_review(alice, review.id, "2026-07-01", "checked") is True


def test_clear_erases_only_your_memory(path):
    alice, bob = as_visitor(path, "alice-0001"), as_visitor(path, "bob-00002")
    add_fact(alice, Fact("Richal", "likes", "chess"))
    add_fact(bob, Fact("Richal", "likes", "tea"))
    db.clear_all(alice)
    assert db.list_memories(alice) == []
    assert [m.value for m in db.list_memories(bob)] == ["tea"]


def test_ids_never_repeat_while_others_still_have_memories(path):
    alice, bob = as_visitor(path, "alice-0001"), as_visitor(path, "bob-00002")
    first = add_fact(alice, Fact("Richal", "likes", "chess")).memory_id
    add_fact(bob, Fact("Richal", "likes", "tea"))
    db.clear_all(alice)
    again = add_fact(alice, Fact("Richal", "likes", "go")).memory_id
    assert again != first


def test_old_database_is_upgraded_and_stays_yours(path):
    # A database made before private memories existed (no `owner` column).
    raw = sqlite3.connect(path)
    raw.executescript("""
        CREATE TABLE memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT, subject TEXT NOT NULL COLLATE NOCASE,
            attribute TEXT NOT NULL, value TEXT NOT NULL, text TEXT NOT NULL DEFAULT '',
            context TEXT NOT NULL DEFAULT 'general', source TEXT NOT NULL DEFAULT 'user',
            confidence REAL NOT NULL, valid_from TEXT NOT NULL, valid_to TEXT,
            created_at TEXT NOT NULL, status TEXT NOT NULL);
        CREATE TABLE conflicts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, new_memory_id INTEGER NOT NULL,
            existing_memory_id INTEGER NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL,
            engine TEXT NOT NULL, created_at TEXT NOT NULL);
        INSERT INTO memories (subject, attribute, value, confidence, valid_from, created_at, status)
        VALUES ('Richal', 'lives_in', 'Delhi', 0.9, '2024-01-01', '2024-01-01T00:00:00', 'active');
    """)
    raw.close()

    conn = db.connect(path)  # upgrades the tables
    assert [m.value for m in db.list_memories(conn)] == ["Delhi"]   # still yours ("local")
    conn.owner = "visitor-123"
    assert db.list_memories(conn) == []                             # not someone else's
