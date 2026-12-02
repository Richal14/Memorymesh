"""PostgreSQL storage for the online version (Neon), behaving like SQLite.

Locally MemoryMesh keeps its memory in a SQLite file. Online, the server's disk
is wiped whenever the free host restarts it, so the memory lives in a hosted
PostgreSQL database instead (Neon, free tier).

To avoid two copies of every query, `PgConnection` below behaves like the
`sqlite3` connection that db.py already uses:

- `conn.execute(sql, params)` accepts SQLite's "?" placeholders (turned into
  psycopg's "%s" here) and returns something with fetchone(), fetchall(),
  lastrowid and rowcount.
- Rows can be read by name (`row["value"]`), by position (`row[0]`) and turned
  into a dict (`dict(row)`), just like `sqlite3.Row`.
- `with conn:` is one transaction: everything inside is saved together, or
  nothing is (on an error).
- `conn.owner` says whose private memory is being used (see db.py).

Each "space" (main / demo) gets its own PostgreSQL schema (a named group of
tables), the same way SQLite uses two files.

Only imported when DATABASE_URL points at PostgreSQL, so the offline version
never needs the psycopg package.
"""

import re

import psycopg

LOCAL_OWNER = "local"

# The same tables as db.SCHEMA, in PostgreSQL's dialect:
# - SERIAL instead of INTEGER PRIMARY KEY AUTOINCREMENT
# - CITEXT ("case-insensitive text") instead of TEXT COLLATE NOCASE
# - DOUBLE PRECISION instead of REAL (PostgreSQL's REAL is less precise:
#   0.9 would come back as 0.899999976)
PG_SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
    id          SERIAL PRIMARY KEY,
    owner       TEXT NOT NULL DEFAULT 'local',
    subject     CITEXT NOT NULL,
    attribute   TEXT NOT NULL,
    value       TEXT NOT NULL,
    text        TEXT NOT NULL DEFAULT '',
    context     TEXT NOT NULL DEFAULT 'general',
    source      TEXT NOT NULL DEFAULT 'user',
    confidence  DOUBLE PRECISION NOT NULL,
    valid_from  TEXT NOT NULL,
    valid_to    TEXT,
    created_at  TEXT NOT NULL,
    status      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS conflicts (
    id                  SERIAL PRIMARY KEY,
    owner               TEXT NOT NULL DEFAULT 'local',
    new_memory_id       INTEGER NOT NULL REFERENCES memories(id),
    existing_memory_id  INTEGER NOT NULL REFERENCES memories(id),
    decision            TEXT NOT NULL,
    reason              TEXT NOT NULL,
    engine              TEXT NOT NULL,
    created_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dependencies (
    id              SERIAL PRIMARY KEY,
    owner           TEXT NOT NULL DEFAULT 'local',
    memory_id       INTEGER NOT NULL REFERENCES memories(id),
    on_subject      CITEXT NOT NULL,
    on_attribute    TEXT NOT NULL,
    expected_value  TEXT,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reviews (
    id            SERIAL PRIMARY KEY,
    owner         TEXT NOT NULL DEFAULT 'local',
    memory_id     INTEGER NOT NULL REFERENCES memories(id),
    caused_by_id  INTEGER REFERENCES memories(id),
    reason        TEXT NOT NULL,
    created_at    TEXT NOT NULL,
    resolved_at   TEXT,
    resolution    TEXT
);

CREATE INDEX IF NOT EXISTS idx_memories_owner_lookup
    ON memories (owner, subject, attribute, status);
CREATE INDEX IF NOT EXISTS idx_dependencies_owner_topic
    ON dependencies (owner, on_subject, on_attribute);
"""


def direct_url(url: str) -> str:
    """Use Neon's DIRECT address instead of its "pooled" one.

    Neon's dashboard often shows a pooled address (its host contains
    "-pooler"). A pooler shares connections between clients, so a per-connection
    setting like "use the demo schema" could leak to the wrong request. The
    direct address is the same host without "-pooler".
    """
    return url.replace("-pooler.", ".")


def to_pg(sql: str) -> str:
    """Turn SQLite "?" placeholders into psycopg's "%s".

    Safe here because db.py's queries never contain "?" or "%" inside text.
    """
    return sql.replace("?", "%s")


class Row(dict):
    """One result row: readable by name, by position, and as a dict (like sqlite3.Row)."""

    def __init__(self, names, values):
        super().__init__(zip(names, values))
        self._values = tuple(values)

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


def _row_factory(cursor):
    """psycopg calls this once per query; it returns a maker for Row objects."""
    names = [column.name for column in (cursor.description or [])]
    return lambda values: Row(names, values)


class Result:
    """What execute() returns: the rows, plus lastrowid / rowcount like sqlite3."""

    def __init__(self, rows, rowcount, lastrowid=None):
        self._rows = rows
        self.rowcount = rowcount
        self.lastrowid = lastrowid

    def fetchone(self):
        return self._rows[0] if self._rows else None

    def fetchall(self):
        return list(self._rows)

    def __iter__(self):
        return iter(self._rows)


class PgConnection:
    """A PostgreSQL connection with the small part of sqlite3's API that db.py uses."""

    def __init__(self, url: str, schema: str, owner: str = LOCAL_OWNER):
        """Connect, and create this space's schema and tables if they are missing."""
        if not re.fullmatch(r"[a-z_]+", schema):  # it goes into SQL text below
            raise ValueError(f"Bad schema name: {schema!r}")
        self.url = direct_url(url)
        self.schema = schema
        self.owner = owner
        self._depth = 0  # how many `with conn:` blocks we are inside
        self._connect()
        with self:
            # CITEXT goes in the shared "public" schema on new databases. Older ones
            # have it inside the first space's schema (mm_main): the demo space then
            # failed with "type citext does not exist". Nothing is moved (moving it
            # failed on Neon); each space simply also looks where CITEXT lives.
            self._raw.execute("CREATE EXTENSION IF NOT EXISTS citext SCHEMA public")
            self._set_search_path()
            self._raw.execute(PG_SCHEMA)

    def _connect(self) -> None:
        """(Re)open the network connection and select this space's schema."""
        # autocommit: every statement outside `with conn:` is saved at once, so
        # nothing waits half-done if the connection drops.
        # prepare_threshold=None: no server-side prepared statements (they break
        # behind connection poolers and gain nothing at this size).
        self._raw = psycopg.connect(
            self.url, autocommit=True, prepare_threshold=None,
            row_factory=_row_factory, connect_timeout=15,
        )
        self._raw.execute(f"CREATE SCHEMA IF NOT EXISTS {self.schema}")
        self._set_search_path()
        self._transaction = None

    def _set_search_path(self) -> None:
        """Look in this space's schema, then wherever CITEXT lives, then public."""
        row = self._raw.execute(
            "SELECT n.nspname FROM pg_extension e JOIN pg_namespace n ON n.oid = e.extnamespace "
            "WHERE e.extname = 'citext'"
        ).fetchone()
        schemas = [self.schema]
        home = row[0] if row else None
        # It goes into SQL text: only plain lower-case names are accepted.
        if home and home not in (self.schema, "public") and re.fullmatch(r"[a-z_][a-z0-9_]*", home):
            schemas.append(home)
        schemas.append("public")
        self._raw.execute(f"SET search_path TO {', '.join(schemas)}")

    def _ensure_open(self) -> None:
        """Neon closes idle connections after a few minutes: reopen if needed."""
        if self._raw.closed or self._raw.broken:
            self._connect()

    # -- the sqlite3-style API ---------------------------------------------
    def execute(self, sql: str, params=()) -> Result:
        """Run one statement. INSERTs report the new row's id as `lastrowid`."""
        sql = to_pg(sql)
        inserting = sql.lstrip().upper().startswith("INSERT")
        if inserting:
            sql = sql.rstrip().rstrip(";") + " RETURNING id"
        try:
            if self._depth == 0:
                self._ensure_open()
            cursor = self._raw.execute(sql, params)
        except psycopg.OperationalError:
            # The connection died between requests. Outside a transaction it is
            # safe to reconnect and try once more; inside one, the whole
            # transaction has to fail (the caller's `with conn:` undoes it).
            if self._depth:
                raise
            self._connect()
            cursor = self._raw.execute(sql, params)
        rows = cursor.fetchall() if cursor.description else []
        lastrowid = rows[0]["id"] if inserting and rows else None
        return Result(rows, cursor.rowcount, lastrowid)

    def executescript(self, sql: str) -> None:
        """Run several statements at once (used only for the schema)."""
        self._raw.execute(sql)

    def commit(self) -> None:
        """Nothing to do: outside `with conn:` every statement is saved at once."""

    def close(self) -> None:
        """Close the network connection."""
        self._raw.close()

    def __enter__(self):
        """Start a transaction (or a savepoint, when already inside one)."""
        if self._depth == 0:
            self._ensure_open()
        if self._transaction is None:
            self._transaction = []
        block = self._raw.transaction()
        block.__enter__()
        self._transaction.append(block)
        self._depth += 1
        return self

    def __exit__(self, exc_type, exc, tb):
        """Save everything on success; undo everything on an error."""
        block = self._transaction.pop()
        self._depth -= 1
        if not self._transaction:
            self._transaction = None
        block.__exit__(exc_type, exc, tb)
        return False  # never hide the error
