"""Storage: creating tables and reading/writing memories and conflicts.

Locally this is a SQLite file. Online (when the location is a PostgreSQL
address, e.g. DATABASE_URL on the server) it is PostgreSQL: see pg.py, whose
connection behaves like SQLite's, so every function below works with both.

All SQL lives in this file, so the rest of the code never has to think about
databases. Every query uses "?" placeholders: sqlite3 fills them in safely,
which prevents SQL injection and quoting bugs.

Private memories: every row has an `owner` (a visitor's anonymous browser ID,
or "local" when you run it yourself). The connection remembers whose memory
it is working on (`conn.owner`), and EVERY query below filters by it, so one
visitor can never see, change or erase another visitor's memories.
"""

import sqlite3
from pathlib import Path

from memorymesh.models import ACTIVE, Conflict, Dependency, Fact, Memory, Review

LOCAL_OWNER = "local"  # whose memory it is when no visitor ID is given
TABLES = ("memories", "conflicts", "dependencies", "reviews")

# CREATE TABLE IF NOT EXISTS is safe to run on every start: it does nothing
# when the table is already there.
SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    owner       TEXT NOT NULL DEFAULT 'local',  -- whose private memory this is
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
    owner               TEXT NOT NULL DEFAULT 'local',
    new_memory_id       INTEGER NOT NULL REFERENCES memories(id),
    existing_memory_id  INTEGER NOT NULL REFERENCES memories(id),
    decision            TEXT NOT NULL,   -- REPLACE / MODIFY / COEXIST / REJECT
    reason              TEXT NOT NULL,
    engine              TEXT NOT NULL,   -- rules / llm
    created_at          TEXT NOT NULL
);

-- Dependency relationships: memory `memory_id` relies on a TOPIC (subject +
-- attribute), not on one memory, because the topic's current memory changes.
-- Example: "Library X needs Python 3.11 on Server A" relies on
-- ("Server A", "runs") and expects "Python 3.11".
CREATE TABLE IF NOT EXISTS dependencies (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    owner           TEXT NOT NULL DEFAULT 'local',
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
    owner         TEXT NOT NULL DEFAULT 'local',
    memory_id     INTEGER NOT NULL REFERENCES memories(id),
    caused_by_id  INTEGER REFERENCES memories(id),
    reason        TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    resolved_at   TEXT,            -- NULL = still open
    resolution    TEXT
);
"""

# Indexes make the common lookups fast. They mention `owner`, so they are
# created AFTER old databases have been given that column (see connect()).
INDEXES = """
CREATE INDEX IF NOT EXISTS idx_memories_owner_lookup
    ON memories (owner, subject, attribute, status);
CREATE INDEX IF NOT EXISTS idx_dependencies_owner_topic
    ON dependencies (owner, on_subject, on_attribute);
"""


class Connection(sqlite3.Connection):
    """A SQLite connection that also knows WHOSE memory it is working on."""

    owner: str = LOCAL_OWNER


def is_postgres(location: str) -> bool:
    """True when `location` is a PostgreSQL address instead of a SQLite file path."""
    return location.startswith(("postgres://", "postgresql://"))


def connect(path: str = "data/memorymesh.db", owner: str = LOCAL_OWNER,
            space: str = "main") -> Connection:
    """Open (or create) the database at `path` and make sure the tables exist.

    Pass ":memory:" for a throwaway database that lives only in RAM; the tests
    use this so they never touch your real data. `owner` picks whose private
    memory to use (it can be changed later by setting `conn.owner`).

    `path` may also be a PostgreSQL address (postgresql://...). Then `space`
    ("main" or "demo") picks the schema, like SQLite's separate demo.db file.
    """
    if is_postgres(path):
        from memorymesh.pg import PgConnection  # only needed online
        return PgConnection(path, schema=f"mm_{space}", owner=owner)

    if path != ":memory:":
        # sqlite3 can create the file, but not missing folders like "data/".
        Path(path).parent.mkdir(parents=True, exist_ok=True)

    # check_same_thread=False lets Streamlit reuse one connection across reruns.
    conn = sqlite3.connect(path, check_same_thread=False, factory=Connection)
    conn.owner = owner
    # Row lets us read columns by name: row["value"] instead of row[3].
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    _add_owner_column_to_old_tables(conn)
    conn.executescript(INDEXES)
    return conn


def _add_owner_column_to_old_tables(conn: sqlite3.Connection) -> None:
    """Upgrade a database made before private memories existed.

    Old rows get owner "local", so your existing memory stays yours.
    """
    for table in TABLES:  # fixed names from this file, never user input
        columns = [row["name"] for row in conn.execute(f"PRAGMA table_info({table})")]
        if "owner" not in columns:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN owner TEXT NOT NULL DEFAULT 'local'")
    conn.commit()


def _fields(row: sqlite3.Row) -> dict:
    """A row as a dict, without the `owner` column (the dataclasses don't need it)."""
    data = dict(row)
    data.pop("owner", None)
    return data


def _row_to_memory(row: sqlite3.Row) -> Memory:
    """Turn a database row into a Memory dataclass."""
    return Memory(**_fields(row))


def _row_to_conflict(row: sqlite3.Row) -> Conflict:
    """Turn a database row into a Conflict dataclass."""
    return Conflict(**_fields(row))


def insert_memory(conn: Connection, fact: Fact, status: str, created_at: str) -> int:
    """Save a fact as a new memory row and return its new id.

    `fact.valid_from` must already be filled in (the engine does this).
    """
    cursor = conn.execute(
        """
        INSERT INTO memories
            (owner, subject, attribute, value, text, context, source, confidence,
             valid_from, valid_to, created_at, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
        """,
        (
            conn.owner, fact.subject, fact.attribute, fact.value, fact.text, fact.context,
            fact.source, fact.confidence, fact.valid_from, created_at, status,
        ),
    )
    return cursor.lastrowid


def get_memory(conn: Connection, memory_id: int) -> Memory | None:
    """Return one memory by id, or None if it does not exist (or isn't yours)."""
    row = conn.execute(
        "SELECT * FROM memories WHERE id = ? AND owner = ?", (memory_id, conn.owner)
    ).fetchone()
    return _row_to_memory(row) if row else None


def find_active(conn: Connection, subject: str, attribute: str) -> list[Memory]:
    """Return active memories with the same subject and attribute (oldest first)."""
    rows = conn.execute(
        """
        SELECT * FROM memories
        WHERE owner = ? AND subject = ? AND attribute = ? AND status = ?
        ORDER BY valid_from, id
        """,
        (conn.owner, subject, attribute, ACTIVE),
    ).fetchall()
    return [_row_to_memory(r) for r in rows]


def close_memory(conn: Connection, memory_id: int, status: str, valid_to: str | None) -> None:
    """Retire a memory WITHOUT deleting it: change its status and end date.

    Keeping the row means we can always show the full history of a fact.
    """
    conn.execute(
        "UPDATE memories SET status = ?, valid_to = ? WHERE id = ? AND owner = ?",
        (status, valid_to, memory_id, conn.owner),
    )


def insert_conflict(
    conn: Connection,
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
            (owner, new_memory_id, existing_memory_id, decision, reason, engine, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (conn.owner, new_memory_id, existing_memory_id, decision, reason, engine, created_at),
    )
    return cursor.lastrowid


def list_memories(conn: Connection, status: str | None = None) -> list[Memory]:
    """Return all memories (newest first), optionally only those with one status."""
    if status is None:
        rows = conn.execute(
            "SELECT * FROM memories WHERE owner = ? ORDER BY id DESC", (conn.owner,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM memories WHERE owner = ? AND status = ? ORDER BY id DESC",
            (conn.owner, status),
        ).fetchall()
    return [_row_to_memory(r) for r in rows]


def list_conflicts(conn: Connection) -> list[Conflict]:
    """Return every logged decision, newest first."""
    rows = conn.execute(
        "SELECT * FROM conflicts WHERE owner = ? ORDER BY id DESC", (conn.owner,)
    ).fetchall()
    return [_row_to_conflict(r) for r in rows]


def list_topics(conn: Connection) -> list[tuple[str, str]]:
    """Return every distinct (subject, attribute) pair, for the history picker."""
    rows = conn.execute(
        "SELECT DISTINCT subject, attribute FROM memories WHERE owner = ? "
        "ORDER BY subject, attribute",
        (conn.owner,),
    ).fetchall()
    return [(r["subject"], r["attribute"]) for r in rows]


def clear_all(conn: Connection) -> None:
    """Erase ALL of this owner's memories and decisions. Only for "Clear"/"Reset".

    This is the one place that deletes data. Normal operation never deletes;
    it closes memories instead (see close_memory). Other visitors' memories
    are not touched.
    """
    with conn:
        # Tables that point at memories go first.
        for table in ("reviews", "dependencies", "conflicts", "memories"):
            conn.execute(f"DELETE FROM {table} WHERE owner = ?", (conn.owner,))
        # When the database is completely empty, restart id numbering at 1 so a
        # fresh demo reads nicely. (Never while someone else still has rows.)
        if conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0] == 0:
            if isinstance(conn, sqlite3.Connection):
                conn.execute(
                    "DELETE FROM sqlite_sequence WHERE name IN "
                    "('memories', 'conflicts', 'dependencies', 'reviews')"
                )
            else:  # PostgreSQL: each table's id counter is a "sequence"
                for table in TABLES:  # fixed names from this file
                    conn.execute(f"ALTER SEQUENCE {table}_id_seq RESTART WITH 1")


def history(conn: Connection, subject: str, attribute: str) -> list[Memory]:
    """Return every memory ever stored for a subject + attribute, oldest first.

    Includes superseded and rejected ones, so you can see how a fact changed.
    """
    rows = conn.execute(
        """
        SELECT * FROM memories
        WHERE owner = ? AND subject = ? AND attribute = ?
        ORDER BY valid_from, id
        """,
        (conn.owner, subject, attribute),
    ).fetchall()
    return [_row_to_memory(r) for r in rows]


# ---------------------------------------------------------------------------
# Dependencies and reviews
# ---------------------------------------------------------------------------
def insert_dependency(
    conn: Connection,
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
            (owner, memory_id, on_subject, on_attribute, expected_value, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (conn.owner, memory_id, on_subject, on_attribute, expected_value, created_at),
    )
    return cursor.lastrowid


def dependencies_on(conn: Connection, subject: str, attribute: str) -> list[Dependency]:
    """Every dependency that relies on this topic (oldest first)."""
    rows = conn.execute(
        "SELECT * FROM dependencies WHERE owner = ? AND on_subject = ? AND on_attribute = ? "
        "ORDER BY id",
        (conn.owner, subject, attribute),
    ).fetchall()
    return [Dependency(**_fields(r)) for r in rows]


def list_dependencies(conn: Connection) -> list[Dependency]:
    """Every dependency ever recorded (oldest first)."""
    rows = conn.execute(
        "SELECT * FROM dependencies WHERE owner = ? ORDER BY id", (conn.owner,)
    ).fetchall()
    return [Dependency(**_fields(r)) for r in rows]


def insert_review(
    conn: Connection,
    memory_id: int,
    caused_by_id: int | None,
    reason: str,
    created_at: str,
) -> int:
    """Flag a memory as "needs review", with a plain-English reason."""
    cursor = conn.execute(
        "INSERT INTO reviews (owner, memory_id, caused_by_id, reason, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (conn.owner, memory_id, caused_by_id, reason, created_at),
    )
    return cursor.lastrowid


def list_reviews(conn: Connection, open_only: bool = False) -> list[Review]:
    """Every review (newest first), or only the ones still open."""
    query = "SELECT * FROM reviews WHERE owner = ?"
    if open_only:
        query += " AND resolved_at IS NULL"
    rows = conn.execute(query + " ORDER BY id DESC", (conn.owner,)).fetchall()
    return [Review(**_fields(r)) for r in rows]


def resolve_reviews(conn: Connection, memory_id: int, resolved_at: str, resolution: str) -> int:
    """Close every open review on one memory. Returns how many were closed."""
    cursor = conn.execute(
        """
        UPDATE reviews SET resolved_at = ?, resolution = ?
        WHERE owner = ? AND memory_id = ? AND resolved_at IS NULL
        """,
        (resolved_at, resolution, conn.owner, memory_id),
    )
    return cursor.rowcount


def resolve_review(conn: Connection, review_id: int, resolved_at: str, resolution: str) -> bool:
    """Close one open review by id. Returns False if missing, closed, or not yours."""
    cursor = conn.execute(
        "UPDATE reviews SET resolved_at = ?, resolution = ? "
        "WHERE id = ? AND owner = ? AND resolved_at IS NULL",
        (resolved_at, resolution, review_id, conn.owner),
    )
    return cursor.rowcount == 1
