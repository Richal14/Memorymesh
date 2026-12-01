"""Tests for dependency relationships (memorymesh/dependencies.py + engine hook)."""

import pytest

from memorymesh import db, dependencies
from memorymesh.engine import add_fact
from memorymesh.models import Fact


@pytest.fixture
def conn():
    """A fresh in-memory database for each test."""
    connection = db.connect(":memory:")
    yield connection
    connection.close()


def server(value, when):
    """A fact about what Server A runs."""
    return Fact("Server A", "runs", value, valid_from=when)


def library_needs(value, on=("Server A", "runs")):
    """'Library X needs <value> on Server A'."""
    return Fact("Library X", "requires", value, valid_from="2026-01-01",
                depends_on=(on[0], on[1], value))


def open_reasons(conn):
    """{memory id: reason} for open reviews."""
    return dependencies.open_reviews_by_memory(conn)


# --- The main story ----------------------------------------------------------------

def test_upgrade_flags_dependent_fact_with_plain_warning(conn):
    add_fact(conn, server("Python 3.11", "2025-01-01"))
    lib = add_fact(conn, library_needs("Python 3.11"))
    assert lib.warnings == []                      # everything fine so far

    upgrade = add_fact(conn, server("Python 3.12", "2026-06-01"))
    assert upgrade.decision.action == "REPLACE"
    [notice] = upgrade.warnings
    assert notice.memory_id == lib.memory_id
    assert notice.message == ("⚠️ Library X may break on Server A after the upgrade to "
                              "Python 3.12 (it needs Python 3.11).")
    assert open_reasons(conn) == {lib.memory_id: notice.message}


def test_changing_back_resolves_the_review(conn):
    add_fact(conn, server("Python 3.11", "2025-01-01"))
    lib = add_fact(conn, library_needs("Python 3.11"))
    add_fact(conn, server("Python 3.12", "2026-06-01"))
    back = add_fact(conn, server("Python 3.11", "2026-07-01"))

    assert back.warnings == []
    assert open_reasons(conn) == {}
    [review] = db.list_reviews(conn)               # resolved, not deleted
    assert review.memory_id == lib.memory_id
    assert review.resolution == "back to Python 3.11"


def test_dependency_already_broken_warns_at_once(conn):
    add_fact(conn, server("Python 3.12", "2025-01-01"))
    lib = add_fact(conn, library_needs("Python 3.11"))
    [notice] = lib.warnings
    assert notice.message == ("⚠️ Library X may break on Server A: it needs Python 3.11, "
                              "but Server A runs Python 3.12.")


def test_more_detail_still_counts_as_compatible(conn):
    add_fact(conn, server("Python 3.11", "2025-01-01"))
    add_fact(conn, library_needs("Python 3.11"))
    refined = add_fact(conn, server("Python 3.11 with security patches", "2026-02-01"))
    assert refined.decision.action == "MODIFY"
    assert refined.warnings == []


def test_value_only_dependency_finds_its_topic(conn):
    add_fact(conn, Fact("Richal", "lives_in", "Delhi", valid_from="2024-01-01"))
    gym = add_fact(conn, Fact("Richal's gym pass", "requires", "Delhi",
                              valid_from="2024-02-01", depends_on=(None, None, "Delhi")))
    [dependency] = db.list_dependencies(conn)
    assert (dependency.on_subject, dependency.on_attribute) == ("Richal", "lives_in")

    move = add_fact(conn, Fact("Richal", "lives_in", "Pune", valid_from="2026-03-01"))
    [notice] = move.warnings
    assert notice.memory_id == gym.memory_id
    assert notice.message == ("⚠️ Richal's gym pass needs Delhi, but Richal now lives in Pune. "
                              "Please review.")


def test_value_only_dependency_with_nothing_to_link(conn):
    lib = add_fact(conn, Fact("Library X", "requires", "Python 3.11",
                              depends_on=(None, None, "Python 3.11")))
    assert lib.warnings == []
    assert db.list_dependencies(conn) == []


def test_dependency_without_expected_value_warns_on_any_change(conn):
    add_fact(conn, Fact("Richal", "lives_in", "Delhi", valid_from="2024-01-01"))
    add_fact(conn, Fact("Richal's commute", "depends_on", "where Richal lives",
                        valid_from="2024-02-01", depends_on=("Richal", "lives_in", None)))
    move = add_fact(conn, Fact("Richal", "lives_in", "Pune", valid_from="2026-03-01"))
    [notice] = move.warnings
    assert notice.message == ("⚠️ Richal's commute depends on where Richal lives, and where "
                              "Richal lives just changed to Pune. Please review.")


def test_replacing_the_dependent_fact_settles_its_review(conn):
    add_fact(conn, server("Python 3.11", "2025-01-01"))
    add_fact(conn, library_needs("Python 3.11"))
    add_fact(conn, server("Python 3.12", "2026-06-01"))
    assert len(open_reasons(conn)) == 1

    # The library is updated: it now needs 3.12, which matches. No warnings left.
    newer = add_fact(conn, Fact("Library X", "requires", "Python 3.12", valid_from="2026-07-01",
                                depends_on=("Server A", "runs", "Python 3.12")))
    assert newer.decision.action == "REPLACE"
    assert newer.warnings == []
    assert open_reasons(conn) == {}


def test_only_one_open_review_per_fact(conn):
    add_fact(conn, server("Python 3.11", "2025-01-01"))
    lib = add_fact(conn, library_needs("Python 3.11"))
    add_fact(conn, server("Python 3.12", "2026-06-01"))
    add_fact(conn, server("Python 3.13", "2026-09-01"))
    assert list(open_reasons(conn)) == [lib.memory_id]
    assert "Python 3.13" in open_reasons(conn)[lib.memory_id]
    assert len(db.list_reviews(conn)) == 2         # the older one is resolved, not deleted


def test_rejected_fact_creates_no_dependency(conn):
    add_fact(conn, server("Python 3.11", "2025-01-01"))
    add_fact(conn, library_needs("Python 3.11"))
    add_fact(conn, library_needs("Python 3.11"))   # duplicate -> REJECT
    assert len(db.list_dependencies(conn)) == 1


def test_clear_all_removes_dependencies_and_reviews(conn):
    add_fact(conn, server("Python 3.11", "2025-01-01"))
    add_fact(conn, library_needs("Python 3.11"))
    add_fact(conn, server("Python 3.12", "2026-06-01"))
    db.clear_all(conn)
    assert db.list_dependencies(conn) == [] and db.list_reviews(conn) == []


# --- Helpers -------------------------------------------------------------------------

@pytest.mark.parametrize(
    "old, new, word",
    [
        ("Python 3.11", "Python 3.12", "upgrade"),
        ("Python 3.12", "Python 3.9", "downgrade"),
        ("Python 3.11", "Ubuntu 24.04", "change"),
        ("Delhi", "Pune", "change"),
        (None, "Python 3.12", "change"),
    ],
)
def test_change_word(old, new, word):
    assert dependencies.change_word(old, new) == word
