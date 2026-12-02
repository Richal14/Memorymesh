"""PostgreSQL storage (the online version).

The first tests need no database: they check the small translation helpers.
The rest talk to a REAL PostgreSQL database and only run when
MEMORYMESH_TEST_DATABASE_URL is set (in your .env, never in the code). They use
a random visitor ID and erase what they wrote, so they're safe to run against
the Neon database the website uses.
"""

import os
import uuid

import pytest
from fastapi.testclient import TestClient

from memorymesh import config  # noqa: F401  (loads .env, so the setting below is seen)
from memorymesh.demo import DEMO_FACTS
from memorymesh.pg import Row, direct_url, to_pg

PG_URL = os.getenv("MEMORYMESH_TEST_DATABASE_URL", "").strip()
needs_pg = pytest.mark.skipif(not PG_URL, reason="set MEMORYMESH_TEST_DATABASE_URL to test PostgreSQL")


# --- No database needed ------------------------------------------------------
def test_placeholders_are_translated():
    assert to_pg("SELECT * FROM memories WHERE id = ? AND owner = ?") == \
        "SELECT * FROM memories WHERE id = %s AND owner = %s"


def test_row_works_like_sqlite_row():
    row = Row(["id", "value"], (7, "Pune"))
    assert row["value"] == "Pune" and row[0] == 7 and row[1] == "Pune"
    assert dict(row) == {"id": 7, "value": "Pune"}


def test_pooled_neon_address_becomes_direct():
    pooled = "postgresql://u:p@ep-cool-name-123-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require"
    assert direct_url(pooled) == \
        "postgresql://u:p@ep-cool-name-123.eu-central-1.aws.neon.tech/neondb?sslmode=require"


# --- A real PostgreSQL database ---------------------------------------------------
@pytest.fixture
def pg_conn():
    """A connection to the test schema, as a fresh random visitor; erased afterwards."""
    from memorymesh import db
    conn = db.connect(PG_URL, owner="pgtest-" + uuid.uuid4().hex[:12], space="test")
    try:
        yield conn
    finally:
        db.clear_all(conn)
        conn.close()


@needs_pg
def test_engine_works_on_postgres(pg_conn):
    from memorymesh import db
    from memorymesh.engine import add_fact
    from memorymesh.models import Fact

    first = add_fact(pg_conn, Fact("Richal", "lives_in", "Delhi", confidence=0.9, valid_from="2024-01-01"))
    second = add_fact(pg_conn, Fact("richal", "lives_in", "Pune", valid_from="2026-03-01"))
    assert second.decision.action == "REPLACE"  # "richal" = "Richal" (case-insensitive)
    old = db.get_memory(pg_conn, first.memory_id)
    assert old.status == "superseded" and old.valid_to.startswith("2026-03-01")
    assert old.confidence == 0.9  # DOUBLE PRECISION: no 0.899999976


@needs_pg
def test_failed_transaction_saves_nothing(pg_conn):
    from memorymesh import db
    from memorymesh.models import Fact

    with pytest.raises(RuntimeError):
        with pg_conn:
            db.insert_memory(pg_conn, Fact("Richal", "likes", "tea", valid_from="2024-01-01"),
                             "active", "2024-01-01T00:00:00")
            raise RuntimeError("boom")
    assert db.list_memories(pg_conn) == []


@needs_pg
def test_reconnects_after_the_database_drops_the_connection(pg_conn):
    from memorymesh import db

    pg_conn._raw.close()  # what Neon does to idle connections
    assert db.list_memories(pg_conn) == []


@needs_pg
def test_whole_demo_through_the_api_on_postgres():
    from api import create_app

    me = {"X-Visitor-Id": "pgtest-" + uuid.uuid4().hex[:12]}
    other = {"X-Visitor-Id": "pgtest-" + uuid.uuid4().hex[:12]}
    with TestClient(create_app(PG_URL)) as api:
        try:
            assert api.get("/health").json()["storage"] == "postgres"
            api.post("/reset?space=demo", headers=me)
            replies = [api.post("/demo/next", headers=me).json() for _ in DEMO_FACTS]
            assert replies[-1]["done"] and replies[-1]["result"]["warnings"]

            api.post("/demo/load", headers=me)
            answer = api.post("/compare", headers=me, json={"question": "Where does Richal live?"}).json()
            assert "Pune" in answer["memorymesh"]["answer"] and "Mumbai" in answer["naive"]["answer"]
            past = api.get("/topics?as_of=2025-06-01", headers=me).json()
            assert any(t["current"] == ["Delhi"] for t in past)

            # Private: the other visitor sees nothing of mine.
            assert api.get("/stats", headers=other).json()["remembered"] == 0
        finally:
            for who in (me, other):
                api.post("/reset", headers=who)
                api.post("/reset?space=demo", headers=who)


@needs_pg
def test_two_spaces_in_one_database_both_work():
    # Found on the live site: the second space (demo) couldn't see CITEXT,
    # which had been created inside the first space's schema.
    from memorymesh import db
    first = db.connect(PG_URL, owner="pgtest-" + uuid.uuid4().hex[:12], space="test")
    second = db.connect(PG_URL, owner="pgtest-" + uuid.uuid4().hex[:12], space="test_two")
    try:
        assert db.list_memories(first) == [] and db.list_memories(second) == []
    finally:
        for conn in (first, second):
            db.clear_all(conn)
            conn.close()
