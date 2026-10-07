"""Patch-notes drafter: tickets in, notes grouped by system out, every sentence traced to a ticket.

Two independent safeguards:
1. Tickets whose player impact is unclear are not drafted; they go to `needs_decision`.
2. `check_claims` re-maps every sentence to the tickets by word overlap, regardless of which
   ticket ids the drafter attached. A sentence with no supporting ticket is flagged `unmapped`.
   The same check runs on human-edited notes via POST /patchnotes/check.
"""

import csv
import re
from dataclasses import dataclass, field
from pathlib import Path

from liveops.i18n import STOPWORDS, tokens
from liveops.llm import LLM, DraftSentence, Ticket

UNCLEAR = {"", "tbd", "todo", "unknown", "unclear", "?", "n/a", "na", "none", "internal"}
MIN_IMPACT_WORDS = 4
# Share of a sentence's content words that must appear in one ticket for the claim to count.
SUPPORT_THRESHOLD = 0.6
_STOP = set(STOPWORDS["en"]) | {"we", "now", "has", "been", "your", "its", "their", "which", "also"}


@dataclass
class Flag:
    ticket_id: str | None
    text: str
    reason: str


@dataclass
class Draft:
    sections: dict[str, list[DraftSentence]] = field(default_factory=dict)
    needs_decision: list[Flag] = field(default_factory=list)
    unmapped: list[Flag] = field(default_factory=list)


def impact_unclear(t: Ticket) -> str | None:
    impact = t.player_impact.strip()
    if impact.lower().rstrip(".") in UNCLEAR:
        return "player impact missing or marked unclear"
    if len(impact.split()) < MIN_IMPACT_WORDS:
        return "player impact too short to describe safely"
    return None


def _content(text: str) -> set[str]:
    return {w for w in tokens(text) if w not in _STOP and len(w) > 2}


def supporting_tickets(sentence: str, tickets: list[Ticket]) -> list[str]:
    words = _content(sentence)
    if not words:
        return []
    out = []
    for t in tickets:
        src = _content(f"{t.title} {t.description} {t.player_impact} {' '.join(t.systems)}")
        if len(words & src) / len(words) >= SUPPORT_THRESHOLD:
            out.append(t.id)
    return out


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def check_claims(sentences: list[str], tickets: list[Ticket]) -> list[tuple[str, list[str]]]:
    return [(s, supporting_tickets(s, tickets)) for s in sentences]


def draft(llm: LLM, tickets: list[Ticket]) -> Draft:
    d = Draft()
    known = {t.id for t in tickets}
    for t in tickets:
        why = impact_unclear(t)
        if why:
            d.needs_decision.append(Flag(t.id, t.title, why))
            continue
        system = (t.systems[0] if t.systems else "general").strip().lower() or "general"
        for s in llm.draft_sentences(t):
            claimed = [i for i in s.ticket_ids if i in known]
            support = supporting_tickets(s.text, tickets)
            # Keep only ticket links the text actually supports.
            linked = [i for i in claimed if i in support] or support
            if not linked:
                d.unmapped.append(Flag(t.id, s.text, "sentence not supported by any ticket"))
                continue
            d.sections.setdefault(system, []).append(DraftSentence(s.text, linked))
    d.sections = dict(sorted(d.sections.items()))
    return d


def load_csv(path: str | Path) -> list[Ticket]:
    """Ticket importer. Columns: id,title,description,systems,player_impact (systems `;`-separated)."""
    with Path(path).open(encoding="utf-8", newline="") as f:
        return [
            Ticket(
                r["id"].strip(),
                r["title"].strip(),
                r.get("description", "").strip(),
                [s.strip() for s in r.get("systems", "").split(";") if s.strip()],
                r.get("player_impact", "").strip(),
            )
            for r in csv.DictReader(f)
        ]


def to_markdown(d: Draft) -> str:
    lines = ["# Patch notes (draft)", ""]
    for system, sents in d.sections.items():
        lines += [f"## {system.title()}", ""]
        lines += [f"- {s.text} ({', '.join(s.ticket_ids)})" for s in sents]
        lines.append("")
    if d.needs_decision:
        lines += ["## Needs a human decision", ""]
        lines += [f"- {f.ticket_id}: {f.text} ({f.reason})" for f in d.needs_decision]
        lines.append("")
    if d.unmapped:
        lines += ["## Unmapped sentences (removed)", ""]
        lines += [f"- {f.text}" for f in d.unmapped]
        lines.append("")
    return "\n".join(lines)
