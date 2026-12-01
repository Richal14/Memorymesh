"""Checks that the demo story still shows off every decision type.

If you change the rules and this test fails, the demo in the app would
no longer demonstrate what its comments promise.
"""

from memorymesh import db
from memorymesh.demo import DEMO_FACTS
from memorymesh.engine import add_fact
from memorymesh.models import ADD, COEXIST, MODIFY, REJECT, REPLACE

EXPECTED = [
    ADD, REPLACE, REJECT,     # lives_in: Delhi, Pune, Mumbai (outdated)
    ADD, MODIFY,              # works_at
    ADD, COEXIST,             # drinks: home vs work
    ADD, REJECT,              # diet: weak guess
    ADD, COEXIST, REJECT,     # likes: cricket, chess, duplicate
    ADD, ADD, REPLACE,        # runs / requires: server upgrade breaks a dependency
]


def test_demo_produces_expected_decisions():
    conn = db.connect(":memory:")
    actions = [add_fact(conn, fact).decision.action for fact in DEMO_FACTS]
    conn.close()
    assert actions == EXPECTED


def test_demo_ends_with_a_dependency_warning():
    conn = db.connect(":memory:")
    results = [add_fact(conn, fact) for fact in DEMO_FACTS]
    conn.close()
    assert [w.message for w in results[-1].warnings] == [
        "⚠️ Library X may break on Server A after the upgrade to Python 3.12 (it needs Python 3.11)."
    ]


def test_every_demo_fact_has_a_story_caption():
    from memorymesh.demo import DEMO_CAPTIONS

    assert len(DEMO_CAPTIONS) == len(DEMO_FACTS)
    assert all(caption.strip() for caption in DEMO_CAPTIONS)
