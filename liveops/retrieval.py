"""Deterministic hashed bag-of-words embeddings and time-aware topic retrieval.

No model download: vectors come from word and character-trigram features hashed with crc32 into
DIM buckets. This is lexical matching, not semantic embedding (see ADR-0002).
"""

import math
import zlib
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.engine import Engine

from liveops.db import chunks
from liveops.i18n import STOPWORDS, fold, tokens

DIM = 512


def embed(text: str, lang: str) -> list[float]:
    stop = {fold(w) for w in STOPWORDS[lang]}
    vec = [0.0] * DIM
    for w in tokens(text):
        if w in stop or len(w) < 2:
            continue
        vec[zlib.crc32(w.encode()) % DIM] += 1.0
        if len(w) >= 4:
            padded = f"#{w}#"
            for i in range(len(padded) - 2):
                vec[zlib.crc32(padded[i : i + 3].encode()) % DIM] += 0.4
    vec = [1.0 + math.log(v) if v > 0 else 0.0 for v in vec]
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def cosine(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def status_on(valid_from: date, valid_to: date | None, d: date) -> str:
    if d < valid_from:
        return "upcoming"
    if valid_to is not None and d > valid_to:
        return "expired"
    return "active"


@dataclass
class Hit:
    doc_id: str
    topic: str
    kind: str
    title: str
    text: str
    valid_from: date
    valid_to: date | None
    status: str
    score: float


def _keyword_bonus(query: str, keywords: list[str]) -> float:
    q = " " + " ".join(tokens(query)) + " "
    hits = sum(1 for k in keywords if f" {' '.join(tokens(k))} " in q)
    return min(hits, 3) * 0.08


def retrieve(engine: Engine, query: str, lang: str, as_of: date, top_topics: int = 3) -> list[Hit]:
    """Rank topics for `query` in `lang`; per topic pick the version valid on `as_of`.

    If no version is valid on that date the topic is returned with its nearest expired/upcoming
    version and a non-active `status`, so callers say "expired" instead of silently using it.
    """
    qv = embed(query, lang)
    with engine.connect() as c:
        rows = c.execute(select(chunks).where(chunks.c.lang == lang)).mappings().all()
    best: dict[str, dict] = {}  # doc_id -> best chunk
    for r in rows:
        s = cosine(qv, r["embedding"]) + _keyword_bonus(query, r["keywords"])
        if r["doc_id"] not in best or s > best[r["doc_id"]]["score"]:
            best[r["doc_id"]] = {"row": r, "score": s}
    by_topic: dict[str, list[Hit]] = {}
    for b in best.values():
        r = b["row"]
        by_topic.setdefault(r["topic"], []).append(
            Hit(
                r["doc_id"],
                r["topic"],
                r["kind"],
                r["title"],
                r["text"],
                r["valid_from"],
                r["valid_to"],
                status_on(r["valid_from"], r["valid_to"], as_of),
                b["score"],
            )
        )
    out: list[Hit] = []
    for hits in by_topic.values():
        topic_score = max(h.score for h in hits)
        active = [h for h in hits if h.status == "active"]
        if active:
            pick = max(active, key=lambda h: h.valid_from)
        else:  # nearest in time: latest expired, else earliest upcoming
            expired = [h for h in hits if h.status == "expired"]
            pick = (
                max(expired, key=lambda h: h.valid_to or date.min)
                if expired
                else min(hits, key=lambda h: h.valid_from)
            )
        pick.score = topic_score
        out.append(pick)
    return sorted(out, key=lambda h: -h.score)[:top_topics]


def passages_for(engine: Engine, doc_id: str, lang: str) -> list[str]:
    with engine.connect() as c:
        rows = c.execute(
            select(chunks.c.text)
            .where((chunks.c.doc_id == doc_id) & (chunks.c.lang == lang))
            .order_by(chunks.c.seq)
        )
        return [r[0] for r in rows]
