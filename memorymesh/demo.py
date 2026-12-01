"""A short demo story that triggers every decision type, plus a dependency warning.

Loaded by the "Load demo facts" button in the app. The order matters: each
fact is compared against the ones added before it. tests/test_demo.py checks
that each fact still produces the decision noted in its comment.
"""

from memorymesh.models import Fact

DEMO_FACTS = [
    # Where Richal lives: a move, then an old fact that arrives late.
    Fact("Richal", "lives_in", "Delhi", text="I live in Delhi",
         valid_from="2024-01-01"),                                   # ADD
    Fact("Richal", "lives_in", "Pune", text="I moved to Pune in March 2026",
         valid_from="2026-03-01"),                                   # REPLACE
    Fact("Richal", "lives_in", "Mumbai", text="Lived in Mumbai (old CV)",
         source="document", confidence=0.8, valid_from="2020-05-01"),  # REJECT (outdated)

    # Job: the second fact adds detail to the first.
    Fact("Richal", "works_at", "Infosys", text="I work at Infosys",
         valid_from="2024-06-01"),                                   # ADD
    Fact("Richal", "works_at", "Infosys as a data analyst",
         text="I'm a data analyst at Infosys", valid_from="2025-01-01"),  # MODIFY

    # Drinks: different contexts, so both are true.
    Fact("Richal", "drinks", "tea", text="I drink tea at home", context="home",
         valid_from="2024-01-01"),                                   # ADD
    Fact("Richal", "drinks", "coffee", text="I drink coffee at work",
         context="work", valid_from="2025-01-01"),                   # COEXIST

    # Diet: a strong statement, then a weak guess that contradicts it.
    Fact("Richal", "diet", "vegetarian", text="I'm vegetarian", confidence=0.95,
         valid_from="2024-01-01"),                                   # ADD
    Fact("Richal", "diet", "eats meat", text="(assistant guessed from a recipe chat)",
         source="chat_inference", confidence=0.3, valid_from="2026-02-01"),  # REJECT (weaker)

    # Likes: several values allowed; then a repeat.
    Fact("Richal", "likes", "cricket", text="I love cricket",
         valid_from="2024-01-01"),                                   # ADD
    Fact("Richal", "likes", "chess", text="I also enjoy chess",
         valid_from="2025-06-01"),                                   # COEXIST
    Fact("Richal", "likes", "Cricket!", text="Cricket is my favourite",
         valid_from="2026-01-01"),                                   # REJECT (duplicate)

    # A knock-on effect: a library relies on the server's Python version, so
    # upgrading the server flags the library "needs review" (dependency warning).
    Fact("Server A", "runs", "Python 3.11", text="Server A runs Python 3.11",
         valid_from="2025-01-01"),                                   # ADD
    Fact("Library X", "requires", "Python 3.11", text="Library X needs Python 3.11 on Server A",
         valid_from="2025-02-01",
         depends_on=("Server A", "runs", "Python 3.11")),            # ADD (+ dependency)
    Fact("Server A", "runs", "Python 3.12", text="Server A migrated to Python 3.12",
         valid_from="2026-06-01"),                                   # REPLACE + ⚠️ warning
]

# A short caption for each demo fact, shown BEFORE it arrives in Story mode,
# so people know what to watch for. Same order as DEMO_FACTS.
DEMO_CAPTIONS = [
    "Meet Richal. First fact: where Richal lives…",
    "Richal moves cities… watch the memory update",
    "An old CV says Mumbai… but is that news, or old news?",
    "Richal starts a new job…",
    "More detail arrives about that job…",
    "At home, Richal drinks tea…",
    "…but at work it's coffee. Can both be true?",
    "Richal says: I'm vegetarian.",
    "A chat guess claims the opposite… who should it trust?",
    "Richal loves cricket…",
    "…and chess too. Hobbies can stack up.",
    "Cricket again! New fact, or something it already knows?",
    "Now some tech: Server A runs Python 3.11…",
    "Library X only works with Python 3.11 on Server A…",
    "Server A gets upgraded… watch what happens to Library X!",
]
