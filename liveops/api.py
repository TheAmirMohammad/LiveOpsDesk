"""FastAPI service: /support/ask, /support/feedback, /patchnotes/draft, /patchnotes/check, /kb/validity."""

import time
from datetime import UTC, date, datetime
from typing import Annotated, Literal

import structlog
from fastapi import FastAPI, HTTPException, Query, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field
from sqlalchemy import insert, select

from liveops import __version__, kb, patchnotes, players, rules, support
from liveops.config import Settings
from liveops.db import answers, feedback, init_db, make_engine
from liveops.llm import LLM, StubLLM, Ticket
from liveops.pii import redact

log = structlog.get_logger()

REQUESTS = Counter("liveops_http_requests_total", "HTTP requests", ["path", "code"])
LATENCY = Histogram(
    "liveops_http_request_seconds",
    "Request latency",
    ["path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5),
)
ANSWERS = Counter("liveops_answers_total", "Support answers", ["lang", "status"])
ESCALATIONS = Counter("liveops_escalations_total", "Escalations to a human", ["reason"])
FEEDBACK = Counter("liveops_feedback_total", "Agent feedback on answers", ["verdict"])
PATCH_FLAGS = Counter("liveops_patchnote_flags_total", "Patch-note flags", ["kind"])

Lang = Literal["en", "de", "fr", "nl"]


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    lang: Lang | None = Field(None, description="Omit to auto-detect")
    player_id: str | None = Field(
        None, pattern=r"^P-\d{3,10}$", description="Enables the read-only account lookup"
    )
    as_of: date | None = Field(None, description="Answer as of this date (default: today)")


class SourceOut(BaseModel):
    doc_id: str
    title: str
    valid_from: date
    valid_to: date | None
    status: str


class AskOut(BaseModel):
    answer_id: str
    answer: str
    lang: str
    status: Literal["answered", "expired", "upcoming", "escalated"]
    escalate: bool
    reason: str | None
    as_of: date
    sources: list[SourceOut]
    used_account: bool


class FeedbackIn(BaseModel):
    answer_id: str = Field(min_length=32, max_length=32)
    verdict: Literal["helpful", "wrong"]
    note: str | None = Field(None, max_length=1000)


class FeedbackOut(BaseModel):
    answer_id: str
    verdict: str
    recorded: bool


class TicketIn(BaseModel):
    id: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=1, max_length=200)
    description: str = Field("", max_length=4000)
    systems: list[str] = Field(default_factory=list, max_length=10)
    player_impact: str = Field("", max_length=1000)


class DraftIn(BaseModel):
    tickets: list[TicketIn] = Field(min_length=1, max_length=500)


class NoteOut(BaseModel):
    text: str
    ticket_ids: list[str]


class SectionOut(BaseModel):
    system: str
    notes: list[NoteOut]


class FlagOut(BaseModel):
    ticket_id: str | None
    text: str
    reason: str


class DraftOut(BaseModel):
    sections: list[SectionOut]
    needs_decision: list[FlagOut]
    unmapped: list[FlagOut]
    markdown: str


class CheckIn(BaseModel):
    notes: str = Field(min_length=1, max_length=20000)
    tickets: list[TicketIn] = Field(min_length=1, max_length=500)


class CheckOut(BaseModel):
    sentences: list[NoteOut]
    unmapped: list[str]


class DocOut(BaseModel):
    doc_id: str
    topic: str
    kind: str
    valid_from: date
    valid_to: date | None


class ValidityOut(BaseModel):
    date: date
    active: list[DocOut]


def _tickets(items: list[TicketIn]) -> list[Ticket]:
    return [Ticket(t.id, t.title, t.description, t.systems, t.player_impact) for t in items]


def create_app(settings: Settings | None = None, llm: LLM | None = None) -> FastAPI:
    s = settings or Settings()
    engine = make_engine(s.database_url)
    init_db(engine)
    kb.ingest(engine, s.kb_dir)
    players.seed_synthetic(engine)
    model: LLM = llm or StubLLM()

    app = FastAPI(
        title="LiveOps Desk",
        version=__version__,
        description="Support and patch-notes assistant for a live game (synthetic data).",
    )
    app.state.engine = engine

    @app.middleware("http")
    async def observe(request: Request, call_next):  # type: ignore[no-untyped-def]
        start = time.perf_counter()
        response = await call_next(request)
        route = request.scope.get("route")
        path = getattr(route, "path", "unmatched")
        LATENCY.labels(path).observe(time.perf_counter() - start)
        REQUESTS.labels(path, str(response.status_code)).inc()
        return response

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        with engine.connect() as c:
            c.execute(select(1))
        return {"status": "ok", "version": __version__}

    @app.get("/metrics", include_in_schema=False)
    def metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.post("/support/ask", response_model=AskOut)
    def ask(body: AskIn) -> AskOut:
        cfg = rules.load_rules(s.escalation_config)
        a = support.ask(
            engine,
            model,
            cfg,
            body.question,
            as_of=body.as_of or s.current_date(),
            lang=body.lang,
            player_id=body.player_id,
        )
        ANSWERS.labels(a.lang, a.status).inc()
        if a.escalate:
            ESCALATIONS.labels(a.reason or "unknown").inc()
        log.info(
            "support.ask",
            answer_id=a.answer_id,
            lang=a.lang,
            status=a.status,
            escalate=a.escalate,
            reason=a.reason,
            used_account=a.used_account,
        )
        return AskOut(
            answer_id=a.answer_id,
            answer=a.answer,
            lang=a.lang,
            status=a.status,  # type: ignore[arg-type]
            escalate=a.escalate,
            reason=a.reason,
            as_of=a.as_of,
            used_account=a.used_account,
            sources=[SourceOut(**vars(x)) for x in a.sources],
        )

    @app.post("/support/feedback", response_model=FeedbackOut)
    def give_feedback(body: FeedbackIn) -> FeedbackOut:
        with engine.begin() as c:
            if (
                c.execute(
                    select(answers.c.answer_id).where(answers.c.answer_id == body.answer_id)
                ).first()
                is None
            ):
                raise HTTPException(404, "unknown answer_id")
            c.execute(
                insert(feedback).values(
                    answer_id=body.answer_id,
                    verdict=body.verdict,
                    note=redact(body.note) if body.note else None,
                    ts=datetime.now(UTC).replace(tzinfo=None),
                )
            )
        FEEDBACK.labels(body.verdict).inc()
        return FeedbackOut(answer_id=body.answer_id, verdict=body.verdict, recorded=True)

    @app.post("/patchnotes/draft", response_model=DraftOut)
    def draft(body: DraftIn) -> DraftOut:
        d = patchnotes.draft(model, _tickets(body.tickets))
        PATCH_FLAGS.labels("needs_decision").inc(len(d.needs_decision))
        PATCH_FLAGS.labels("unmapped").inc(len(d.unmapped))
        return DraftOut(
            sections=[
                SectionOut(
                    system=k, notes=[NoteOut(text=n.text, ticket_ids=n.ticket_ids) for n in v]
                )
                for k, v in d.sections.items()
            ],
            needs_decision=[FlagOut(**vars(f)) for f in d.needs_decision],
            unmapped=[FlagOut(**vars(f)) for f in d.unmapped],
            markdown=patchnotes.to_markdown(d),
        )

    @app.post("/patchnotes/check", response_model=CheckOut)
    def check(body: CheckIn) -> CheckOut:
        mapped = patchnotes.check_claims(
            patchnotes.split_sentences(body.notes), _tickets(body.tickets)
        )
        unmapped = [t for t, ids in mapped if not ids]
        PATCH_FLAGS.labels("unmapped").inc(len(unmapped))
        return CheckOut(
            sentences=[NoteOut(text=t, ticket_ids=ids) for t, ids in mapped], unmapped=unmapped
        )

    @app.get("/kb/validity", response_model=ValidityOut)
    def validity(on: Annotated[date, Query(alias="date")]) -> ValidityOut:
        return ValidityOut(
            date=on,
            active=[
                DocOut(**{k: r[k] for k in DocOut.model_fields}) for r in kb.active_on(engine, on)
            ],
        )

    return app
