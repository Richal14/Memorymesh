"""End-to-end tests for engine.add_fact() against a throwaway database.

Each test gets a fresh in-memory SQLite database from the `conn` fixture, so
tests never touch your real data and never affect each other.
"""

import pytest

from memorymesh import db
from memorymesh.engine import add_fact
from memorymesh.models import (
    ACTIVE, ADD, COEXIST, MODIFY, REJECT, REJECTED, REPLACE, SUPERSEDED, Fact,
)


@pytest.fixture
def conn():
    """A fresh in-memory database for each test (a pytest "fixture")."""
    connection = db.connect(":memory:")
    yield connection        # the test runs here
    connection.close()      # cleanup after the test


def fact(attribute="lives_in", value="Delhi", **kwargs):
    """Build a Fact about Richal with a short call."""
    return Fact(subject="Richal", attribute=attribute, value=value, **kwargs)


def test_first_fact_is_added_and_active(conn):
    result = add_fact(conn, fact(valid_from="2025-01-01"))

    assert result.decision.action == ADD
    memory = db.get_memory(conn, result.memory_id)
    assert memory.status == ACTIVE
    assert memory.valid_to is None
    assert db.list_conflicts(conn) == []  # ADD has nothing to conflict with


def test_missing_valid_from_defaults_to_now(conn):
    result = add_fact(conn, fact())
    assert db.get_memory(conn, result.memory_id).valid_from  # filled in


def test_replace_closes_old_memory_and_keeps_history(conn):
    old = add_fact(conn, fact(value="Delhi", valid_from="2025-01-01"))
    new = add_fact(conn, fact(value="Pune", valid_from="2026-03-01",
                              text="I moved to Pune in March 2026"))

    assert new.decision.action == REPLACE

    old_memory = db.get_memory(conn, old.memory_id)
    assert old_memory.status == SUPERSEDED
    assert old_memory.valid_to == "2026-03-01"   # stopped being true then

    # Only Pune is still active, but both rows are kept.
    active = db.find_active(conn, "Richal", "lives_in")
    assert [m.value for m in active] == ["Pune"]
    assert [m.value for m in db.history(conn, "Richal", "lives_in")] == ["Delhi", "Pune"]

    # The decision is logged with its reason and engine.
    [conflict] = db.list_conflicts(conn)
    assert conflict.decision == REPLACE
    assert conflict.new_memory_id == new.memory_id
    assert conflict.existing_memory_id == old.memory_id
    assert conflict.engine == "rules"
    assert conflict.reason


def test_modify_supersedes_without_end_date(conn):
    old = add_fact(conn, fact(attribute="works_at", value="Infosys",
                              valid_from="2025-01-01"))
    new = add_fact(conn, fact(attribute="works_at", value="Infosys as a data analyst",
                              valid_from="2026-03-01"))

    assert new.decision.action == MODIFY
    old_memory = db.get_memory(conn, old.memory_id)
    assert old_memory.status == SUPERSEDED
    assert old_memory.valid_to is None   # still true, just less detailed


def test_coexist_keeps_both_active(conn):
    add_fact(conn, fact(attribute="likes", value="tea", valid_from="2025-01-01"))
    result = add_fact(conn, fact(attribute="likes", value="coffee",
                                 valid_from="2026-03-01"))

    assert result.decision.action == COEXIST
    active = db.find_active(conn, "Richal", "likes")
    assert sorted(m.value for m in active) == ["coffee", "tea"]


def test_reject_stores_new_fact_but_leaves_old_untouched(conn):
    old = add_fact(conn, fact(attribute="diet", value="vegetarian",
                              confidence=0.95, valid_from="2025-01-01"))
    new = add_fact(conn, fact(attribute="diet", value="eats meat",
                              source="chat_inference", confidence=0.3,
                              valid_from="2026-03-01"))

    assert new.decision.action == REJECT
    assert db.get_memory(conn, new.memory_id).status == REJECTED
    assert db.get_memory(conn, old.memory_id).status == ACTIVE
    assert db.list_conflicts(conn)[0].decision == REJECT


def test_subject_matching_ignores_case(conn):
    add_fact(conn, fact(value="Delhi", valid_from="2025-01-01"))
    result = add_fact(conn, Fact(subject="RICHAL", attribute="lives_in",
                                 value="Pune", valid_from="2026-03-01"))
    assert result.decision.action == REPLACE


def test_memories_are_never_deleted(conn):
    # Four different decisions in a row; every fact must still be stored.
    add_fact(conn, fact(value="Delhi", valid_from="2025-01-01"))      # ADD
    add_fact(conn, fact(value="Pune", valid_from="2026-03-01"))       # REPLACE
    add_fact(conn, fact(value="pune", valid_from="2026-04-01"))       # REJECT (duplicate)
    add_fact(conn, fact(value="Mumbai", valid_from="2020-01-01"))     # REJECT (outdated)

    assert len(db.list_memories(conn)) == 4
    assert len(db.list_memories(conn, status=ACTIVE)) == 1


def test_database_file_is_created_on_disk(tmp_path):
    # tmp_path is a temporary folder pytest makes (and cleans up) for us.
    path = tmp_path / "nested" / "memorymesh.db"
    connection = db.connect(str(path))
    add_fact(connection, fact(valid_from="2025-01-01"))
    connection.close()
    assert path.exists()
