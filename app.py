"""MemoryMesh web app, designed to be understood in 10 seconds.

Run it with:   streamlit run app.py

The page is one column, read top to bottom:
    numbers  ->  ▶ demo  ->  1. Tell me something  ->  result card
    ->  2. Your memories  ->  3. Ask your memory  ->  (graph, log, settings)

How Streamlit works: every click re-runs this whole file from top to bottom.
Button actions are "callbacks" (on_click=...), which run BEFORE the page is
redrawn, so everything below always shows the latest data. Anything that must
survive a rerun lives in st.session_state (a dict Streamlit keeps for us).
"""

import html
from pathlib import Path

import streamlit as st

from memorymesh import ask, config, db, llm, phrasing
from memorymesh.demo import DEMO_FACTS
from memorymesh.engine import add_fact
from memorymesh.models import ACTIVE, REJECTED, SUPERSEDED, Fact
from memorymesh.parser import Parsed, ParseError, parse_sentence, parse_with_llm

st.set_page_config(page_title="MemoryMesh", page_icon="🧠", layout="centered")

DEFAULT_NAME = "Richal"  # who "I" means; changeable in Settings

# "Who said this?" -> (source stored in memory, how sure we are by default)
WHO_SAID = {
    "Me": ("user", 0.9),
    "A colleague": ("colleague", 0.8),
    "A website": ("website", 0.7),
    "Unknown": ("unknown", 0.5),
}
# The "How sure?" choice in Advanced. None = use the default for who said it.
HOW_SURE = {"Auto": None, "Not sure": 0.4, "Fairly sure": 0.7, "Certain": 0.95}

# Our 3 colours (plus neutral grey). Semi-transparent backgrounds look right
# in both light and dark mode.
CSS = """
<style>
.mm-card {border-radius: 14px; padding: 18px 22px; margin: 6px 0 10px;
          border-left: 7px solid;}
.mm-card .mm-title {font-size: 1.35rem; font-weight: 700; line-height: 1.35;}
.mm-card .mm-detail {margin-top: 6px; font-size: 1.02rem; opacity: .85;}
.mm-green {background: rgba(22,163,74,.13); border-color: #16a34a;}
.mm-blue  {background: rgba(37,99,235,.13); border-color: #2563eb;}
.mm-red   {background: rgba(220,38,38,.13); border-color: #dc2626;}
.mm-grey  {background: rgba(107,114,128,.15); border-color: #6b7280;}
.mm-topic {border: 1px solid rgba(128,128,128,.35); border-radius: 12px;
           padding: 14px 18px; margin: 0 0 12px;}
.mm-topic-title {font-weight: 700; font-size: 1.08rem; margin-bottom: 6px;}
.mm-line {padding: 2px 0;}
.mm-note {font-size: .86rem; opacity: .75; margin-left: 4px;}
.mm-current {color: #16a34a; font-weight: 700;}
.mm-old {color: #8b9099;}
.mm-rejected {color: #dc2626;}
</style>
"""


# ---------------------------------------------------------------------------
# Database: your memories, or a separate demo database while the demo plays
# ---------------------------------------------------------------------------
@st.cache_resource
def get_connection(path: str):
    """Open each database file once and reuse it on every rerun."""
    return db.connect(path)


def current_db_path() -> str:
    """The demo uses its own file, so it can never touch your real memories."""
    if st.session_state.get("demo_active"):
        return str(Path(config.db_path()).parent / "demo.db")
    return config.db_path()


def current_conn():
    """The connection for whichever database is in use right now."""
    return get_connection(current_db_path())


def my_name() -> str:
    """The name that "I" and "me" stand for."""
    return (st.session_state.get("my_name") or DEFAULT_NAME).strip() or DEFAULT_NAME


def use_llm() -> bool:
    """True when an AI key is set AND the switch in Settings is on (default on)."""
    return config.llm_configured() and st.session_state.get("use_llm", True)


# ---------------------------------------------------------------------------
# Callbacks (run when a button is pressed, before the page redraws)
# ---------------------------------------------------------------------------
def remember(fact: Fact) -> None:
    """Send a fact through the engine and keep what's needed for the result card."""
    conn = current_conn()
    result = add_fact(conn, fact, use_llm=use_llm())
    related_id = result.decision.related_memory_id
    st.session_state["last_result"] = {
        "decision": result.decision,
        "memory": db.get_memory(conn, result.memory_id),
        "related": db.get_memory(conn, related_id) if related_id else None,
    }


def on_remember() -> None:
    """Read the sentence (and any Advanced overrides), understand it, remember it."""
    state = st.session_state
    state.pop("add_error", None)
    sentence_text = state["sentence"].strip()
    source, confidence = WHO_SAID[state["who"]]
    if HOW_SURE[state["how_sure"]] is not None:
        confidence = HOW_SURE[state["how_sure"]]

    subject = state["adv_subject"].strip()
    attribute = state["adv_attribute"].strip()
    value = state["adv_value"].strip()

    if subject and attribute and value:
        parsed = Parsed(subject, attribute, value)        # Advanced fields win
    elif not sentence_text:
        state["add_error"] = "Please type something first, e.g. “I live in Pune”."
        return
    else:
        try:
            parsed = parse_sentence(sentence_text, my_name())
        except ParseError:
            parsed = None
            if use_llm():
                try:
                    parsed = parse_with_llm(sentence_text, my_name())
                except Exception:
                    parsed = None  # AI couldn't help either
        if parsed is None:
            state["add_error"] = (
                "Sorry, I didn't understand that. Try a simple sentence like "
                "“I live in Pune” or “Server A's Python version is 3.12”, "
                "or fill in the Advanced section."
            )
            return
        # Any Advanced field that IS filled in overrides what was understood.
        parsed.subject = subject or parsed.subject
        parsed.attribute = attribute or parsed.attribute
        parsed.value = value or parsed.value

    true_since = state["adv_date"]
    try:
        fact = Fact(
            subject=parsed.subject,
            attribute=parsed.attribute,
            value=parsed.value,
            text=sentence_text,
            context=state["adv_context"].strip() or parsed.context,
            source=source,
            confidence=confidence,
            valid_from=true_since.isoformat() if true_since else parsed.valid_from,
        )
    except ValueError as error:
        state["add_error"] = f"Something is missing: {error}."
        return

    remember(fact)
    state["sentence"] = ""  # empty the box, ready for the next fact


def start_demo() -> None:
    """Switch to a fresh demo database and start at the first fact."""
    st.session_state["demo_active"] = True
    st.session_state["demo_step"] = 0
    for key in ("last_result", "chat", "add_error"):
        st.session_state.pop(key, None)
    db.clear_all(current_conn())


def next_demo_fact() -> None:
    """Add the next demo fact (one at a time, so people can follow along)."""
    step = st.session_state["demo_step"]
    remember(DEMO_FACTS[step])
    st.session_state["demo_step"] = step + 1


def exit_demo() -> None:
    """Leave the demo and go back to your own memories."""
    st.session_state["demo_active"] = False
    for key in ("last_result", "chat", "add_error"):
        st.session_state.pop(key, None)


def on_ask() -> None:
    """Answer the question typed in the chat box and keep the conversation."""
    question = (st.session_state.get("question") or "").strip()
    if not question:
        return
    reply = ask.answer(current_conn(), question, my_name(), use_llm=use_llm())
    st.session_state.setdefault("chat", []).append((question, reply))


def check_llm() -> None:
    """Send a tiny request to the AI and remember whether it worked."""
    try:
        reply = llm.check_connection()
        st.session_state["llm_check"] = ("ok", f"Connected. The AI replied: {reply[:50]}")
    except Exception as error:  # show the problem instead of crashing
        st.session_state["llm_check"] = ("error", f"AI test failed: {str(error)[:200]}")


def reset_memories() -> None:
    """Erase every memory in the database currently in use."""
    db.clear_all(current_conn())
    for key in ("last_result", "chat", "add_error"):
        st.session_state.pop(key, None)
    st.session_state["confirm_reset"] = False


# ---------------------------------------------------------------------------
# Drawing helpers. Everything the user typed goes through html.escape(), so
# text like "<b>" is shown as text instead of breaking the page.
# ---------------------------------------------------------------------------
def e(text) -> str:
    """Make user text safe inside HTML: escapes <, > and &.

    Quotes are left alone because user text never goes inside an HTML
    attribute, so "Server A's" stays readable.
    """
    return html.escape(str(text), quote=False)


def draw_card(card: phrasing.Card) -> None:
    """The big coloured result card."""
    st.markdown(
        f'<div class="mm-card mm-{card.colour}">'
        f'<div class="mm-title">{card.icon} {e(card.title)}</div>'
        f'<div class="mm-detail">{e(card.detail)}</div></div>',
        unsafe_allow_html=True,
    )


def draw_topic(conn, subject: str, attribute: str, all_memories, conflicts) -> None:
    """One topic card: a friendly title and a short timeline, oldest first."""
    history = db.history(conn, subject, attribute)
    lines = phrasing.timeline(
        history,
        {c.new_memory_id: c for c in conflicts},
        {m.id: m for m in all_memories},
    )
    rows = []
    for line in lines:
        if line.state == "current":
            text = f'<span class="mm-current">✅ {e(line.value)}</span>'
        elif line.state == "old":
            text = f'<span class="mm-old"><s>{e(line.value)}</s></span>'
        else:
            text = f'<span class="mm-rejected">✗ {e(line.value)}</span>'
        rows.append(f'<div class="mm-line">{text}<span class="mm-note"> — {e(line.note)}</span></div>')
    st.markdown(
        f'<div class="mm-topic"><div class="mm-topic-title">'
        f'{e(phrasing.topic_title(subject, attribute))}</div>{"".join(rows)}</div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------------
st.markdown(CSS, unsafe_allow_html=True)
conn = current_conn()
all_memories = db.list_memories(conn)          # newest first
conflicts = db.list_conflicts(conn)            # newest first
demo_active = st.session_state.get("demo_active", False)

st.title("🧠 MemoryMesh")
st.markdown("Tell it facts. It keeps them **up to date**, spots **contradictions**, "
            "and never forgets the **history**.")

counts = {status: 0 for status in (ACTIVE, SUPERSEDED, REJECTED)}
for memory in all_memories:
    counts[memory.status] += 1
c1, c2, c3, c4 = st.columns(4)
c1.metric("Remembered", counts[ACTIVE], help="Facts it currently believes")
c2.metric("Updated", counts[SUPERSEDED], help="Older facts moved to history")
c3.metric("Ignored", counts[REJECTED], help="Facts it chose not to believe")
c4.metric("Decisions", len(conflicts), help="Times a new fact met an old one")

# --- Demo ----------------------------------------------------------------------
if not demo_active:
    st.button("▶ Play demo", on_click=start_demo, type="secondary",
              help=f"Walk through {len(DEMO_FACTS)} example facts, one at a time. "
                   "Your own memories are kept safe.")
else:
    step = st.session_state.get("demo_step", 0)
    with st.container(border=True):
        if step < len(DEMO_FACTS):
            upcoming = DEMO_FACTS[step]
            st.markdown(f"**▶ Demo · fact {step + 1} of {len(DEMO_FACTS)}**")
            st.markdown(f"“{e(upcoming.text)}” — said by {phrasing.who(upcoming.source)}")
        else:
            st.markdown("**🎉 Demo complete.** Scroll down to see every topic, "
                        "or ask a question like “Where does Richal live?”")
        b1, b2 = st.columns([1, 1])
        b1.button("Next fact ▶", on_click=next_demo_fact, type="primary",
                  disabled=step >= len(DEMO_FACTS), width="stretch")
        b2.button("Exit demo", on_click=exit_demo, width="stretch")
        st.caption("This is a separate demo memory. Your own memories are untouched.")

# --- 1. Tell me something -------------------------------------------------------
st.subheader("1. Tell me something")
with st.form("add_form", border=False):
    st.text_area(
        "Your sentence", key="sentence", label_visibility="collapsed", height=90,
        placeholder="Tell me something… e.g. I moved to Pune in March 2026",
    )
    left, right = st.columns([2, 1], vertical_alignment="bottom")
    left.selectbox("Who said this?", list(WHO_SAID), key="who")
    right.form_submit_button("Remember", type="primary", on_click=on_remember,
                             width="stretch")
    with st.expander("Advanced (optional)"):
        st.caption("Leave these empty and MemoryMesh works them out from your sentence.")
        a1, a2, a3 = st.columns(3)
        a1.text_input("About", key="adv_subject", placeholder="Richal")
        a2.text_input("Topic", key="adv_attribute", placeholder="lives_in")
        a3.text_input("Value", key="adv_value", placeholder="Pune")
        a4, a5, a6 = st.columns(3)
        a4.text_input("Where it applies", key="adv_context", placeholder="work, home…")
        a5.selectbox("How sure?", list(HOW_SURE), key="how_sure")
        a6.date_input("True since", value=None, key="adv_date", format="YYYY-MM-DD")

if "add_error" in st.session_state:
    st.error(st.session_state["add_error"])

# --- Result ---------------------------------------------------------------------
last = st.session_state.get("last_result")
if last and last["memory"]:
    decision, memory = last["decision"], last["memory"]
    draw_card(phrasing.result_card(decision.action, memory, last["related"],
                                   decision.reason, decision.engine))
    decided_by = "AI" if decision.engine == "llm" else "built-in rules"
    if "LLM unavailable" in decision.reason:
        decided_by += " (AI was unavailable)"
    st.caption(f"Said by {phrasing.who(memory.source)} · true since "
               f"{phrasing.friendly_date(memory.valid_from)} · decided by {decided_by}")
    st.markdown("**This topic now:**")
    draw_topic(conn, memory.subject, memory.attribute, all_memories, conflicts)

# --- 2. Your memories -------------------------------------------------------------
st.subheader("2. Your memories")
topics = phrasing.topics_newest_first(all_memories)
if not topics:
    st.info("Nothing remembered yet. Tell me something above, or press ▶ Play demo.")
for subject, attribute in topics:
    draw_topic(conn, subject, attribute, all_memories, conflicts)

# --- 3. Ask your memory ------------------------------------------------------------
st.subheader("3. Ask your memory")
with st.container():
    for question, reply in st.session_state.get("chat", [])[-6:]:
        with st.chat_message("user"):
            st.markdown(e(question))
        with st.chat_message("assistant", avatar="🧠"):
            st.markdown(e(reply.text))
            if reply.based_on:
                st.caption(ask.based_on_line(reply))
    st.chat_input("Ask your memory… e.g. Where does Richal live?",
                  key="question", on_submit=on_ask)

# --- Details, tucked away -----------------------------------------------------------
st.divider()
with st.expander("🕸️ Memory graph"):
    if all_memories:
        st.caption("Green = believed now · grey = history · red = ignored. "
                   "Arrows point from a new fact to the one it was compared with.")
        st.graphviz_chart(phrasing.graph_dot(all_memories, conflicts))
    else:
        st.caption("The graph appears once you add some facts.")

with st.expander("📜 Decision log"):
    if not conflicts:
        st.caption("No decisions yet. One is made whenever a new fact meets an old one.")
    by_id = {m.id: m for m in all_memories}
    for c in conflicts:
        card = phrasing.result_card(c.decision, by_id[c.new_memory_id],
                                    by_id[c.existing_memory_id], c.reason, c.engine)
        st.markdown(f"{card.icon} {e(card.title)}  \n"
                    f"<span class='mm-note'>{e(phrasing.friendly_date(c.created_at))} · "
                    f"{e(card.detail)}</span>", unsafe_allow_html=True)

with st.expander("⚙️ Settings"):
    st.text_input("Your name (what “I” means)", value=DEFAULT_NAME, key="my_name")
    if config.llm_configured():
        st.toggle("Let AI help", value=True, key="use_llm",
                  help="AI understands unusual sentences and makes decisions. "
                       "If it fails, the built-in rules take over.")
        st.button("Test AI connection", on_click=check_llm)
        if "llm_check" in st.session_state:
            kind, message = st.session_state["llm_check"]
            (st.success if kind == "ok" else st.error)(message)
    else:
        st.caption("Works fully offline. Optional: add a free Groq or Gemini key "
                   "to `.env` to let AI help (see `.env.example`).")
    st.checkbox("I understand this erases all memories shown above", key="confirm_reset")
    st.button("Erase all memories", on_click=reset_memories,
              disabled=not st.session_state.get("confirm_reset"))
    st.caption(f"Saved in `{current_db_path()}`")
