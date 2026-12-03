"""Optional LLM engine: asks a language model to make the decision.

It talks to any "OpenAI-compatible" API (Groq, Gemini, ...) through the
`openai` library. It is only used when an API key is set.

The golden rule: an LLM can be slow, offline, rate-limited, or just reply with
nonsense. So decide() checks the reply very strictly and RAISES LLMError when
anything is off. engine.py catches that and falls back to the rules, so the
app never breaks because of the LLM.
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as WaitTooLong

from openai import OpenAI

from memorymesh import config
from memorymesh.models import (
    COEXIST, MODIFY, REJECT, REPLACE, Decision, Fact, Memory,
)
from memorymesh.rules import day

# ADD is not allowed here: the engine only asks the LLM when there IS an
# existing memory to compare with.
ALLOWED_ACTIONS = {REPLACE, MODIFY, COEXIST, REJECT}

# Instructions for the model. Clear definitions + "reply with JSON only"
# make the answer easy to check by code.
SYSTEM_PROMPT = """You are the conflict resolver of a long-term memory system.
A NEW fact arrives. Compare it with the EXISTING memories about the same
subject and attribute, and choose exactly one action:

- REPLACE: the new fact supersedes an existing one (the old one stopped being true).
- MODIFY: the new fact is a more detailed version of an existing one (both true).
- COEXIST: both can be true at the same time (different context, or the
  attribute can hold several values, like hobbies).
- REJECT: the new fact should not be believed: it duplicates an existing
  memory, is outdated (describes an earlier time), or has clearly weaker
  evidence (lower confidence or less reliable source).

Source reliability, most to least: user, document, chat_inference, other.

Reply with ONLY a JSON object, no other text:
{"action": "REPLACE|MODIFY|COEXIST|REJECT",
 "related_memory_id": <id of the existing memory you compared with>,
 "reason": "<one or two short sentences a non-expert can understand>"}"""


class LLMError(Exception):
    """Raised when the LLM can't be reached or gives an unusable answer."""


def make_client() -> OpenAI:
    """Create an API client from the settings in .env."""
    if not config.llm_configured():
        raise LLMError("No AI key is set.")
    return OpenAI(
        api_key=config.llm_api_key(),
        base_url=config.llm_base_url(),
        timeout=config.LLM_TIMEOUT_SECONDS,
        max_retries=0,  # no hidden retries: a slow or busy AI falls back at once
    )


# A few helper threads, so a slow AI can be given up on after a deadline.
_WAITERS = ThreadPoolExecutor(max_workers=4, thread_name_prefix="ai")


def _ask_now(client, model: str, system: str, user: str) -> str:
    """Send one chat request and wait for the reply text."""
    response = client.chat.completions.create(
        model=model,
        temperature=0,  # 0 = as predictable as possible: same input, same answer
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    return response.choices[0].message.content or ""


def ask(client, model: str, system: str, user: str, seconds: float | None = None) -> str:
    """Send one chat request and return the reply text.

    seconds = a HARD deadline. The client's own timeout only limits each wait
    for data (free services kept us waiting minutes), so we stop waiting
    ourselves: after `seconds`, LLMError, and the caller falls back at once.
    """
    if seconds is None:
        return _ask_now(client, model, system, user)
    future = _WAITERS.submit(_ask_now, client, model, system, user)
    try:
        return future.result(timeout=seconds)
    except WaitTooLong:
        raise LLMError(f"The AI took longer than {seconds:g} s.") from None


def build_prompt(fact: Fact, existing: list[Memory]) -> str:
    """Describe the new fact and existing memories as JSON for the model."""
    new = {
        "subject": fact.subject, "attribute": fact.attribute, "value": fact.value,
        "original_text": fact.text, "context": fact.context, "source": fact.source,
        "confidence": fact.confidence, "valid_from": fact.valid_from,
    }
    old = [
        {
            "id": m.id, "value": m.value, "original_text": m.text,
            "context": m.context, "source": m.source,
            "confidence": m.confidence, "valid_from": m.valid_from,
        }
        for m in existing
    ]
    return (
        "NEW fact:\n" + json.dumps(new, indent=2)
        + "\n\nEXISTING memories:\n" + json.dumps(old, indent=2)
    )


def parse_reply(reply: str, fact: Fact, existing: list[Memory]) -> Decision:
    """Turn the model's text into a Decision, or raise LLMError if it's unusable.

    Every check here protects the database from a confused model.
    """
    # Models sometimes wrap JSON in ```json fences or add a sentence around it,
    # so grab everything from the first "{" to the last "}".
    match = re.search(r"\{.*\}", reply, re.DOTALL)
    if not match:
        raise LLMError("Reply contained no JSON.")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as error:
        raise LLMError(f"Reply was not valid JSON: {error}") from error
    if not isinstance(data, dict):
        raise LLMError("Reply JSON was not an object.")

    action = str(data.get("action", "")).strip().upper()
    if action not in ALLOWED_ACTIONS:
        raise LLMError(f"Unknown action {action!r}.")

    # The model must point at one of the memories we actually showed it.
    memories_by_id = {m.id: m for m in existing}
    try:
        related_id = int(data.get("related_memory_id"))
    except (TypeError, ValueError) as error:
        raise LLMError("related_memory_id is missing or not a number.") from error
    if related_id not in memories_by_id:
        raise LLMError(f"related_memory_id {related_id} is not an existing memory.")

    reason = str(data.get("reason", "")).strip()
    if not reason:
        raise LLMError("Reply had no reason.")

    # REPLACE closes the old memory at the new fact's start date. If the new
    # fact is OLDER, that would create an impossible timeline, so refuse.
    related = memories_by_id[related_id]
    if action == REPLACE and fact.valid_from and day(fact.valid_from) < day(related.valid_from):
        raise LLMError("REPLACE with an older fact would break the timeline.")

    return Decision(action, reason[:500], related_id, engine="llm")


def decide(fact: Fact, existing: list[Memory], client=None) -> Decision:
    """Ask the LLM to decide. Raises LLMError (or an API error) on any problem.

    `client` can be passed in by tests to avoid real network calls.
    """
    if not existing:
        raise LLMError("Nothing to compare with; the rules handle ADD.")
    client = client or make_client()
    reply = ask(client, config.llm_model(), SYSTEM_PROMPT, build_prompt(fact, existing))
    return parse_reply(reply, fact, existing)


def check_connection(client=None) -> str:
    """Send a tiny request to check the key, URL and model work. Returns the reply."""
    client = client or make_client()
    reply = ask(client, config.llm_model(), "You are a connection test.",
                "Reply with the single word OK.")
    return reply.strip()
