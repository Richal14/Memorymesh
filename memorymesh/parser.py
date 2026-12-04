"""Turn a plain-English sentence into the parts of a Fact.

    "I moved to Pune in March 2026"
        -> subject "Richal", attribute "lives_in", value "Pune", valid_from "2026-03-01"

parse_sentence() works offline using a list of sentence patterns (regular
expressions). If none match, the app can optionally ask the LLM with
parse_with_llm(). Neither function changes the memory itself.
"""

import json
import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from memorymesh import config, llm
from memorymesh.models import SPEAKER


@dataclass
class Parsed:
    """What we understood from a sentence."""

    subject: str
    attribute: str
    value: str
    context: str = "general"
    valid_from: str | None = None  # ISO date, or None if no date was mentioned
    # What this fact relies on: (subject, attribute, expected value). See
    # Fact.depends_on and dependencies.py. None = relies on nothing.
    depends_on: tuple[str | None, str | None, str | None] | None = None


class ParseError(ValueError):
    """Raised when a sentence doesn't match any pattern we know.

    `friendly` = the message is already written for people and can be shown
    as it is (otherwise the app shows its general "didn't understand" text).
    """

    friendly = False


class NegationError(ParseError):
    """Raised for "I don't drink coffee anymore": memory stores what IS true."""

    friendly = True


NEGATION_HELP = (
    "I can only remember what's true, not what isn't. "
    "Tell me what's true now, e.g. “I drink tea”."
)


# ---------------------------------------------------------------------------
# Dates: "in March 2026", "since 2024", "on 2026-03-01", "on 5 Jan 2025"
# ---------------------------------------------------------------------------
MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
_PREP = r"(?:\b(?:in|since|from|on|as of)\s+)?"
ISO_DATE = re.compile(_PREP + r"\b(\d{4})-(\d{2})-(\d{2})\b", re.I)
MONTH_DATE = re.compile(
    _PREP + r"\b(?:(\d{1,2})(?:st|nd|rd|th)?\s+)?"
    r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s+(\d{4})\b",
    re.I,
)
YEAR_ONLY = re.compile(r"\b(?:in|since|from|as of)\s+((?:19|20)\d{2})\b", re.I)


def _safe_date(year: int, month: int, day: int) -> str | None:
    """Return "YYYY-MM-DD", or None for impossible dates like 30 February."""
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def extract_date(text: str) -> tuple[str, str | None]:
    """Find a date in the text. Return (text without the date, ISO date or None)."""
    match = ISO_DATE.search(text)
    if match:
        found = _safe_date(int(match[1]), int(match[2]), int(match[3]))
    else:
        match = MONTH_DATE.search(text)
        if match:
            month = MONTHS[match[2][:3].lower()]
            found = _safe_date(int(match[3]), month, int(match[1] or 1))
        else:
            match = YEAR_ONLY.search(text)
            found = _safe_date(int(match[1]), 1, 1) if match else None
    if not match or not found:
        return text, None
    return text[: match.start()] + " " + text[match.end():], found


# ---------------------------------------------------------------------------
# Context: "at work", "at home", "on weekends"
# ---------------------------------------------------------------------------
CONTEXT = re.compile(
    r"\b(?:at|in)\s+(?:the\s+)?(work|home|school|college|office)\b"
    r"|\bon\s+(weekends|weekdays)\b",
    re.I,
)


def extract_context(text: str) -> tuple[str, str]:
    """Find a context phrase. Return (text without it, context or "general")."""
    match = CONTEXT.search(text)
    if not match:
        return text, "general"
    context = (match[1] or match[2]).lower()
    if context == "office":
        context = "work"
    return text[: match.start()] + " " + text[match.end():], context


# ---------------------------------------------------------------------------
# Sentence patterns. Checked in order; the first full match wins.
# (?P<s>...) is the subject, (?P<v>...) the value, (?P<a>...) an attribute
# named in the sentence itself ("Server A's Python version is 3.12").
# ---------------------------------------------------------------------------
S = r"(?P<s>.+?)"
V = r"(?P<v>.+)"
PATTERNS = [
    (rf"my (?P<a>[\w ]+?) (?:is|was|are) {V}", None),
    (rf"the (?P<a>[\w ]+?) of {S} (?:is|was|are) {V}", None),
    (rf"{S}'s (?P<a>[\w ]+?) (?:is|was|are) {V}", None),
    # "Server A moved to Python 3.12" is an upgrade, not a new address: a value that
    # ends in a version number (3.12, 20.1.0) is software. Must come before "moved to".
    (rf"{S} (?:moved|switched|shifted) (?:over |back )?to (?P<v>[A-Za-z][\w+#.\- ]*? v?\d+(?:\.\d+)+)", "runs"),
    (rf"{S} (?:moved|relocated|shifted) (?:back )?to {V}", "lives_in"),
    (rf"{S} (?:am |is |are |was )?(?:living|staying|based) in {V}", "lives_in"),
    (rf"{S} (?:live|lives|lived|stay|stays|stayed) in {V}", "lives_in"),
    (rf"{S} (?:am|is|are|was) an? (?P<role>.+?) (?:at|for) {V}", "works_at"),
    # Before the plain "works at" pattern, which would read the subject as "Ravi started".
    (rf"{S} (?:started|starts|began) (?:a job |work |working |a new job )?(?:at|with|for) {V}", "works_at"),
    (rf"{S} (?:am |is |are )?(?:work|works|worked|working) (?:at|for|in) {V}", "works_at"),
    (rf"{S} (?:joined|joins) {V}", "works_at"),
    # "My sister got a job at TCS", "Ravi started working at Wipro", "got hired by"
    (rf"{S} (?:got|gets|found|landed) (?:a |an |her |his |their |my )?(?:new )?job (?:at|with|in) {V}", "works_at"),
    (rf"{S} (?:got|was|were) hired (?:at|by) {V}", "works_at"),
    (rf"{S} (?:am|is|are) (?P<v>(?:a )?(?:vegetarian|vegan|pescatarian|non[- ]vegetarian))", "diet"),
    (rf"{S} (?:eat|eats|ate) (?P<v>meat|fish|chicken|eggs|beef|pork)", "diet"),
    (rf"{S} (?:drink|drinks|drank) {V}", "drinks"),
    (rf"{S} (?:dislike|dislikes|hate|hates|don't like|doesn't like) {V}", "dislikes"),
    (rf"{S} (?:like|likes|love|loves|enjoy|enjoys|liked|loved)(?: to)? {V}", "likes"),
    (rf"{S} (?:speak|speaks|spoke) {V}", "speaks"),
    (rf"{S} (?:am|is|are) (?P<v>\d{{1,3}}) (?:years?|yrs) old", "age"),
    (rf"{S} (?:am|is|are|was) from {V}", "hometown"),
    (rf"{S} (?:am|is|are) allergic to {V}", "allergic_to"),
    (rf"{S} (?:runs|run|is running|are running|uses|use) {V}", "runs"),
    (rf"{S} (?:migrated|upgraded|was upgraded|has been upgraded|was migrated) to {V}", "runs"),
    (rf"{S} (?:own|owns|have|has) (?:a |an )?{V}", "owns"),
]
COMPILED = [(re.compile(p, re.I), attribute) for p, attribute in PATTERNS]

# Words that add nothing to the fact: "I ALSO enjoy chess", "I NOW live in Pune".
FILLER = re.compile(
    r"\b(?:also|really|now|still|currently|actually|just|recently|anymore|any more|"
    r"nowadays|these days|at the moment)\b",
    re.I,
)

# Chat openers that come before the real sentence: "hey, so I moved to Pune".
OPENERS = re.compile(
    r"^(?:(?:hey|hi|hello|ok|okay|so|well|um+|uh+|oh|btw|by the way|fyi|guess what|"
    r"anyway|just so you know|also|and|but)\b[\s,!.:;-]*)+",
    re.I,
)

# Words that mean "this is NOT true". Memory stores what is true, so these
# sentences are refused politely instead of being stored wrongly.
NEGATION = re.compile(
    r"\b(?:don't|doesn't|didn't|do not|does not|did not|no longer|not|never|isn't|"
    r"aren't|wasn't|stopped)\b",
    re.I,
)

# A subject made of these words is a broken guess, e.g. "hey, so I" or "I don't".
BAD_SUBJECT_WORDS = {
    "i", "me", "you", "we", "they", "he", "she", "it", "have", "has", "had", "been",
    "do", "does", "did", "don't", "doesn't", "didn't", "so", "hey", "hi", "just",
    "and", "but", "is", "am", "are", "was", "were", "will", "would", "not", "never",
}

# ---------------------------------------------------------------------------
# Relative dates: "yesterday", "last week", "3 months ago"
# ---------------------------------------------------------------------------
NUMBER_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}
RELATIVE_DATE = re.compile(
    r"\b(?:(yesterday|today|last week|last month|last year|this month|this year)"
    r"|(\d+|a|an|one|two|three|four|five|six|seven|eight|nine|ten)\s+(day|week|month|year)s?\s+ago)\b",
    re.I,
)


def _months_back(day: date, months: int) -> date:
    """The same day `months` months earlier (the 28th at most, so it always exists)."""
    total = day.year * 12 + (day.month - 1) - months
    return date(total // 12, total % 12 + 1, min(day.day, 28))


def extract_relative_date(text: str, today: date) -> tuple[str, str | None]:
    """Find "last week", "2 years ago"…; return (text without it, ISO date or None)."""
    match = RELATIVE_DATE.search(text)
    if not match:
        return text, None
    word = (match[1] or "").lower()
    if word == "today":
        found = today
    elif word == "yesterday":
        found = today - timedelta(days=1)
    elif word == "last week":
        found = today - timedelta(days=7)
    elif word == "last month":
        found = _months_back(today, 1).replace(day=1)
    elif word == "last year":
        found = date(today.year - 1, 1, 1)
    elif word == "this month":
        found = today.replace(day=1)
    elif word == "this year":
        found = date(today.year, 1, 1)
    else:
        amount = int(match[2]) if match[2].isdigit() else NUMBER_WORDS[match[2].lower()]
        unit = match[3].lower()
        if unit == "day":
            found = today - timedelta(days=amount)
        elif unit == "week":
            found = today - timedelta(weeks=amount)
        elif unit == "month":
            found = _months_back(today, amount)
        else:
            found = _months_back(today, 12 * amount)
    return text[: match.start()] + " " + text[match.end():], found.isoformat()


def clean(text: str) -> str:
    """Tidy a sentence: straight quotes, expand "I'm", drop filler and end punctuation."""
    text = text.replace("’", "'").replace("‘", "'").strip()
    text = OPENERS.sub("", text)                                    # "hey, so …"
    text = re.sub(r"\bI'm\b", "I am", text, flags=re.I)
    text = re.sub(r"\bI've\b", "I have", text, flags=re.I)
    # "I have been working at Google" -> "I working at Google" (the patterns know "working").
    text = re.sub(r"\b(?:have|has|had)\s+been\s+(\w+ing)\b", r"\1", text, flags=re.I)
    text = FILLER.sub(" ", text)
    text = re.sub(r"\s+too\s*([.!?]*)$", r"\1", text, flags=re.I)  # "chess too"
    text = " ".join(text.split())
    return text.strip(" .!?,;:")


def resolve_subject(subject: str, name: str) -> str:
    """Turn "I"/"me" into the user's name, and "my brother" into "Richal's brother"."""
    subject = subject.strip()
    lower = subject.lower()
    if lower in {"i", "me", "my", "myself"}:
        return name
    # "my friend Ravi" / "my best friend Ravi" is about Ravi: file it under the name.
    named = re.fullmatch(r"(?i)my (?:\w+ ){1,2}((?-i:[A-Z][a-z]+))", subject)
    if named:
        return named.group(1)
    if lower.startswith("my "):
        return f"{_possessive(name)} {subject[3:]}"
    return subject


# ---------------------------------------------------------------------------
# Dependency sentences: "Library X needs Python 3.11 on Server A".
# Checked BEFORE the normal patterns ("only works in" must not become works_at).
# ---------------------------------------------------------------------------
T = r"(?P<t>.+?)"
NEEDS_WORDS = "needs|need|requires|require|depends on|only works with|only runs on|works only with"
NEEDS = rf"(?:{NEEDS_WORDS})"
DEPENDENCY_PATTERNS = [
    # "Library X needs Python 3.11 on Server A" -> relies on what Server A runs
    ("on", re.compile(rf"{S} {NEEDS} {V} on {T}", re.I)),
    # "My commute depends on where I live"
    ("where", re.compile(rf"{S} depends on where {T} (?:live|lives)", re.I)),
    # "The build depends on Server A's Python version"
    ("attr", re.compile(rf"{S} depends on {T}'s (?P<a>[\w ]+)", re.I)),
    # "Library X needs Python 3.11" / "My gym pass only works in Delhi"
    ("value", re.compile(rf"{S} (?:{NEEDS_WORDS}|only works in|only works on|works only in) {V}", re.I)),
]


def is_relation(words: str) -> bool:
    """True for "sister", "best friend Meera", "little brother": a person, not a topic."""
    from memorymesh.notes import RELATION_ADJECTIVES, RELATIONS  # notes imports parser too
    return bool(re.fullmatch(rf"(?i)(?:(?:{RELATION_ADJECTIVES}) )?(?:{RELATIONS})(?: \w+)?", words.strip()))


def _possessive(name: str) -> str:
    """"Richal" -> "Richal's", the speaker "You" -> "Your"."""
    if name == SPEAKER:
        return "Your"
    return name + ("'" if name.endswith("s") else "'s")


def parse_dependency(text: str, name: str, context: str, valid_from: str | None) -> Parsed | None:
    """Understand a "this needs that" sentence, or return None."""
    for kind, pattern in DEPENDENCY_PATTERNS:
        match = pattern.fullmatch(text)
        if not match:
            continue
        groups = match.groupdict()
        subject = resolve_subject(groups["s"], name)
        target = resolve_subject(groups["t"], name) if groups.get("t") else None
        if kind == "on":
            value = groups["v"].strip()
            depends_on = (target, "runs", value)
            attribute = "requires"
        elif kind == "where":
            value = f"where {target} lives"
            depends_on = (target, "lives_in", None)
            attribute = "depends_on"
        elif kind == "attr":
            value = f"{_possessive(target)} {groups['a'].strip()}"
            depends_on = (target, groups["a"], None)
            attribute = "depends_on"
        else:
            value = groups["v"].strip()
            depends_on = (None, None, value)
            attribute = "requires"
        parsed = Parsed(subject, attribute, value, context, valid_from, depends_on)
        if looks_valid(parsed):
            return parsed
    return None


def looks_valid(parsed: Parsed) -> bool:
    """Refuse instead of guessing: reject results that are clearly broken.

    Without this, "hey, so I moved to Pune" became subject "hey, so I", and
    "I moved to Pune and I work at TCS" became the city "Pune and I work at TCS".
    """
    subject_words = parsed.subject.lower().split()
    if not 1 <= len(subject_words) <= 5 or "," in parsed.subject:
        return False
    # The speaker ("You", "Your brother") is a real subject, not a stray pronoun.
    if parsed.subject == SPEAKER or parsed.subject.startswith("Your "):
        subject_words = subject_words[1:]
    if any(word in BAD_SUBJECT_WORDS for word in subject_words):
        return False
    value_words = parsed.value.split()
    if not 1 <= len(value_words) <= 10:
        return False
    # A value that contains a new clause ("Pune and I work at TCS") is two facts glued together.
    if re.search(r"\b(?:i|i'm|my|we|he|she|they)\b", parsed.value, re.I):
        return False
    return 1 <= len(parsed.attribute.split()) <= 4


def parse_sentence(sentence: str, name: str, today: date | None = None) -> Parsed:
    """Understand ONE simple English sentence, or raise ParseError.

    `today` is used for relative dates like "last week" (tests pass a fixed day).
    """
    today = today or date.today()
    text = clean(sentence)
    text, valid_from = extract_date(text)
    text, relative = extract_relative_date(text, today)
    valid_from = valid_from or relative
    text, context = extract_context(text)
    text = clean(text)  # tidy again after removing the date/context

    dependency = parse_dependency(text, name, context, valid_from)
    if dependency:
        return dependency

    for pattern, attribute in COMPILED:
        match = pattern.fullmatch(text)
        if not match:
            continue
        groups = match.groupdict()
        if attribute is None and not groups.get("s") and is_relation(groups["a"]):
            # "my sister is a doctor" is about the sister, not the speaker's
            # "sister" attribute: let the other patterns (or the AI) read it.
            continue
        subject = resolve_subject(groups.get("s") or "I", name)
        value = groups["v"].strip(" .!?,;:\"'")
        if attribute is None:  # the sentence named its own attribute
            attribute = groups["a"]
        if attribute == "diet" and normalize_word(value) in {"meat", "fish", "chicken", "eggs", "beef", "pork"}:
            value = f"eats {value}"
        if groups.get("role"):  # "I am a data analyst at Infosys"
            role = groups["role"].strip()
            article = "an" if role[:1].lower() in "aeiou" else "a"
            value = f"{value} as {article} {role}"
        parsed = Parsed(subject, attribute, value, context, valid_from)
        if subject and value and looks_valid(parsed):
            return parsed

    if NEGATION.search(text):
        raise NegationError(NEGATION_HELP)
    raise ParseError("Sentence did not match any known pattern.")


# ---------------------------------------------------------------------------
# Whole chat messages: several sentences, or "…and…" joining two facts.
# ---------------------------------------------------------------------------
# Split "X and I Y" / "X, but my Z…": only where a NEW subject follows, so
# "I drink tea and coffee" stays one fact.
CLAUSE_SPLIT = re.compile(
    r"\s*,?\s+(?i:and|but|plus|also)\s+(?=(?i:i|i'm|i've|my|also)\b|[A-Z])"
)


@dataclass
class ChatExtraction:
    """What a chat message contained: the facts understood, and the bits that weren't."""

    facts: list[Parsed]
    not_understood: list[tuple[str, str]]  # (the text, a friendly reason)
    texts: list[str] = field(default_factory=list)  # the words each fact came from


def _try(sentence: str, name: str, today: date | None) -> Parsed | ParseError:
    """parse_sentence, but return the error instead of raising it."""
    try:
        return parse_sentence(sentence, name, today)
    except ParseError as error:
        return error


def extract_facts(message: str, name: str, today: date | None = None) -> ChatExtraction:
    """Find every fact in a chat message, e.g.
    "Hey! I moved to Pune last week and I work at TCS now." -> two facts.
    """
    facts, skipped, texts = [], [], []
    # Sentences first (". ! ? ;" or new lines), then "…and I…" inside each.
    for sentence in re.split(r"(?<=[.!?;])\s+|\n+", message):
        if not clean(sentence):
            continue
        parts = [p for p in CLAUSE_SPLIT.split(sentence) if clean(p)]
        results = [_try(part, name, today) for part in parts]
        if len(parts) > 1 and not all(isinstance(r, Parsed) for r in results):
            # Splitting didn't work out; maybe the whole sentence is one fact.
            whole = _try(sentence, name, today)
            if isinstance(whole, Parsed):
                parts, results = [sentence], [whole]
        for part, result in zip(parts, results):
            if isinstance(result, Parsed):
                facts.append(result)
                texts.append(clean(part))
            else:
                reason = str(result) if result.friendly else "I couldn't turn this into a fact."
                skipped.append((clean(part), reason))
    return ChatExtraction(facts, skipped, texts)


def normalize_word(text: str) -> str:
    """Lower-case and trim one word or phrase."""
    return text.strip().lower()


# ---------------------------------------------------------------------------
# Optional: ask the LLM when the patterns above don't understand a sentence.
# ---------------------------------------------------------------------------
LLM_PROMPT = """Turn the user's sentence into ONE fact. The speaker is called NAME;
use that name whenever they say I, me or my.
Reply with ONLY a JSON object:
{"subject": "...", "attribute": "...", "value": "...",
 "context": "general", "valid_from": "YYYY-MM-DD or null"}
- attribute: short snake_case. Prefer one of: lives_in, works_at, drinks, diet,
  likes, dislikes, speaks, age, hometown, runs, owns.
- context: general, work, home... (where the fact applies).
- valid_from: only if the sentence mentions a date; otherwise null."""


def parse_with_llm(sentence: str, name: str, client=None) -> Parsed:
    """Ask the LLM to understand a sentence. Raises on any problem."""
    client = client or llm.make_client()
    reply = llm.ask(client, config.llm_model(), LLM_PROMPT.replace("NAME", name), sentence,
                    seconds=config.AI_READ_SECONDS)
    match = re.search(r"\{.*\}", reply, re.DOTALL)
    if not match:
        raise ParseError("LLM reply contained no JSON.")
    data = json.loads(match.group(0))

    subject = str(data.get("subject") or "").strip()
    attribute = str(data.get("attribute") or "").strip()
    value = str(data.get("value") or "").strip()
    if not (subject and attribute and value):
        raise ParseError("LLM reply was missing subject, attribute or value.")
    context = str(data.get("context") or "general").strip() or "general"
    valid_from = str(data.get("valid_from") or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", valid_from):
        valid_from = None
    return Parsed(subject, attribute, value, context, valid_from)


# ---------------------------------------------------------------------------
# The AI reader: ANY sentence -> one or more facts, checked before we trust them.
# ---------------------------------------------------------------------------
EXTRACT_PROMPT = """You turn what a person says into facts for a memory system.
The speaker is called NAME; use that name whenever they say I, me or my.
Today is TODAY.

Reply with ONLY a JSON object:
{"facts": [{"subject": "...", "attribute": "...", "value": "...",
            "context": "general", "valid_from": "YYYY-MM-DD or null"}]}

Rules:
- One sentence can hold several facts: "Riya is kind and lives in Pune" gives two.
- subject: who or what the fact is about (a name as written, or NAME).
  For the speaker's family, friends or things, copy their words exactly:
  "my sister got a job at TCS" -> subject "my sister" (NOT NAME, NOT "your sister").
  A named person stays by name: "my friend Ravi lives in Goa" -> subject "Ravi".
- "got a job at X" / "started working at X" -> attribute works_at, value "X".
- "Meera is a doctor in Chennai" (no company named) -> attribute description,
  value "a doctor in Chennai". works_at is only for a company or organisation.
- attribute: short snake_case. Use one of these when it fits: lives_in, works_at,
  drinks, diet, likes, dislikes, speaks, age, hometown, allergic_to, runs, owns,
  description (what someone or something is like, e.g. kind, a doctor, tall).
  For an action, use the sentence's verb as the attribute and the rest as the value:
  "Asha plays the violin" -> attribute "plays", value "the violin".
- value: copy the words from the sentence; never add information that isn't there.
  "I work at Infosys as a data analyst" -> works_at "Infosys as a data analyst".
- context: "general", unless the sentence limits WHERE or WHEN the fact applies
  ("I drink coffee at work" -> "work"). Working at a company is "general".
- valid_from: convert any date or time in the sentence to YYYY-MM-DD using today's
  date ("last week" = 7 days ago, "in March 2026" = 2026-03-01); otherwise null.
- If the sentence holds no fact (a greeting, a question, a feeling about nothing
  specific), or you are unsure, reply {"facts": []}."""

MAX_AI_FACTS = 8
ATTRIBUTE_NAME = re.compile(r"[a-z][a-z0-9_]{1,30}")
SELF_WORDS = {"i", "me", "my", "myself", "mine"}


def _stem(word: str) -> str:
    """"cars" -> "car", "kindness" stays: a crude match for singular/plural."""
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


GLUE_WORDS = {"a", "an", "the", "as"}


def grounded(value: str, sentence: str) -> bool:
    """True when every meaningful word of `value` appears in what was typed.

    This is the "never store blindly" check: the AI may only REPEAT words, never
    invent them ("Riya is kind" can't come back as "Riya is a nurse").
    """
    typed = {_stem(w) for w in re.findall(r"[\w.']+", sentence.lower())}
    # Little joining words don't add information: the AI may write "TCS as a
    # tester" (our own format for jobs) even when "as" wasn't typed.
    words = [w for w in re.findall(r"[\w.']+", value.lower()) if w not in GLUE_WORDS]
    return bool(words) and all(_stem(w) in typed for w in words)


def ai_subject(subject: str, sentence: str, name: str) -> str | None:
    """Who an AI fact is about, filed the same way the patterns file it.

    "I" -> the speaker; "my sister" -> "Your sister" (or "Richal's sister"), so a
    sister's job is never filed under the speaker. The AI often answers "your
    sister" or "You's sister" even though the person typed "my sister": that is
    the same person, so we accept it when "my <relation>" really was typed.
    None = someone who isn't in the sentence (invented).
    """
    # "Your best friend, Meera" / "Meera (your best friend)" -> plain words.
    subject = " ".join(re.sub(r"\(.*?\)|,", " ", subject).split())
    lower = subject.lower()
    if lower in SELF_WORDS or lower == name.lower():
        return name
    # "my sister" / "your sister" / "You's sister" / "Richal's sister" -> the relation.
    owners = ["my", "your", "you's", re.escape(name.lower()) + "'s?", re.escape(name.lower()) + "'"]
    owned = re.fullmatch(rf"(?:{'|'.join(owners)})\s+(.+)", lower)
    relation = owned.group(1) if owned else lower
    typed = re.search(rf"\bmy\s+{re.escape(relation)}\b", sentence, re.I)
    if typed:
        # Use the words as TYPED, so "my best friend Meera" keeps the capital and
        # resolve_subject files it under "Meera".
        return resolve_subject(typed.group(0), name)
    if not grounded(subject, sentence):
        return None
    return subject[:1].upper() + subject[1:]  # "riya" -> "Riya" on the cards


def check_ai_fact(item, sentence: str, name: str) -> Parsed | None:
    """One fact from the AI, checked strictly. None = not trustworthy, dropped."""
    if not isinstance(item, dict):
        return None
    subject = str(item.get("subject") or "").strip()
    attribute = re.sub(r"[\s-]+", "_", str(item.get("attribute") or "").strip().lower())
    value = str(item.get("value") or "").strip().rstrip(".")
    if not (subject and value and ATTRIBUTE_NAME.fullmatch(attribute)):
        return None
    subject = ai_subject(subject, sentence, name)
    if subject is None:
        return None  # a person or thing that isn't in the sentence
    if not grounded(value, sentence):
        return None  # words that weren't typed: invented
    context = str(item.get("context") or "general").strip().lower() or "general"
    if not re.fullmatch(r"[a-z][a-z ]{0,20}", context):
        context = "general"
    valid_from = str(item.get("valid_from") or "")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", valid_from):
        valid_from = None
    return Parsed(subject, attribute, value, context, valid_from)


def why_dropped(item, sentence: str, name: str) -> str:
    """Which check an AI fact failed, in a few words with nothing the visitor typed."""
    if not isinstance(item, dict):
        return "not a fact object"
    subject = str(item.get("subject") or "").strip()
    attribute = re.sub(r"[\s-]+", "_", str(item.get("attribute") or "").strip().lower())
    value = str(item.get("value") or "").strip().rstrip(".")
    if not (subject and value):
        return "missing subject or value"
    if not ATTRIBUTE_NAME.fullmatch(attribute):
        return "attribute not snake_case"
    if ai_subject(subject, sentence, name) is None:
        return "subject not in your words"
    if not grounded(value, sentence):
        # Only the AI's OWN extra words: by definition the visitor didn't type them.
        typed = {_stem(w) for w in re.findall(r"[\w.']+", sentence.lower())}
        extra = [w for w in re.findall(r"[\w.']+", value.lower())
                 if _stem(w) not in typed and w not in GLUE_WORDS]
        return f"{attribute}: value has untyped words {extra[:4]}"
    return "other"


def extract_with_llm(sentence: str, name: str, today: date | None = None, client=None) -> list[Parsed]:
    """Ask the AI for every fact in a sentence. Only checked facts come back.

    Raises ParseError when the AI found nothing trustworthy (or the reply was
    broken), so the caller can fall back to the built-in patterns.
    """
    today = today or date.today()
    client = client or llm.make_client()
    prompt = EXTRACT_PROMPT.replace("NAME", name).replace("TODAY", today.isoformat())
    reply = llm.ask(client, config.llm_model(), prompt, sentence, seconds=config.AI_READ_SECONDS)
    match = re.search(r"\{.*\}", reply, re.DOTALL)
    if not match:
        raise ParseError("The AI's reply contained no JSON.")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as error:
        raise ParseError("The AI's reply was not valid JSON.") from error
    items = data.get("facts") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ParseError("The AI's reply had no list of facts.")
    facts = [f for f in (check_ai_fact(i, sentence, name) for i in items[:MAX_AI_FACTS]) if f]
    if not facts:
        # Say WHICH check failed (for /health), never the words themselves.
        reasons = sorted({why_dropped(i, sentence, name) for i in items[:MAX_AI_FACTS]})
        raise ParseError("The AI found no fact it could back up with your words"
                         + (f" ({'; '.join(reasons)})." if reasons else " (it found none)."))
    for fact in facts:
        if fact.valid_from is None:
            fact.valid_from = date_near(fact.value, sentence, today)
    return facts


def date_near(value: str, sentence: str, today: date) -> str | None:
    """Backup for the AI: a date in the part of the sentence this fact came from.

    "I moved to Mumbai last week and I work at Infosys": "Mumbai" gets last
    week's date, "Infosys" none. Uses the same date readers as the patterns.
    """
    first_word = (re.findall(r"\w+", value.lower()) or [""])[0]
    for clause in re.split(r",|;|\b(?:and|but)\b", sentence, flags=re.I):
        if first_word and first_word in clause.lower():
            _, iso = extract_relative_date(clause, today)
            if iso is None:
                _, iso = extract_date(clause)
            return iso
    return None
