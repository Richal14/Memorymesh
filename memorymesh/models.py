"""Data shapes used everywhere in MemoryMesh.

A "dataclass" is a simple class that just holds named fields. Python writes the
boring parts (__init__, __repr__, ==) for us.
"""

from dataclasses import dataclass, field

# ---------------------------------------------------------------------------
# The possible decisions. Plain strings are easy to store in SQLite and to show
# in the UI; the constants protect us from typos like "REPLCE".
# ---------------------------------------------------------------------------
ADD = "ADD"          # Nothing related is known yet, so just store the fact.
REPLACE = "REPLACE"  # New fact supersedes an old one; the old one stops being true.
MODIFY = "MODIFY"    # New fact is a more detailed version of an old one.
COEXIST = "COEXIST"  # Both facts can be true at the same time.
REJECT = "REJECT"    # New fact is weaker than (or a copy of) what we already know.

# Memory statuses stored in the "status" column.
# Who "I" means when the visitor hasn't told us their name. Shown as "you"
# ("You now live in Pune", "Where you live"); see phrasing.speak().
SPEAKER = "You"

ACTIVE = "active"            # Currently believed.
SUPERSEDED = "superseded"    # Replaced or refined by a newer memory.
REJECTED = "rejected"        # Kept for the record, but not believed.


@dataclass
class Fact:
    """A new piece of information that has not been saved yet.

    Facts are structured as (subject, attribute, value), for example
    ("Richal", "lives_in", "Pune"). Comparing structured parts is far more
    reliable than comparing whole sentences.
    """

    subject: str
    attribute: str
    value: str
    text: str = ""              # Original sentence, e.g. "I moved to Pune".
    context: str = "general"    # Scope it applies to: work, home, general...
    source: str = "user"        # Where it came from: user, document, chat_inference...
    confidence: float = 1.0     # How sure we are, from 0.0 to 1.0.
    valid_from: str | None = None  # ISO date it became true; None means "now".
    # What this fact relies on, as (subject, attribute, expected value).
    # Example: "Library X needs Python 3.11 on Server A" ->
    #          ("Server A", "runs", "Python 3.11").
    # subject/attribute may be None: then the engine looks for a memory whose
    # value matches. expected value may be None: then ANY change matters.
    depends_on: tuple[str | None, str | None, str | None] | None = None

    def __post_init__(self):
        """Clean up the fields and reject obviously bad input early."""
        self.subject = self.subject.strip()
        # "Lives In" and "lives_in" should count as the same attribute.
        self.attribute = "_".join(self.attribute.strip().lower().split())
        self.value = self.value.strip()
        self.context = (self.context or "general").strip().lower()
        self.source = (self.source or "user").strip().lower()

        if not self.subject or not self.attribute or not self.value:
            raise ValueError("subject, attribute and value must not be empty")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0.0 and 1.0")


@dataclass
class Memory:
    """A fact that has been saved in the database (it has an id)."""

    id: int
    subject: str
    attribute: str
    value: str
    text: str
    context: str
    source: str
    confidence: float
    valid_from: str
    valid_to: str | None   # None means "still true".
    created_at: str
    status: str            # ACTIVE, SUPERSEDED or REJECTED.


@dataclass
class Decision:
    """What to do with a new fact, and why."""

    action: str                          # One of ADD, REPLACE, MODIFY, COEXIST, REJECT.
    reason: str                          # Human-readable explanation for the UI.
    related_memory_id: int | None = None  # The existing memory it was compared with.
    engine: str = "rules"                # Which engine decided: "rules" or "llm".


@dataclass
class Conflict:
    """A logged decision linking a new memory to an existing one."""

    id: int
    new_memory_id: int
    existing_memory_id: int
    decision: str
    reason: str
    engine: str
    created_at: str


@dataclass
class Dependency:
    """A saved link: memory `memory_id` relies on the topic (on_subject, on_attribute)."""

    id: int
    memory_id: int
    on_subject: str
    on_attribute: str
    expected_value: str | None  # None = any change to the topic matters
    created_at: str


@dataclass
class Review:
    """A "needs review" flag on a memory, raised when something it relies on changed."""

    id: int
    memory_id: int
    caused_by_id: int | None  # the memory whose change triggered this review
    reason: str
    created_at: str
    resolved_at: str | None  # None = still open
    resolution: str | None


@dataclass
class ReviewNotice:
    """A warning produced while adding a fact: which memory needs a look, and why."""

    memory_id: int
    message: str


@dataclass
class AddResult:
    """What add_fact() returns: the decision made and the id of the saved memory."""

    decision: Decision
    memory_id: int
    # Dependency warnings raised by this fact, e.g. "⚠️ Library X may break…".
    warnings: list[ReviewNotice] = field(default_factory=list)
