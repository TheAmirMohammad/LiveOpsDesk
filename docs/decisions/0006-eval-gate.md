# 0006: Eval set as a CI regression gate

## Status
Accepted

## Context
Rules, keywords and the confidence threshold were tuned while the eval cases were written.

## Decision
`liveops eval --gate` runs 24 support cases (4 languages, dated questions, escalations, account lookup, PII) and
4 patch-note claim cases plus the sample ticket CSV, and fails CI below the thresholds in `liveops/evals.py`.

## Consequences
A 100% score here means "no regression on cases we know", not answer quality on unseen questions. A held-out set
written by someone else is the next step.
