"""Knowledge base loader: one YAML per document, four languages rendered from shared facts."""

import itertools
import re
from datetime import date
from pathlib import Path

import yaml
from sqlalchemy import delete, insert, select
from sqlalchemy.engine import Engine

from liveops.db import chunks, documents
from liveops.i18n import LANGS, fmt_date
from liveops.retrieval import embed


def load_docs(kb_dir: str | Path) -> list[dict]:
    return [
        yaml.safe_load(p.read_text(encoding="utf-8")) for p in sorted(Path(kb_dir).glob("*.yaml"))
    ]


def render(doc: dict, field: str, lang: str) -> str:
    vals = dict(doc.get("facts") or {})
    vals["valid_from"] = fmt_date(doc["valid_from"], lang)
    if doc.get("valid_to"):
        vals["valid_to"] = fmt_date(doc["valid_to"], lang)
    return str(doc[field][lang]).format_map(vals).strip()


def split_paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


def validate(docs: list[dict]) -> None:
    """Every document must exist in all four languages with identical placeholders."""
    for d in docs:
        for field in ("title", "body"):
            missing = set(LANGS) - set(d[field])
            if missing:
                raise ValueError(f"{d['id']}.{field} missing languages {sorted(missing)}")
        for field in ("title", "body"):
            ph = {lang: set(re.findall(r"\{(\w+)\}", d[field][lang])) for lang in LANGS}
            if len({frozenset(v) for v in ph.values()}) != 1:
                raise ValueError(f"{d['id']}.{field} placeholder mismatch across languages: {ph}")
    # Two versions of one topic valid on the same day would make "which applies" ambiguous.
    by_topic: dict[str, list[dict]] = {}
    for d in docs:
        by_topic.setdefault(d["topic"], []).append(d)
    for topic, versions in by_topic.items():
        versions.sort(key=lambda d: d["valid_from"])
        for a, b in itertools.pairwise(versions):
            if a["valid_to"] is None or a["valid_to"] >= b["valid_from"]:
                raise ValueError(f"topic {topic}: {a['id']} overlaps {b['id']}")


def ingest(engine: Engine, kb_dir: str | Path) -> int:
    docs = load_docs(kb_dir)
    validate(docs)
    n = 0
    with engine.begin() as c:
        c.execute(delete(chunks))
        c.execute(delete(documents))
        for d in docs:
            c.execute(
                insert(documents).values(
                    doc_id=d["id"],
                    topic=d["topic"],
                    kind=d["kind"],
                    valid_from=d["valid_from"],
                    valid_to=d.get("valid_to"),
                    facts=d.get("facts") or {},
                )
            )
            for lang in LANGS:
                title = render(d, "title", lang)
                for seq, para in enumerate(split_paragraphs(render(d, "body", lang))):
                    c.execute(
                        insert(chunks).values(
                            doc_id=d["id"],
                            topic=d["topic"],
                            kind=d["kind"],
                            lang=lang,
                            seq=seq,
                            title=title,
                            text=para,
                            keywords=d["keywords"][lang],
                            valid_from=d["valid_from"],
                            valid_to=d.get("valid_to"),
                            embedding=embed(f"{title} {para}", lang),
                        )
                    )
                    n += 1
    return n


def active_on(engine: Engine, d: date) -> list[dict]:
    with engine.connect() as c:
        rows = (
            c.execute(
                select(documents)
                .where(
                    (documents.c.valid_from <= d)
                    & ((documents.c.valid_to.is_(None)) | (documents.c.valid_to >= d))
                )
                .order_by(documents.c.doc_id)
            )
            .mappings()
            .all()
        )
    return [dict(r) for r in rows]
