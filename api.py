"""MemoryMesh web API (FastAPI).

Run it with:
    uvicorn api:app --reload
Then open http://127.0.0.1:8000/docs to try every endpoint in your browser.

Endpoints
    POST /chat        a chat message -> every fact remembered + any question answered
    POST /facts       sentence + who said it  -> decision, result card, updated topic
    GET  /topics      every topic as a friendly story (?as_of=DATE: time travel)
    GET  /timeline    date range for the time-travel slider
    POST /ask         question -> answer + what it was based on
    GET  /stats       Remembered / Updated / Ignored / Decisions counts
    GET  /graph       nodes (memories) + links (decisions) for a chart
    GET  /demo        where the demo is + the next fact's story caption
    POST /demo/next   add the next demo fact (one at a time)
    POST /demo/load   "Reset to demo": your memory becomes the whole demo story
    POST /compare     the same question to MemoryMesh and to a naive memory
    GET  /benchmark   72 conflict stories: MemoryMesh vs a naive memory (real run)
    GET  /reviews     facts that need a review (a dependency changed)
    POST /reviews/{id}/resolve   mark one as checked
    GET  /export      download everything in your memory as JSON
    POST /reset       erase YOUR memories in one space
    GET  /health      is the server (and its database) up? Used by the host
    GET  /transcribe  can this server turn recorded voice into text?
    POST /transcribe  a short voice recording (raw audio body) -> text (never stored)

Online safety: every visitor (internet address) may send at most
MEMORYMESH_WRITES_PER_MINUTE changes and MEMORYMESH_READS_PER_MINUTE requests
per minute (see memorymesh/ratelimit.py); more get "429 Too Many Requests".

"Spaces": every endpoint works on the "main" memory by default. Add
?space=demo to look at the demo memory instead. /demo/next always writes to
the demo space, so playing the demo never touches your real memories.

The Streamlit app (app.py) still works on its own; this is a second way in.
"""

import os
import re
import threading
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from memorymesh import benchmark, config, db, phrasing, service, voice
from memorymesh.demo import DEMO_CAPTIONS, DEMO_FACTS
from memorymesh.engine import now_iso as engine_now
from memorymesh.parser import ParseError
from memorymesh.ratelimit import RateLimiter, client_address

Space = Literal["main", "demo"]
Who = Literal["me", "colleague", "website", "unknown"]

# A "space" query parameter shared by most endpoints.
SPACE_QUERY = Query("main", description="Which memory to use: your own ('main') or the demo's.")

# Private memories: the browser makes up a random ID once and sends it with
# every request. No sign-up, no names, no emails. Letters, digits and "-" only.
VISITOR_ID = re.compile(r"[A-Za-z0-9-]{8,64}")


def visitor_id(x_visitor_id: str | None = Header(
        None, description="Your anonymous browser ID (8-64 letters, digits or '-'). "
                          "Leave it out to use the shared local memory.")) -> str:
    """Whose private memory this request uses."""
    if x_visitor_id is None:
        return db.LOCAL_OWNER
    if not VISITOR_ID.fullmatch(x_visitor_id):
        raise HTTPException(status_code=400, detail="That visitor ID doesn't look right.")
    return x_visitor_id


VISITOR = Depends(visitor_id)


# ---------------------------------------------------------------------------
# Request and response shapes. Pydantic checks incoming JSON for us (wrong
# types get a 422 error automatically) and /docs shows these as examples.
# ---------------------------------------------------------------------------
class FactIn(BaseModel):
    """A new fact: usually just a sentence and who said it."""

    sentence: str = Field("", max_length=500, examples=["I moved to Pune in March 2026"])
    source: Who = Field("me", description="Who said this: me, colleague, website or unknown.")
    name: str | None = Field(None, description="Who 'I' means. Default: MEMORYMESH_USER_NAME or Richal.")
    # Optional "Advanced" overrides, same as the app's Advanced section.
    subject: str | None = None
    attribute: str | None = None
    value: str | None = None
    context: str | None = None
    confidence: float | None = Field(None, ge=0.0, le=1.0)
    valid_from: date | None = None
    use_llm: bool | None = Field(None, description="Let AI help. Default: on if a key is set.")


class DecisionOut(BaseModel):
    action: str
    related_memory_id: int | None = Field(None, description="The existing memory it was compared with.")
    engine: str
    reason: str
    llm_fallback: bool


class CardOut(BaseModel):
    colour: str
    icon: str
    title: str
    detail: str


class MemoryOut(BaseModel):
    id: int
    subject: str
    attribute: str
    value: str
    text: str
    context: str
    source: str
    who: str
    confidence: float
    valid_from: str
    valid_to: str | None
    created_at: str
    status: str


class LineOut(BaseModel):
    state: str = Field(description="current, old or rejected")
    value: str
    note: str
    id: int = Field(description="Memory id, so a front end can animate the same fact as it moves.")
    confidence: float
    who: str
    related_id: int | None = Field(None, description="The memory this one was compared with.")
    duplicate: bool = Field(False, description="Rejected only because it was already known.")
    confirmations: int = Field(0, description="How many duplicates confirmed this memory.")
    depends_on: str | None = Field(None, description="What this fact relies on, e.g. 'what Server A runs'.")
    needs_review: bool = Field(False, description="Something it relies on changed.")
    review: str | None = Field(None, description="The plain-English warning, when it needs review.")


class TopicOut(BaseModel):
    subject: str
    attribute: str
    title: str
    story: str
    current: list[str]
    lines: list[LineOut]


class WarningOut(BaseModel):
    memory_id: int = Field(description="The fact that may now be wrong.")
    message: str = Field(examples=["⚠️ Library X may break on Server A after the upgrade to Python 3.12 (it needs Python 3.11)."])


class FactResult(BaseModel):
    decision: DecisionOut
    card: CardOut
    memory: MemoryOut
    topic: TopicOut
    warnings: list[WarningOut] = Field(default_factory=list,
                                       description="Dependency warnings raised by this fact.")
    understood_by: str | None = Field(None, description="Chat only: ai, rules or note.")
    read_by: str | None = Field(None, description="Chat only: how it was understood, in words.")


class ReviewOut(BaseModel):
    id: int
    memory_id: int
    fact: str = Field(description="The fact that needs a review, as a sentence.")
    reason: str
    created_at: str


class AskIn(BaseModel):
    question: str = Field(..., max_length=500, examples=["Where does Richal live?"])
    name: str | None = None
    use_llm: bool | None = None


class BasedOnOut(BaseModel):
    memory_id: int
    value: str
    who: str
    since: str


class AskOut(BaseModel):
    answer: str
    engine: str
    based_on_text: str
    based_on: list[BasedOnOut]


class ChatIn(BaseModel):
    """One chat message: facts and/or a question, in plain English."""

    message: str = Field(..., max_length=2000,
                         examples=["Hey! I moved to Pune last week and I work at TCS now."])
    source: Who = Field("me", description="Who said this: me, colleague, website or unknown.")
    name: str | None = None
    use_llm: bool | None = None


class NotUnderstoodOut(BaseModel):
    text: str
    reason: str


class ChatOut(BaseModel):
    results: list[FactResult] = Field(description="One result per fact found, in order.")
    answer: AskOut | None = Field(None, description="The answer, if the message asked something.")
    not_understood: list[NotUnderstoodOut] = Field(
        description="Parts that were NOT stored (greetings, filler), with why.")
    question: str | None = Field(None, description="The question that was answered, if any.")


class CompareIn(BaseModel):
    question: str = Field(..., max_length=500, examples=["Where do I live?"])
    name: str | None = None
    use_llm: bool | None = None


class NaiveAnswerOut(BaseModel):
    answer: str
    based_on_text: str


class CompareOut(BaseModel):
    question: str
    memorymesh: AskOut = Field(description="MemoryMesh's answer.")
    naive: NaiveAnswerOut = Field(description="What a naive 'newest message wins' memory would say.")
    same: bool = Field(description="Did both give the same answer?")


class TimelineOut(BaseModel):
    start: str = Field(description="First day anything was true (for the time-travel slider).")
    end: str = Field(description="Today, or the last known day if later.")
    dates: list[str] = Field(description="Days when something started or stopped being true.")


class StatsOut(BaseModel):
    remembered: int
    updated: int
    ignored: int
    decisions: int
    topics: int


class NodeOut(BaseModel):
    id: int
    label: str
    topic: str
    status: str
    colour: str


class LinkOut(BaseModel):
    source: int
    target: int
    action: str
    label: str
    kind: str = Field("decision", description="'decision' (solid) or 'dependency' (dashed).")
    broken: bool = Field(False, description="Dependency only: the fact relying on it needs review.")


class GraphOut(BaseModel):
    nodes: list[NodeOut]
    links: list[LinkOut]


class DemoOut(BaseModel):
    step: int = Field(description="How many demo facts have been added so far.")
    total: int
    done: bool
    fact_text: str | None = Field(None, description="The sentence that was just added.")
    caption: str | None = Field(None, description="Story caption of the fact just added.")
    said_by: str | None = None
    result: FactResult | None = None
    next_fact: str | None = Field(None, description="Preview of the fact the next call will add.")
    next_caption: str | None = Field(None, description="Story caption to show before the next fact.")


class ResetOut(BaseModel):
    space: Space
    erased: int


# ---------------------------------------------------------------------------
# The app
# ---------------------------------------------------------------------------
def key_type(key: str) -> str:
    """Which service an API key belongs to, from its well-known prefix. Reveals nothing else."""
    if not key:
        return "none"
    if config.llm_service() == "cloudflare":
        return "cloudflare"
    for prefix, name in (("sk-or-", "openrouter"), ("gsk_", "groq"), ("AIza", "gemini"), ("sk-", "openai")):
        if key.startswith(prefix):
            return name
    return "unknown (check for quotes, spaces or a name in front)"


def create_app(db_path: str | None = None, writes_per_minute: int | None = None,
               reads_per_minute: int | None = None) -> FastAPI:
    """Build the API. Tests pass their own db_path so they never touch real data.

    The rate limits default to the settings in config.py; tests pass small ones.
    """
    main_path = db_path or config.db_path()
    online = db.is_postgres(main_path)
    # SQLite: the demo gets its own file next to the main one.
    # PostgreSQL: the same database, and db.connect() picks a schema per space.
    paths = {"main": main_path,
             "demo": main_path if online else str(Path(main_path).parent / "demo.db")}
    connections = {}

    # FastAPI may handle requests on several threads at once. One SQLite
    # connection must not be used by two threads at the same time, so every
    # request takes this lock while it reads or writes.
    lock = threading.Lock()

    storage_errors = {}  # space -> the last error opening it (shown by /health)

    def conn(space: str):
        """Open each space's database the first time it is needed, then reuse it."""
        if space not in connections:
            try:
                connections[space] = db.connect(paths[space], space=space)
            except Exception as error:
                # Database errors never contain the password; the address is cut off.
                storage_errors[space] = f"{type(error).__name__}: {str(error)[:300]}"
                raise
            storage_errors.pop(space, None)
        return connections[space]

    @contextmanager
    def memory(space: str, visitor: str):
        """Use ONE visitor's private memory in one space, safely.

        Takes the lock (one request at a time per database) and points the
        shared connection at this visitor's rows; db.py filters every query
        by `conn.owner`, so nobody can see anyone else's memories.
        """
        with lock:
            connection = conn(space)
            connection.owner = visitor
            # Cards say "you", or the visitor's own name once they told it.
            name_token = service.use_known_name(connection)
            try:
                yield connection
            finally:
                phrasing.SPEAKER_NAME.reset(name_token)
                connection.owner = db.LOCAL_OWNER

    def llm_allowed(requested: bool | None) -> bool:
        """AI helps only when a key is set and the request didn't switch it off."""
        return config.llm_configured() and requested is not False

    app = FastAPI(
        title="MemoryMesh API",
        description="Conflict-aware long-term memory. Works fully offline; an AI key is optional. "
                    "Send an X-Visitor-Id header to get your own private memory.",
        version="1.0.0",
    )
    # Let a web page running on this computer (any port) call the API.
    # Other websites are NOT allowed, so they can't read or erase your memory.
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Rate limits, per visitor address. Two buckets: changes (POST) are
    # limited more tightly than looking around (everything else).
    writes = RateLimiter(config.writes_per_minute() if writes_per_minute is None else writes_per_minute)
    reads = RateLimiter(config.reads_per_minute() if reads_per_minute is None else reads_per_minute)

    @app.middleware("http")
    async def rate_limit(request: Request, call_next):
        """Refuse a request politely when this visitor sent too many this minute."""
        who = client_address(request.headers, request.client.host if request.client else "unknown")
        bucket = writes if request.method == "POST" else reads
        if request.method != "OPTIONS" and not bucket.allow(who):
            wait = bucket.retry_after(who)
            return JSONResponse(
                status_code=429,
                headers={"Retry-After": str(wait)},
                content={"detail": f"Whoa, that's a lot at once! Please wait {wait} seconds and try again."},
            )
        return await call_next(request)

    @app.get("/health")
    def health():
        """Is the server up? The host calls this every few seconds.

        It deliberately does NOT touch the database: the free online database
        sleeps when unused (saving its free hours), and these checks would
        keep it awake around the clock.
        """
        return {
            "status": "ok",
            "storage": "postgres" if online else "sqlite",
            # Which commit is running (Render sets RENDER_GIT_COMMIT), and any
            # space whose database couldn't be opened.
            "version": os.getenv("RENDER_GIT_COMMIT", "local")[:7],
            "storage_errors": storage_errors or None,
            # Not secret: whether an AI key is set (never the key), which model and
            # service it uses, and the last reason the AI reader was skipped.
            "ai": {
                "configured": config.llm_configured(),
                # The KIND of key only (never any of its characters), to catch a
                # key pasted for the wrong service or with quotes/spaces around it.
                "key_type": key_type(config.llm_api_key()),
                "key_has_spaces_or_quotes": any(c in config.llm_api_key() for c in " \t\n\"'="),
                "model": config.llm_model(),
                "service": config.llm_base_url().split("/")[2] if "//" in config.llm_base_url() else "",
                "last_reader_error": service.LAST_AI_ERROR or None,
            },
            # Voice typing for iPhones/Firefox: which service is set up (never its keys).
            "voice": {"configured": config.voice_configured(), "service": config.voice_service() or None,
                      "last_error": voice.LAST_ERROR or None},
        }

    @app.get("/transcribe")
    def transcribe_available():
        """Can this server turn a voice recording into text? (The mic button asks.)"""
        return {"available": config.voice_configured(), "languages": voice.LANGUAGES}

    @app.post("/transcribe")
    async def transcribe(request: Request,
                         lang: Literal["en", "hi", "kn"] = Query("en", description="Spoken language.")):
        """Turn a short voice recording into text. The audio is never stored.

        The browser sends the recording itself as the request body, with its
        format as the Content-Type (e.g. audio/mp4 from an iPhone). Nothing is
        remembered: the text goes back into the box for the person to check.
        """
        if not config.voice_configured():
            raise HTTPException(status_code=503, detail="Recording voice isn't set up on this server yet. You can still type.")
        if voice.file_name(request.headers.get("content-type")) is None:
            raise HTTPException(status_code=415, detail="This browser recorded in a format I can't read. You can still type.")
        size = request.headers.get("content-length", "")
        if size.isdigit() and int(size) > voice.MAX_AUDIO_BYTES:
            raise HTTPException(status_code=413, detail="That recording is too long. Please keep it under 30 seconds.")
        audio = await request.body()
        try:
            # The Groq call blocks for a second or two: run it off the main loop.
            text = await run_in_threadpool(voice.transcribe, audio, request.headers.get("content-type"), lang)
        except voice.VoiceError as error:
            raise HTTPException(status_code=422, detail=str(error)) from None
        finally:
            del audio  # the recording is gone as soon as we have the text
        return {"text": text}

    @app.post("/facts", response_model=FactResult, status_code=201)
    def add_fact(fact_in: FactIn, space: Space = SPACE_QUERY, visitor: str = VISITOR):
        """Tell MemoryMesh something. Returns the decision and the topic's new story."""
        use_llm = llm_allowed(fact_in.use_llm)
        try:
            fact = service.build_fact(
                fact_in.sentence, fact_in.source, fact_in.name, use_llm,
                fact_in.subject, fact_in.attribute, fact_in.value, fact_in.context,
                fact_in.confidence,
                fact_in.valid_from.isoformat() if fact_in.valid_from else None,
            )
        except ValueError as error:  # ParseError is a kind of ValueError
            raise HTTPException(status_code=422, detail=str(error)) from error
        with memory(space, visitor) as c:
            return service.remember(c, fact, use_llm)

    @app.get("/topics", response_model=list[TopicOut])
    def topics(space: Space = SPACE_QUERY, visitor: str = VISITOR,
               as_of: date | None = Query(None, description="Time travel: what was true on this day.")):
        """Every topic as a short story, most recently changed first.

        With ?as_of=2025-06-01 you get the memory as it was on that day.
        """
        with memory(space, visitor) as c:
            if as_of:
                return service.topics_as_of(c, as_of.isoformat())
            return service.all_topics(c)

    @app.get("/timeline", response_model=TimelineOut)
    def timeline(space: Space = SPACE_QUERY, visitor: str = VISITOR):
        """The date range for the time-travel slider."""
        with memory(space, visitor) as c:
            return service.timeline(c)

    @app.post("/chat", response_model=ChatOut)
    def chat(chat_in: ChatIn, space: Space = SPACE_QUERY, visitor: str = VISITOR):
        """Talk naturally: every fact in the message is remembered, questions are answered."""
        try:
            with memory(space, visitor) as c:
                return service.chat(c, chat_in.message, chat_in.source, chat_in.name,
                                    llm_allowed(chat_in.use_llm))
        except ValueError as error:  # e.g. an empty message
            raise HTTPException(status_code=422, detail=str(error)) from error

    @app.post("/ask", response_model=AskOut)
    def ask_memory(ask_in: AskIn, space: Space = SPACE_QUERY, visitor: str = VISITOR):
        """Ask a question in plain English."""
        with memory(space, visitor) as c:
            return service.ask_question(c, ask_in.question, ask_in.name,
                                        llm_allowed(ask_in.use_llm))

    @app.get("/stats", response_model=StatsOut)
    def stats(space: Space = SPACE_QUERY, visitor: str = VISITOR):
        """The headline numbers."""
        with memory(space, visitor) as c:
            return service.stats(c)

    @app.get("/graph", response_model=GraphOut)
    def graph(space: Space = SPACE_QUERY, visitor: str = VISITOR):
        """Memories as nodes and decisions as links (for d3, vis.js, etc.)."""
        with memory(space, visitor) as c:
            return service.graph(c)

    def demo_step(demo_conn) -> int:
        """How many demo facts this visitor has added so far.

        Worked out from how many memories their demo space holds, so it
        survives a server restart and needs no extra state.
        """
        return min(len(db.list_memories(demo_conn)), len(DEMO_FACTS))

    def preview(step: int) -> dict:
        """The upcoming fact and its story caption, or None at the end."""
        if step >= len(DEMO_FACTS):
            return {"next_fact": None, "next_caption": None}
        return {"next_fact": DEMO_FACTS[step].text, "next_caption": DEMO_CAPTIONS[step]}

    @app.get("/demo", response_model=DemoOut)
    def demo_status(visitor: str = VISITOR):
        """Where the demo is, and what comes next. Changes nothing."""
        with memory("demo", visitor) as c:
            step = demo_step(c)
        total = len(DEMO_FACTS)
        return DemoOut(step=step, total=total, done=step >= total, **preview(step))

    @app.post("/demo/next", response_model=DemoOut)
    def demo_next(visitor: str = VISITOR):
        """Add the next demo fact to the demo space. Call /reset?space=demo to start over."""
        total = len(DEMO_FACTS)
        with memory("demo", visitor) as c:
            step = demo_step(c)
            if step >= total:
                return DemoOut(step=total, total=total, done=True)
            fact = DEMO_FACTS[step]
            # The demo always uses the rules, so it plays the same way every time.
            result = service.remember(c, fact, use_llm=False)
        caption = DEMO_CAPTIONS[step]
        step += 1
        return DemoOut(
            step=step,
            total=total,
            done=step >= total,
            fact_text=fact.text,
            caption=caption,
            said_by=phrasing.who(fact.source),
            result=result,
            **preview(step),
        )

    @app.post("/compare", response_model=CompareOut)
    def compare(compare_in: CompareIn, space: Space = SPACE_QUERY, visitor: str = VISITOR):
        """Ask your memory the same question twice: MemoryMesh vs a naive memory."""
        with memory(space, visitor) as c:
            return service.compare(c, compare_in.question, compare_in.name,
                                   llm_allowed(compare_in.use_llm))

    benchmark_cache = {}

    @app.get("/benchmark")
    def benchmark_results():
        """The benchmark: 72 conflict stories, MemoryMesh vs a naive memory.

        Run for real the first time it's asked for (well under a second),
        then kept, so every number on the Results page comes from code that ran.
        """
        with lock:
            if "results" not in benchmark_cache:
                benchmark_cache["results"] = benchmark.run_benchmark()
            return benchmark_cache["results"]

    @app.get("/reviews", response_model=list[ReviewOut])
    def reviews(space: Space = SPACE_QUERY, visitor: str = VISITOR):
        """Facts that need a review because something they rely on changed."""
        with memory(space, visitor) as c:
            return service.open_reviews(c)

    @app.post("/reviews/{review_id}/resolve")
    def resolve_review(review_id: int, space: Space = SPACE_QUERY, visitor: str = VISITOR):
        """Mark a review as done ("I checked it, it's fine"). Kept in history, not deleted."""
        with memory(space, visitor) as c:
            with c:
                done = db.resolve_review(c, review_id, engine_now(), "checked by the user")
        if not done:
            raise HTTPException(status_code=404, detail="That review doesn't exist or is already done.")
        return {"resolved": True}

    @app.get("/export")
    def export(space: Space = SPACE_QUERY, visitor: str = VISITOR):
        """Everything in your memory, as one JSON file ("Download my memory")."""
        with memory(space, visitor) as c:
            return service.export(c)

    @app.post("/demo/load", response_model=StatsOut)
    def demo_load(space: Space = SPACE_QUERY, visitor: str = VISITOR):
        """"Reset to demo": replace YOUR memory in this space with the whole demo story.

        Instant and always identical (rules only). Other visitors are not touched.
        """
        with memory(space, visitor) as c:
            return service.load_demo(c)

    @app.post("/reset", response_model=ResetOut)
    def reset(space: Space = SPACE_QUERY, visitor: str = VISITOR):
        """Erase YOUR memories in one space (main by default). Cannot be undone.

        Other visitors' memories are not touched.
        """
        with memory(space, visitor) as c:
            erased = len(db.list_memories(c))
            db.clear_all(c)
        return ResetOut(space=space, erased=erased)

    return app


# The app uvicorn runs: `uvicorn api:app`.
app = create_app()
