"""Turn a plain-English sentence into the parts of a Fact.

    "I moved to Pune in March 2026"
        -> subject "Richal", attribute "lives_in", value "Pune", valid_from "2026-03-01"

parse_sentence() works offline using a list of sentence patterns (regular
expressions). If none match, the app can optionally ask the LLM with
parse_with_llm(). Neither function changes the memory itself.
"""

import json
import re
from dataclasses import dataclass
from datetime import date

from memorymesh import config, llm


@dataclass
class Parsed:
    """What we understood from a sentence."""

    subject: str
    attribute: str
    value: str
    context: str = "general"
    valid_from: str | None = None  # ISO date, or None if no date was mentioned


class ParseError(ValueError):
    """Raised when a sentence doesn't match any pattern we know."""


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
    (rf"{S} (?:moved|relocated|shifted) (?:back )?to {V}", "lives_in"),
    (rf"{S} (?:am |is |are |was )?(?:living|staying|based) in {V}", "lives_in"),
    (rf"{S} (?:live|lives|lived|stay|stays|stayed) in {V}", "lives_in"),
    (rf"{S} (?:am|is|are|was) an? (?P<role>.+?) (?:at|for) {V}", "works_at"),
    (rf"{S} (?:am |is |are )?(?:work|works|worked|working) (?:at|for|in) {V}", "works_at"),
    (rf"{S} (?:joined|joins) {V}", "works_at"),
    (rf"{S} (?:am|is|are) (?P<v>(?:a )?(?:vegetarian|vegan|pescatarian|non[- ]vegetarian))", "diet"),
    (rf"{S} (?:eat|eats|ate) (?P<v>meat|fish|chicken|eggs|beef|pork)", "diet"),
    (rf"{S} (?:drink|drinks|drank) {V}", "drinks"),
    (rf"{S} (?:dislike|dislikes|hate|hates|don't like|doesn't like) {V}", "dislikes"),
    (rf"{S} (?:like|likes|love|loves|enjoy|enjoys|liked|loved)(?: to)? {V}", "likes"),
    (rf"{S} (?:speak|speaks|spoke) {V}", "speaks"),
    (rf"{S} (?:am|is|are) (?P<v>\d{{1,3}}) (?:years?|yrs) old", "age"),
    (rf"{S} (?:am|is|are|was) from {V}", "hometown"),
    (rf"{S} (?:runs|run|is running|are running|uses|use) {V}", "runs"),
    (rf"{S} (?:migrated|upgraded|was upgraded|has been upgraded|was migrated) to {V}", "runs"),
    (rf"{S} (?:own|owns|have|has) (?:a |an )?{V}", "owns"),
]
COMPILED = [(re.compile(p, re.I), attribute) for p, attribute in PATTERNS]

# Words that add nothing to the fact: "I ALSO enjoy chess", "I NOW live in Pune".
FILLER = re.compile(r"\b(?:also|really|now|still|currently|actually|just|recently)\b", re.I)


def clean(text: str) -> str:
    """Tidy a sentence: straight quotes, expand "I'm", drop filler and end punctuation."""
    text = text.replace("’", "'").replace("‘", "'").strip()
    text = re.sub(r"\bI'm\b", "I am", text, flags=re.I)
    text = re.sub(r"\bI've\b", "I have", text, flags=re.I)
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
    if lower.startswith("my "):
        owner = name + ("'" if name.endswith("s") else "'s")
        return f"{owner} {subject[3:]}"
    return subject


def parse_sentence(sentence: str, name: str) -> Parsed:
    """Understand a simple English sentence, or raise ParseError."""
    text, valid_from = extract_date(clean(sentence))
    text, context = extract_context(text)
    text = clean(text)  # tidy again after removing the date/context

    for pattern, attribute in COMPILED:
        match = pattern.fullmatch(text)
        if not match:
            continue
        groups = match.groupdict()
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
        if subject and value:
            return Parsed(subject, attribute, value, context, valid_from)

    raise ParseError("Sentence did not match any known pattern.")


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
    reply = llm.ask(client, config.llm_model(), LLM_PROMPT.replace("NAME", name), sentence)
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
