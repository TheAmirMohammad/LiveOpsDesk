"""Support pipeline: rules first, then the account tool, then time-aware retrieval, then the model.

Order matters: escalation rules run before retrieval so billing and security questions never get a
knowledge-base answer, and the model only ever sees redacted text plus allowlisted account fields.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from sqlalchemy import insert
from sqlalchemy.engine import Engine

from liveops import players, rules
from liveops.db import answers
from liveops.i18n import DELIVERY, LANGS, detect_lang, fmt_date, msg
from liveops.llm import LLM
from liveops.pii import pseudonym, redact
from liveops.retrieval import passages_for, retrieve

HANDOVER_MSG = {
    "account_security": "handover_security",
    "billing": "handover_billing",
    "upset": "handover_upset",
}


@dataclass
class Source:
    doc_id: str
    title: str
    valid_from: date
    valid_to: date | None
    status: str


@dataclass
class Answer:
    answer_id: str
    answer: str
    lang: str
    status: str  # answered | expired | upcoming | escalated
    escalate: bool
    reason: str | None
    as_of: date
    sources: list[Source] = field(default_factory=list)
    used_account: bool = False


def ask(
    engine: Engine,
    llm: LLM,
    cfg: dict,
    question: str,
    *,
    as_of: date,
    lang: str | None = None,
    player_id: str | None = None,
) -> Answer:
    lang = lang if lang in LANGS else detect_lang(question)
    clean = redact(question)
    match = rules.check(cfg, question, lang)

    if match and match.mode == "handover_only":
        text = msg(HANDOVER_MSG.get(match.rule_id, "handover_low_confidence"), lang)
        return _store(
            engine,
            Answer(_new_id(), text, lang, "escalated", True, match.rule_id, as_of),
            clean,
            player_id,
            topic=None,
        )

    extras: list[str] = []
    used_account = False
    if player_id and rules.intent_item_status(cfg, question, lang):
        account = players.lookup(engine, player_id)
        if account is not None:
            used_account = True
            extras += [
                msg(
                    "item_line",
                    lang,
                    order_ref=p["order_ref"],
                    item=p["item_name"],
                    date=fmt_date(p["purchased_on"], lang),
                    status=DELIVERY[p["delivery_status"]][lang],
                )
                for p in account["purchases"]
            ] or [msg("no_purchases", lang)]

    hits = retrieve(engine, clean, lang, as_of, top_topics=1)
    top = hits[0] if hits else None
    if not used_account and (top is None or top.score < cfg["confidence_threshold"]):
        text = msg("handover_low_confidence", lang)
        return _store(
            engine,
            Answer(_new_id(), text, lang, "escalated", True, "low_confidence", as_of),
            clean,
            player_id,
            topic=None,
        )

    sources: list[Source] = []
    passages: list[str] = []
    status = "answered"
    # The account answer stands on its own; only attach a document if retrieval is confident.
    if top is not None and top.score >= cfg["confidence_threshold"]:
        sources.append(Source(top.doc_id, top.title, top.valid_from, top.valid_to, top.status))
        passages = passages_for(engine, top.doc_id, lang)
        if top.status == "expired" and top.valid_to is not None:
            status = "expired"
            extras.insert(0, msg("expired", lang, date=fmt_date(top.valid_to, lang)))
        elif top.status == "upcoming":
            status = "upcoming"
            extras.insert(0, msg("upcoming", lang, date=fmt_date(top.valid_from, lang)))

    escalate, reason = False, None
    if match and match.mode == "answer_and_escalate":
        escalate, reason = True, match.rule_id
    text = llm.compose_answer(lang=lang, question=clean, passages=passages, extras=extras)
    if escalate:
        text = f"{text} {msg('no_grant', lang)}".strip()
    ans = Answer(_new_id(), text, lang, status, escalate, reason, as_of, sources, used_account)
    return _store(engine, ans, clean, player_id, topic=top.topic if sources and top else None)


def _new_id() -> str:
    return uuid.uuid4().hex


def _store(
    engine: Engine, a: Answer, clean_question: str, player_id: str | None, topic: str | None
) -> Answer:
    # Only the redacted question and a pseudonymous player hash are persisted.
    with engine.begin() as c:
        c.execute(
            insert(answers).values(
                answer_id=a.answer_id,
                ts=datetime.now(UTC).replace(tzinfo=None),
                lang=a.lang,
                topic=topic,
                status=a.status,
                escalate=a.escalate,
                reason=a.reason,
                question_redacted=clean_question,
                player_hash=pseudonym(player_id),
            )
        )
    return a
