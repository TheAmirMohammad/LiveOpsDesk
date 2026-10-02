"""Model adapter. Every model call goes through `LLM`, so the system runs offline.

`StubLLM` is deterministic and extractive: it does not generate text, it returns knowledge-base
passages and ticket impact lines verbatim. It exists so the pipeline, rules and checks are
testable without an API key. No hosted-model adapter is implemented in this repo.
"""

from dataclasses import dataclass
from typing import Protocol


@dataclass
class Ticket:
    id: str
    title: str
    description: str
    systems: list[str]
    player_impact: str


@dataclass
class DraftSentence:
    text: str
    ticket_ids: list[str]


class LLM(Protocol):
    def compose_answer(
        self, *, lang: str, question: str, passages: list[str], extras: list[str]
    ) -> str: ...

    def draft_sentences(self, ticket: Ticket) -> list[DraftSentence]: ...


class StubLLM:
    name = "stub-extractive"

    def compose_answer(
        self, *, lang: str, question: str, passages: list[str], extras: list[str]
    ) -> str:
        return " ".join([*extras, *passages]).strip()

    def draft_sentences(self, ticket: Ticket) -> list[DraftSentence]:
        text = ticket.player_impact.strip()
        if text and text[-1] not in ".!?":
            text += "."
        return [DraftSentence(text=text, ticket_ids=[ticket.id])]
