"""The engine: the one function the rest of the app calls to learn a new fact.

add_fact() does five things:
  1. Look up active memories about the same subject + attribute.
  2. Decide: ask the LLM if it's enabled, otherwise (or if it fails) the rules.
  3. Save the new fact, and retire the old memory if needed.
  4. Log the decision in the "conflicts" table, with its reason.
  5. Check dependencies: facts relying on a changed topic get "needs review".
"""

import sqlite3
from dataclasses import replace
from datetime import datetime

from memorymesh import config, db, dependencies, llm, rules
from memorymesh.models import (
    ACTIVE,
    MODIFY,
    REJECT,
    REJECTED,
    REPLACE,
    SUPERSEDED,
    AddResult,
    Decision,
    Fact,
    Memory,
)


def now_iso() -> str:
    """Current local time as ISO-8601 text, e.g. "2026-12-01T14:30:00"."""
    return datetime.now().isoformat(timespec="seconds")


def choose_decision(fact: Fact, existing: list[Memory], use_llm: bool) -> Decision:
    """Ask the LLM when allowed and useful; fall back to the rules otherwise."""
    # With nothing to compare against, the answer is always ADD: no need to
    # spend an API call on it. And the AI only judges conflicts when allowed
    # (config.llm_judges_conflicts: the online server lets the rules judge).
    if not use_llm or not existing or not config.llm_judges_conflicts():
        return rules.decide(fact, existing)

    try:
        return llm.decide(fact, existing)
    except Exception as error:
        # Catching EVERY error is deliberate here: network down, bad key,
        # timeout, rate limit or a nonsense reply must never crash the app.
        decision = rules.decide(fact, existing)
        decision.reason += f" (LLM unavailable, used rules: {str(error)[:120]})"
        return decision


def add_fact(conn: sqlite3.Connection, fact: Fact, use_llm: bool | None = None) -> AddResult:
    """Compare a new fact with memory, decide, save, and return the result.

    use_llm: True/False to force a choice; None (default) means "use the LLM
    if an API key is configured".
    """
    if use_llm is None:
        use_llm = config.llm_configured()

    created_at = now_iso()

    # A fact with no date is assumed to be true from now on. `replace` makes a
    # copy with one field changed, so we don't modify the caller's object.
    if not fact.valid_from:
        fact = replace(fact, valid_from=created_at)

    # Step 1: what do we already believe about this?
    existing = db.find_active(conn, fact.subject, fact.attribute)

    # Step 2: decide (LLM if enabled, rules otherwise or as fallback).
    decision = choose_decision(fact, existing, use_llm)

    # Steps 3 and 4 run inside one transaction: "with conn" saves everything
    # together, or nothing at all if an error happens halfway.
    with conn:
        # Rejected facts are still stored (status "rejected") so the history
        # shows what was offered and why it was turned down.
        status = REJECTED if decision.action == REJECT else ACTIVE
        memory_id = db.insert_memory(conn, fact, status, created_at)

        if decision.action == REPLACE:
            # The old fact STOPPED being true when the new one started.
            db.close_memory(conn, decision.related_memory_id, SUPERSEDED,
                            valid_to=fact.valid_from)
        elif decision.action == MODIFY:
            # The old fact is still true, just less detailed, so valid_to
            # stays empty. Only the status changes, so it is no longer shown
            # as the current version.
            db.close_memory(conn, decision.related_memory_id, SUPERSEDED,
                            valid_to=None)

        # ADD has nothing to link to; every other decision gets logged.
        if decision.related_memory_id is not None:
            db.insert_conflict(
                conn,
                new_memory_id=memory_id,
                existing_memory_id=decision.related_memory_id,
                decision=decision.action,
                reason=decision.reason,
                engine=decision.engine,
                created_at=created_at,
            )

        # Step 5: dependency relationships (see dependencies.py).
        warnings = []
        if decision.action in (REPLACE, MODIFY):
            old = db.get_memory(conn, decision.related_memory_id)
            # The old version is history now, so its own open reviews are settled.
            db.resolve_reviews(conn, old.id, created_at, "replaced by a newer fact")
            # Everything that relies on this topic gets checked.
            new = db.get_memory(conn, memory_id)
            warnings += dependencies.on_topic_changed(conn, new, old, created_at)
        if status == ACTIVE and fact.depends_on:
            warnings += dependencies.link(conn, memory_id, fact.depends_on, created_at)

    return AddResult(decision=decision, memory_id=memory_id, warnings=warnings)
