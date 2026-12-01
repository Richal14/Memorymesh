"""SQLite storage: creating tables and reading/writing memories and conflicts.

All SQL lives in this file, so the rest of the code never has to think about
databases. Every query uses "?" placeholders: sqlite3 fills them in safely,
which prevents SQL injection and quoting bugs.
"""

import sqlite3
from pathlib import Path

from memorymesh.models import ACTIVE, Conflict, Dependency, Fact, Memory, Review

# CREATE TABLE IF NOT EXISTS is safe to run on every start: it does nothing
# when the table is already there.
SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    subject     TEXT NOT NULL COLLATE NOCASE,  -- NOCASE: "Richal" = "richal"
    attribute   TEXT NOT NULL,
    value       TEXT NOT NULL,
    text        TEXT NOT NULL DEFAULT '',
    context     TEXT NOT NULL DEFAULT 'general',
    source      TEXT NOT NULL DEFAULT 'user',
    confidence  REAL NOT NULL,
    valid_from  TEXT NOT NULL,   -- ISO-8601 date/time the fact became true
    valid_to    TEXT,            -- NULL means "still true"
    created_at  TEXT NOT NULL,   -- when MemoryMesh learned it
    status      TEXT NOT NULL    -- active / superseded / rejected
);

CREATE TABLE IF NOT EXISTS conflicts (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    new_memory_id       INTEGER NOT NULL REFERENCES memories(id),
    existing_memory_id  INTEGER NOT NULL REFERENCES memories(id),
    decision            TEXT NOT NULL,   -- REPLACE / MODIFY / COEXIST / REJECT
    reason              TEXT NOT NULL,
    engine              TEXT NOT NULL,   -- rules / llm
    created_at          TEXT NOT NULL
);

-- An index makes "find memories about this subject + attribute" fast.
CREATE INDEX IF NOT EXISTS idx_memories_lookup
    ON memories (subject, attribute, status);

-- Dependency relationships: memory `memory_id` relies on a TOPIC (subject +
-- attribute), not on one memory, because the topic's current memory changes.
-- Example: "Library X needs Python 3.11 on Server A" relies on
-- ("Server A", "runs") and expects "Python 3.11".
CREATE TABLE IF NOT EXISTS dependencies (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    memory_id       INTEGER NOT NULL REFERENCES memories(id),
    on_subject      TEXT NOT NULL COLLATE NOCASE,
    on_attribute    TEXT NOT NULL,
    expected_value  TEXT,          -- NULL = any change to the topic matters
    created_at      TEXT NOT NULL
);

-- "Needs review" flags. Like memories, they are never deleted: a fixed one
-- gets resolved_at + a resolution, so the history stays readable.
CREATE TABLE IF NOT EXISTS reviews (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    memory_id     INTEGER NOT NULL REFERENCES memories(id),
    caused_by_id  INTEGER REFERENCES memories(id),
    reason        TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    resolved_at   TEXT,            -- NULL = still open
    resolution    TEXT
);

CREATE INDEX IF NOT EXISTS idx_dependencies_topic
    ON dependencies (on_subject, on_attribute);
"""


def connect(path: str = "data/memorymesh.db") -> sqlite3.Connection:
    """Open (or create) the database at `path` and make sure the tables exist.

    Pass ":memory:" for a throwaway database that lives only in RAM; the tests
    use this so they never touch your real data.
    """
    if path != ":memory:":
        # sqlite3 can create the file, but not missing folders like "data/".
        Path(path).parent.mkdir(parents=True, exist_ok=True)

    # check_same_thread=False lets Streamlit reuse one connection across reruns.
    conn = sqlite3.connect(path, check_same_thread=False)
    # Row lets us read columns by name: row["value"] instead of row[3].
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def _row_to_memory(row: sqlite3.Row) -> Memory:
    """Turn a database row into a Memory dataclass."""
    return Memory(**dict(row))


def _row_to_conflict(row: sqlite3.Row) -> Conflict:
    """Turn a database row into a Conflict dataclass."""
    return Conflict(**dict(row))


def insert_memory(
    conn: sqlite3.Connection, fact: Fact, status: str, created_at: str
) -> int:
    """Save a fact as a new memory row and return its new id.

    `fact.valid_from` must already be filled in (the engine does this).
    """
    cursor = conn.execute(
        """
        INSERT INTO memories
            (subject, attribute, value, text, context, source, confidence,
             valid_from, valid_to, created_at, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
        """,
        (
            fact.subject, fact.attribute, fact.value, fact.text, fact.context,
            fact.source, fact.confidence, fact.valid_from, created_at, status,
        ),
    )
    return cursor.lastrowid


def get_memory(conn: sqlite3.Connection, memory_id: int) -> Memory | None:
    """Return one memory by id, or None if it does not exist."""
    row = conn.execute("SELECT * FROM memories WHERE id = ?", (memory_id,)).fetchone()
    return _row_to_memory(row) if row else None


def find_active(conn: sqlite3.Connection, subject: str, attribute: str) -> list[Memory]:
    """Return active memories with the same subject and attribute (oldest first)."""
    rows = conn.execute(
        """
        SELECT * FROM memories
        WHERE subject = ? AND attribute = ? AND status = ?
        ORDER BY valid_from, id
        """,
        (subject, attribute, ACTIVE),
    ).fetchall()
    return [_row_to_memory(r) for r in rows]


def close_memory(
    conn: sqlite3.Connection, memory_id: int, status: str, valid_to: str | None
) -> None:
    """Retire a memory WITHOUT deleting it: change its status and end date.

    Keeping the row means we can always show the full history of a fact.
    """
    conn.execute(
        "UPDATE memories SET status = ?, valid_to = ? WHERE id = ?",
        (status, valid_to, memory_id),
    )


def insert_conflict(
    conn: sqlite3.Connection,
    new_memory_id: int,
    existing_memory_id: int,
    decision: str,
    reason: str,
    engine: str,
    created_at: str,
) -> int:
    """Log a decision that links a new memory to an existing one; return its id."""
    cursor = conn.execute(
        """
        INSERT INTO conflicts
            (new_memory_id, existing_memory_id, decision, reason, engine, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (new_memory_id, existing_memory_id, decision, reason, engine, created_at),
    )
    return cursor.lastrowid


def list_memories(conn: sqlite3.Connection, status: str | None = None) -> list[Memory]:
    """Return all memories (newest first), optionally only those with one status."""
    if status is None:
        rows = conn.execute("SELECT * FROM memories ORDER BY id DESC").fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM memories WHERE status = ? ORDER BY id DESC", (status,)
        ).fetchall()
    return [_row_to_memory(r) for r in rows]


def list_conflicts(conn: sqlite3.Connection) -> list[Conflict]:
    """Return every logged decision, newest first."""
    rows = conn.execute("SELECT * FROM conflicts ORDER BY id DESC").fetchall()
    return [_row_to_conflict(r) for r in rows]


def list_topics(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    """Return every distinct (subject, attribute) pair, for the history picker."""
    rows = conn.execute(
        "SELECT DISTINCT subject, attribute FROM memories ORDER BY subject, attribute"
    ).fetchall()
    return [(r["subject"], r["attribute"]) for r in rows]


def clear_all(conn: sqlite3.Connection) -> None:
    """Erase ALL memories and decisions. Only for the app's "Reset" button.

    This is the one place that deletes data. Normal operation never deletes;
    it closes memories instead (see close_memory).
    """
    with conn:
        # Tables that point at memories go first.
        conn.execute("DELETE FROM reviews")
        conn.execute("DELETE FROM dependencies")
        conn.execute("DELETE FROM conflicts")
        conn.execute("DELETE FROM memories")
        # Restart id numbering at 1 so a fresh demo reads nicely.
        conn.execute(
            "DELETE FROM sqlite_sequence WHERE name IN "
            "('memories', 'conflicts', 'dependencies', 'reviews')"
        )


def history(conn: sqlite3.Connection, subject: str, attribute: str) -> list[Memory]:
    """Return every memory ever stored for a subject + attribute, oldest first.

    Includes superseded and rejected ones, so you can see how a fact changed.
    """
    rows = conn.execute(
        """
        SELECT * FROM memories
        WHERE subject = ? AND attribute = ?
        ORDER BY valid_from, id
        """,
        (subject, attribute),
    ).fetchall()
    return [_row_to_memory(r) for r in rows]


# ---------------------------------------------------------------------------
# Dependencies and reviews
# ---------------------------------------------------------------------------
def insert_dependency(
    conn: sqlite3.Connection,
    memory_id: int,
    on_subject: str,
    on_attribute: str,
    expected_value: str | None,
    created_at: str,
) -> int:
    """Record that memory `memory_id` relies on the topic (on_subject, on_attribute)."""
    cursor = conn.execute(
        """
        INSERT INTO dependencies
            (memory_id, on_subject, on_attribute, expected_value, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (memory_id, on_subject, on_attribute, expected_value, created_at),
    )
    return cursor.lastrowid


def dependencies_on(conn: sqlite3.Connection, subject: str, attribute: str) -> list[Dependency]:
    """Every dependency that relies on this topic (oldest first)."""
    rows = conn.execute(
        "SELECT * FROM dependencies WHERE on_subject = ? AND on_attribute = ? ORDER BY id",
        (subject, attribute),
    ).fetchall()
    return [Dependency(**dict(r)) for r in rows]


def list_dependencies(conn: sqlite3.Connection) -> list[Dependency]:
    """Every dependency ever recorded (oldest first)."""
    rows = conn.execute("SELECT * FROM dependencies ORDER BY id").fetchall()
    return [Dependency(**dict(r)) for r in rows]


def insert_review(
    conn: sqlite3.Connection,
    memory_id: int,
    caused_by_id: int | None,
    reason: str,
    created_at: str,
) -> int:
    """Flag a memory as "needs review", with a plain-English reason."""
    cursor = conn.execute(
        "INSERT INTO reviews (memory_id, caused_by_id, reason, created_at) VALUES (?, ?, ?, ?)",
        (memory_id, caused_by_id, reason, created_at),
    )
    return cursor.lastrowid


def list_reviews(conn: sqlite3.Connection, open_only: bool = False) -> list[Review]:
    """Every review (newest first), or only the ones still open."""
    query = "SELECT * FROM reviews"
    if open_only:
        query += " WHERE resolved_at IS NULL"
    rows = conn.execute(query + " ORDER BY id DESC").fetchall()
    return [Review(**dict(r)) for r in rows]


def resolve_reviews(
    conn: sqlite3.Connection, memory_id: int, resolved_at: str, resolution: str
) -> int:
    """Close every open review on one memory. Returns how many were closed."""
    cursor = conn.execute(
        """
        UPDATE reviews SET resolved_at = ?, resolution = ?
        WHERE memory_id = ? AND resolved_at IS NULL
        """,
        (resolved_at, resolution, memory_id),
    )
    return cursor.rowcount


def resolve_review(
    conn: sqlite3.Connection, review_id: int, resolved_at: str, resolution: str
) -> bool:
    """Close one open review by id. Returns False if it was missing or already closed."""
    cursor = conn.execute(
        "UPDATE reviews SET resolved_at = ?, resolution = ? WHERE id = ? AND resolved_at IS NULL",
        (resolved_at, resolution, review_id),
    )
    return cursor.rowcount == 1
