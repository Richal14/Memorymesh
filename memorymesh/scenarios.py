"""The benchmark: 66 small conflict stories, and what a correct memory should believe.

Each Scenario is a few sentences told in order (with who said them), then
Checks: questions about the final state, with the right answer.

Check kinds
    now     what is true today?            (optionally for one context, e.g. "work")
    on      what was true on this day?     (temporal reasoning)
    review  should this fact be flagged "needs review"? (dependencies)

The expected answers follow common sense, NOT whatever MemoryMesh happens to
do, and some stories are ones a naive memory gets right too (ordinary updates,
duplicates, harmless changes), so the comparison stays honest.
"I" always means Richal.
"""

from dataclasses import dataclass, field


@dataclass
class Check:
    """One question about the final memory, and the correct answer."""

    kind: str                      # "now", "on" or "review"
    subject: str
    attribute: str
    expect: set[str] | bool        # values (now/on) or True/False (review)
    context: str | None = None     # now: ask about one context only
    day: str | None = None         # on: the ISO day asked about


@dataclass
class Scenario:
    """A short story told to the memory, then checked."""

    id: str
    category: str
    title: str
    steps: list[tuple[str, str]]   # (sentence, who said it: me/colleague/website/unknown)
    checks: list[Check] = field(default_factory=list)


def now(subject, attribute, *values, context=None):
    """Check: today, `subject`'s `attribute` is exactly these values."""
    return Check("now", subject, attribute, set(values), context=context)


def on(day, subject, attribute, *values):
    """Check: on `day`, `subject`'s `attribute` was exactly these values."""
    return Check("on", subject, attribute, set(values), day=day)


def review(subject, attribute, expect=True):
    """Check: the fact about `subject`'s `attribute` needs a review (or not)."""
    return Check("review", subject, attribute, expect)


ME = "me"
CATEGORIES = {
    "replace": "Updates: a newer fact replaces an older one",
    "modify": "More detail: a fact gets refined",
    "coexist": "Both true: different contexts or several values",
    "reject": "Rumours: a weaker source contradicts a trusted one",
    "duplicate": "Repeats: the same fact told twice",
    "out_of_order": "Old news: an older fact arrives later",
    "context": "Context: answering for work, home, weekends…",
    "temporal": "Time: what was true on a past day",
    "dependency": "Knock-on effects: facts that rely on other facts",
    "hard": "Hard cases: known limits (pronouns, wording it doesn't know yet)",
}

SCENARIOS: list[Scenario] = [
    # ---------------------------------------------------------------- replace
    Scenario("replace-01", "replace", "Moving cities",
             [("I live in Delhi since 2024", ME), ("I moved to Pune in March 2026", ME)],
             [now("Richal", "lives_in", "Pune")]),
    Scenario("replace-02", "replace", "New job",
             [("I work at Infosys since 2023", ME), ("I joined TCS in May 2025", ME)],
             [now("Richal", "works_at", "TCS")]),
    Scenario("replace-03", "replace", "Server upgrade",
             [("Server A runs Python 3.11 since 2024", ME), ("Server A migrated to Python 3.12", ME)],
             [now("Server A", "runs", "Python 3.12")]),
    Scenario("replace-04", "replace", "A friend moves",
             [("Asha lives in Goa since 2022", ME), ("Asha moved to Mumbai in 2025", ME)],
             [now("Asha", "lives_in", "Mumbai")]),
    Scenario("replace-05", "replace", "A friend changes jobs",
             [("Vikram works at Google since 2021", ME), ("Vikram joined Microsoft in 2024", ME)],
             [now("Vikram", "works_at", "Microsoft")]),
    Scenario("replace-06", "replace", "Birthday",
             [("Meera is 24 years old", ME), ("Meera is 25 years old", ME)],
             [now("Meera", "age", "25")]),
    Scenario("replace-07", "replace", "OS upgrade",
             [("Server B runs Ubuntu 22.04 since 2023", ME),
              ("Server B was upgraded to Ubuntu 24.04 in 2025", ME)],
             [now("Server B", "runs", "Ubuntu 24.04")]),
    Scenario("replace-08", "replace", "Moving back",
             [("I moved to Pune in 2024", ME), ("I moved back to Delhi in 2026", ME)],
             [now("Richal", "lives_in", "Delhi")]),

    # ----------------------------------------------------------------- modify
    Scenario("modify-01", "modify", "Job title added",
             [("I work at Infosys since 2024", ME), ("I am a data analyst at Infosys since 2025", ME)],
             [now("Richal", "works_at", "Infosys as a data analyst")]),
    Scenario("modify-02", "modify", "Patch details added",
             [("Server A runs Python 3.11 since 2024", ME),
              ("Server A runs Python 3.11 with security patches", ME)],
             [now("Server A", "runs", "Python 3.11 with security patches")]),
    Scenario("modify-03", "modify", "Neighbourhood added",
             [("Asha lives in Mumbai since 2024", ME), ("Asha lives in Mumbai near Bandra", ME)],
             [now("Asha", "lives_in", "Mumbai near Bandra")]),
    Scenario("modify-04", "modify", "Skill level added",
             [("Vikram speaks Hindi since 2020", ME), ("Vikram speaks Hindi fluently", ME)],
             [now("Vikram", "speaks", "Hindi fluently")]),
    Scenario("modify-05", "modify", "Vaguer fact arrives later",
             [("I am a data analyst at Infosys since 2025", ME), ("I work at Infosys", ME)],
             [now("Richal", "works_at", "Infosys as a data analyst")]),
    Scenario("modify-06", "modify", "Vaguer location arrives later",
             [("Meera lives in Pune near Baner since 2024", ME), ("Meera lives in Pune", ME)],
             [now("Meera", "lives_in", "Pune near Baner")]),

    # ---------------------------------------------------------------- coexist
    Scenario("coexist-01", "coexist", "Tea at home, coffee at work",
             [("I drink tea at home", ME), ("I drink coffee at work", ME)],
             [now("Richal", "drinks", "tea", "coffee")]),
    Scenario("coexist-02", "coexist", "Juice at home, water at work",
             [("Asha drinks juice at home", ME), ("Asha drinks water at work", ME)],
             [now("Asha", "drinks", "juice", "water")]),
    Scenario("coexist-03", "coexist", "Weekday job, weekend job",
             [("Vikram works at Google on weekdays", ME), ("Vikram works at a cafe on weekends", ME)],
             [now("Vikram", "works_at", "Google", "a cafe")]),
    Scenario("coexist-04", "coexist", "Two homes",
             [("Meera lives in Pune on weekdays", ME), ("Meera lives in Goa on weekends", ME)],
             [now("Meera", "lives_in", "Pune", "Goa")]),
    Scenario("coexist-05", "coexist", "Language at work and at home",
             [("I speak English at work", ME), ("I speak Marathi at home", ME)],
             [now("Richal", "speaks", "English", "Marathi")]),
    Scenario("coexist-06", "coexist", "Office drink, home drink",
             [("Ravi drinks green tea at the office", ME), ("Ravi drinks milk at home", ME)],
             [now("Ravi", "drinks", "green tea", "milk")]),
    Scenario("coexist-07", "coexist", "Two hobbies",
             [("I love cricket", ME), ("I also enjoy chess", ME)],
             [now("Richal", "likes", "cricket", "chess")]),
    Scenario("coexist-08", "coexist", "Two interests",
             [("Asha likes painting", ME), ("Asha likes music", ME)],
             [now("Asha", "likes", "painting", "music")]),
    Scenario("coexist-09", "coexist", "Two languages",
             [("Vikram speaks Hindi", ME), ("Vikram speaks Tamil", ME)],
             [now("Vikram", "speaks", "Hindi", "Tamil")]),
    Scenario("coexist-10", "coexist", "Two allergies",
             [("Meera is allergic to peanuts", ME), ("Meera is allergic to dust", ME)],
             [now("Meera", "allergic_to", "peanuts", "dust")]),

    # ----------------------------------------------------------------- reject
    Scenario("reject-01", "reject", "Rumour about my city",
             [("I live in Pune", ME), ("Richal lives in Mumbai", "unknown")],
             [now("Richal", "lives_in", "Pune")]),
    Scenario("reject-02", "reject", "Colleague gets my job wrong",
             [("I work at TCS", ME), ("Richal works at Wipro", "colleague")],
             [now("Richal", "works_at", "TCS")]),
    Scenario("reject-03", "reject", "Guess contradicts my diet",
             [("I am vegetarian", ME), ("Richal eats meat", "unknown")],
             [now("Richal", "diet", "vegetarian")]),
    Scenario("reject-04", "reject", "Old web page about a server",
             [("Server A runs Python 3.12", ME), ("Server A runs Python 3.8", "website")],
             [now("Server A", "runs", "Python 3.12")]),
    Scenario("reject-05", "reject", "Rumour about a friend",
             [("Asha lives in Goa", ME), ("Asha lives in Delhi", "unknown")],
             [now("Asha", "lives_in", "Goa")]),
    Scenario("reject-06", "reject", "Guess about my drink",
             [("I drink tea", ME), ("Richal drinks coffee", "unknown")],
             [now("Richal", "drinks", "tea")]),
    Scenario("reject-07", "reject", "Website gets a job wrong",
             [("Vikram works at Google", ME), ("Vikram works at Amazon", "website")],
             [now("Vikram", "works_at", "Google")]),
    Scenario("reject-08", "reject", "Rumour about my age",
             [("I am 30 years old", ME), ("Richal is 45 years old", "unknown")],
             [now("Richal", "age", "30")]),

    # -------------------------------------------------------------- duplicate
    Scenario("duplicate-01", "duplicate", "Same city, different case",
             [("I live in Pune", ME), ("i live in pune!", ME)],
             [now("Richal", "lives_in", "Pune")]),
    Scenario("duplicate-02", "duplicate", "Same hobby, different words",
             [("I like cricket", ME), ("I love cricket", ME)],
             [now("Richal", "likes", "cricket")]),
    Scenario("duplicate-03", "duplicate", "Same server fact twice",
             [("Server A runs Python 3.12", ME), ("Server A runs Python 3.12", ME)],
             [now("Server A", "runs", "Python 3.12")]),
    Scenario("duplicate-04", "duplicate", "Same job, shouted",
             [("Asha works at Infosys", ME), ("Asha works at INFOSYS", ME)],
             [now("Asha", "works_at", "Infosys")]),
    Scenario("duplicate-05", "duplicate", "Same language twice",
             [("I speak Hindi", ME), ("I speak Hindi.", ME)],
             [now("Richal", "speaks", "Hindi")]),
    Scenario("duplicate-06", "duplicate", "Same drink at home twice",
             [("I drink tea at home", ME), ("I drink tea at home", ME)],
             [now("Richal", "drinks", "tea")]),

    # ----------------------------------------------------------- out of order
    Scenario("old-news-01", "out_of_order", "Old address arrives late",
             [("I moved to Pune in March 2026", ME), ("I lived in Mumbai in 2020", ME)],
             [now("Richal", "lives_in", "Pune")]),
    Scenario("old-news-02", "out_of_order", "Old job arrives late",
             [("I work at TCS since 2025", ME), ("I worked at Infosys in 2022", ME)],
             [now("Richal", "works_at", "TCS")]),
    Scenario("old-news-03", "out_of_order", "Old Python version arrives late",
             [("Server A runs Python 3.12 since 2026", ME), ("Server A runs Python 3.9 since 2021", ME)],
             [now("Server A", "runs", "Python 3.12")]),
    Scenario("old-news-04", "out_of_order", "Friend's old city arrives late",
             [("Asha lives in Goa since 2025", ME), ("Asha lived in Chennai in 2019", ME)],
             [now("Asha", "lives_in", "Goa")]),
    Scenario("old-news-05", "out_of_order", "Friend's old job arrives late",
             [("Vikram works at Microsoft since 2024", ME), ("Vikram worked at Google in 2020", ME)],
             [now("Vikram", "works_at", "Microsoft")]),
    Scenario("old-news-06", "out_of_order", "Old city from an old diary",
             [("Meera lives in Pune since 2023", ME), ("Meera lived in Delhi in 2018", ME)],
             [now("Meera", "lives_in", "Pune")]),
    Scenario("old-news-07", "out_of_order", "Old OS arrives late",
             [("Server B runs Ubuntu 24.04 since 2025", ME), ("Server B runs Ubuntu 20.04 since 2020", ME)],
             [now("Server B", "runs", "Ubuntu 24.04")]),
    Scenario("old-news-08", "out_of_order", "Childhood city arrives late",
             [("I live in Delhi since 2026-01-10", ME), ("I lived in Kolkata since 2015", ME)],
             [now("Richal", "lives_in", "Delhi")]),

    # ---------------------------------------------------------------- context
    Scenario("context-01", "context", "What do I drink at work?",
             [("I drink coffee at work", ME), ("I drink tea at home", ME)],
             [now("Richal", "drinks", "coffee", context="work")]),
    Scenario("context-02", "context", "What do I drink at home?",
             [("I drink tea at home", ME), ("I drink coffee at work", ME)],
             [now("Richal", "drinks", "tea", context="home")]),
    Scenario("context-03", "context", "Where does Vikram work on weekends?",
             [("Vikram works at a cafe on weekends", ME), ("Vikram works at Google on weekdays", ME)],
             [now("Vikram", "works_at", "a cafe", context="weekends")]),
    Scenario("context-04", "context", "Where does Meera live on weekdays?",
             [("Meera lives in Goa on weekends", ME), ("Meera lives in Pune on weekdays", ME)],
             [now("Meera", "lives_in", "Pune", context="weekdays")]),
    Scenario("context-05", "context", "General fact answers for home",
             [("I drink water", ME), ("I drink coffee at work", ME)],
             [now("Richal", "drinks", "water", context="home")]),
    Scenario("context-06", "context", "What does Ravi drink at work?",
             [("Ravi drinks green tea at the office", ME), ("Ravi drinks milk at home", ME)],
             [now("Ravi", "drinks", "green tea", context="work")]),

    # --------------------------------------------------------------- temporal
    Scenario("time-01", "temporal", "Where did I live in mid-2025?",
             [("I live in Delhi since 2024", ME), ("I moved to Pune in March 2026", ME)],
             [on("2025-06-01", "Richal", "lives_in", "Delhi")]),
    Scenario("time-02", "temporal", "Where did I work in 2023?",
             [("I work at Infosys since 2022", ME), ("I joined TCS in May 2025", ME)],
             [on("2023-01-01", "Richal", "works_at", "Infosys")]),
    Scenario("time-03", "temporal", "Which Python ran in mid-2024?",
             [("Server A runs Python 3.9 since 2021", ME),
              ("Server A migrated to Python 3.11 in 2023", ME),
              ("Server A migrated to Python 3.12 in 2025", ME)],
             [on("2024-06-01", "Server A", "runs", "Python 3.11")]),
    Scenario("time-04", "temporal", "Where did Asha live this year?",
             [("Asha lives in Goa since 2020", ME), ("Asha moved to Mumbai in 2024", ME)],
             [on("2026-01-01", "Asha", "lives_in", "Mumbai")]),
    Scenario("time-05", "temporal", "Before anything was known",
             [("I live in Delhi since 2024", ME), ("I moved to Pune in March 2026", ME)],
             [on("2019-06-01", "Richal", "lives_in")]),
    Scenario("time-06", "temporal", "Where did Meera live in 2020?",
             [("Meera lives in Delhi since 2018", ME), ("Meera moved to Pune in 2023", ME)],
             [on("2020-05-05", "Meera", "lives_in", "Delhi")]),

    # ------------------------------------------------------------- dependency
    Scenario("dep-01", "dependency", "Library breaks after a server upgrade",
             [("Server A runs Python 3.11 since 2025", ME),
              ("Library X needs Python 3.11 on Server A", ME),
              ("Server A migrated to Python 3.12", ME)],
             [review("Library X", "requires", True)]),
    Scenario("dep-02", "dependency", "A harmless patch is not a problem",
             [("Server A runs Python 3.11 since 2025", ME),
              ("Library X needs Python 3.11 on Server A", ME),
              ("Server A runs Python 3.11 with security patches", ME)],
             [review("Library X", "requires", False)]),
    Scenario("dep-03", "dependency", "Already broken when added",
             [("Server A runs Python 3.12 since 2025", ME),
              ("Library Y needs Python 3.11 on Server A", ME)],
             [review("Library Y", "requires", True)]),
    Scenario("dep-04", "dependency", "Gym pass after moving cities",
             [("I live in Delhi since 2024", ME),
              ("My gym pass only works in Delhi", ME),
              ("I moved to Pune in March 2026", ME)],
             [review("Richal's gym pass", "requires", True)]),
    Scenario("dep-05", "dependency", "Commute depends on where I live",
             [("I live in Delhi since 2024", ME),
              ("My commute depends on where I live", ME),
              ("I moved to Pune in March 2026", ME)],
             [review("Richal's commute", "depends_on", True)]),
    Scenario("dep-06", "dependency", "Upgrade rolled back",
             [("Server A runs Python 3.11 since 2025", ME),
              ("Library X needs Python 3.11 on Server A", ME),
              ("Server A migrated to Python 3.12 in March 2026", ME),
              ("Server A migrated to Python 3.11 in June 2026", ME)],
             [review("Library X", "requires", False)]),
    Scenario("dep-07", "dependency", "A different server changes",
             [("Server A runs Python 3.11 since 2025", ME),
              ("Server B runs Python 3.11 since 2025", ME),
              ("Library X needs Python 3.11 on Server A", ME),
              ("Server B migrated to Python 3.12", ME)],
             [review("Library X", "requires", False)]),
    Scenario("dep-08", "dependency", "Library updated along with the server",
             [("Server A runs Python 3.11 since 2025", ME),
              ("Library X needs Python 3.11 on Server A", ME),
              ("Server A migrated to Python 3.12 in March 2026", ME),
              ("Library X needs Python 3.12 on Server A", ME)],
             [review("Library X", "requires", False)]),

    # ------------------------------------------------------------------- hard
    # Realistic things MemoryMesh is NOT built for yet. They are here so the
    # benchmark shows the limits too, instead of only the cases we designed for.
    Scenario("hard-01", "hard", "Pronoun: 'she'",
             [("Asha lives in Goa since 2022", ME), ("She moved to Mumbai in 2025", ME)],
             [now("Asha", "lives_in", "Mumbai")]),
    Scenario("hard-02", "hard", "Pronoun: 'he'",
             [("Vikram works at Google since 2021", ME), ("He joined Microsoft in 2024", ME)],
             [now("Vikram", "works_at", "Microsoft")]),
    Scenario("hard-03", "hard", "More RAM is an upgrade, not a second thing",
             [("Server A has 16 GB RAM since 2024", ME), ("Server A has 32 GB RAM", ME)],
             [now("Server A", "owns", "32 GB RAM")]),
    Scenario("hard-04", "hard", "Stopped liking something",
             [("I like tea", ME), ("I don't like tea anymore", ME)],
             [now("Richal", "likes")]),
    Scenario("hard-05", "hard", "Time of day as context",
             [("I drink coffee in the morning", ME), ("I drink tea in the evening", ME)],
             [now("Richal", "drinks", "coffee in the morning", "tea in the evening")]),
    Scenario("hard-06", "hard", "Birthday said another way",
             [("I am 30 years old", ME), ("I turned 31 last week", ME)],
             [now("Richal", "age", "31")]),
]
