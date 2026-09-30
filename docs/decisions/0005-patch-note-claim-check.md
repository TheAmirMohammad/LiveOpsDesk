# 0005: Patch-note claims are re-checked against tickets

## Status
Accepted

## Context
A drafted patch note must not promise something no ticket delivers.

## Decision
- Tickets with missing, placeholder (`TBD`, `internal`) or very short player impact go to `needs_decision`
  instead of being drafted.
- Every drafted sentence is re-mapped to tickets by content-word overlap (60% of a sentence's content words must
  appear in one ticket), ignoring the ticket ids the drafter attached. Unsupported sentences are removed and
  listed. `POST /patchnotes/check` runs the same check on human-edited notes.

## Consequences
Word overlap catches invented claims ("500 free Embers") but not a wrong number inside an otherwise matching
sentence if the number word also appears in the ticket. It is a guard, not a proof.
