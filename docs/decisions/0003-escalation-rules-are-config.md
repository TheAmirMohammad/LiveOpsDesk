# 0003: Escalation rules are configuration and run before retrieval

## Status
Accepted

## Context
Billing and account security must reach a human, and an upset player should not get a canned FAQ answer.

## Decision
- Rules live in `config/escalation.yaml`, checked in order, first match wins. Keywords match at word starts,
  accent-insensitive, in the player's language and in the other three (mixed-language messages still escalate).
- `handover_only` returns a handover message and no knowledge-base content. `answer_and_escalate`
  (compensation) quotes the policy valid on that day and states that nothing is granted.
- A low retrieval score also escalates (`confidence_threshold`).

## Consequences
Support leads can change rules without a deploy of new code. Keyword rules miss sarcasm and polite
frustration; the "upset" rule is a heuristic (keywords, 3+ exclamation marks, 70% capitals).
