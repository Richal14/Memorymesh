"""Notes: the safety net for sentences that fit no fact pattern.

When neither the AI nor the built-in patterns can turn a sentence into a
fact, MemoryMesh keeps the sentence itself as a "note" instead of throwing it
away. A note still goes through the conflict engine (rules.decide_note
compares it word by word with older notes), so repeats and contradictions
are still caught.

Two things are NOT stored: greetings and filler ("hi", "thanks", "lol"),
because there is nothing to remember in them.
"""

import re

from memorymesh.rules import NOTE, note_words

# Chat filler that carries no memory.
FILLER = {
    "hi", "hello", "hey", "hiya", "yo", "thanks", "thank", "thx", "ty", "ok", "okay",
    "k", "cool", "nice", "great", "lol", "haha", "hmm", "yes", "no", "yeah", "yep",
    "nope", "bye", "goodbye", "sure", "what", "wow", "oh", "please", "sorry", "you",
}

# Words that usually come right after who a sentence is about.
LINKING = r"(?:is|isn't|are|aren't|was|wasn't|were|has|hasn't|have|had|can|can't|will|won't|does|doesn't|did|didn't|seems|looks|feels|got|gets)"


# People (and pets) a speaker talks about as "my …": their notes are filed under
# them ("Your sister"), not under the speaker. Plural/longer words come first.
RELATIONS = (
    r"sisters|sister|brothers|brother|mother|mom|mum|father|dad|parents|wife|husband|"
    r"partner|girlfriend|boyfriend|fiancee|fiance|daughter|son|kids|children|child|baby|"
    r"cousin|aunt|uncle|niece|nephew|grandmother|grandfather|grandma|grandpa|"
    r"friends|friend|roommate|flatmate|neighbour|neighbor|boss|manager|colleague|"
    r"coworker|teacher|mentor|dog|cat"
)
RELATION_ADJECTIVES = r"best|older|younger|elder|little|big|baby|twin|new|old|close"


def is_filler(text: str) -> bool:
    """True when there is nothing to remember: "hi", "thanks!", "lol what"."""
    meaningful, _ = note_words(text)
    return not (meaningful - FILLER)


def note_subject(text: str, name: str) -> str:
    """Who a note is about, so notes about different people are kept apart.

    "riya is a good girl" -> "Riya";  "I can't swim" -> name;
    "the weather was lovely" -> "The weather";  anything unclear -> name.
    """
    cleaned = text.strip()
    # "my sister plays the violin" is about the sister, not the speaker:
    # "Your sister" (or "Richal's sister"); "my friend Ravi …" is about "Ravi".
    family = re.match(rf"(?i)^my ((?:(?:{RELATION_ADJECTIVES}) )?(?:{RELATIONS}))\b(?: ((?-i:[A-Z][a-z]+))\b)?",
                      cleaned)
    if family:
        if family.group(2):
            return family.group(2)
        from memorymesh.parser import resolve_subject  # here: parser is the bigger module
        return resolve_subject("my " + family.group(1).lower(), name)
    if re.match(r"(?i)(i|i'm|i've|my|me)\b", cleaned):
        return name
    # 1–3 words, then a linking word ("is", "has"…); failing that, a verb like
    # "plays" / "crashed". The shortest subject wins ("Mumbai trains are crowded").
    words = r"([a-z][\w'-]*(?: [a-z][\w'-]*){0,2}?)"
    match = (re.match(rf"(?i)^{words} {LINKING}\b", cleaned)
             or re.match(rf"(?i)^{words} [a-z]+(?:s|ed)\b", cleaned))
    if not match:
        return name
    subject = match.group(1)
    if subject.lower() in {"it", "this", "that", "there", "he", "she", "they", "we", "you"}:
        return name  # a pronoun: we can't tell who, so file it under the speaker
    return subject[:1].upper() + subject[1:]


def note_parts(text: str, name: str) -> tuple[str, str, str]:
    """(subject, attribute, value) for a note: the sentence is kept as typed."""
    return note_subject(text, name), NOTE, text.strip().rstrip(".!")
