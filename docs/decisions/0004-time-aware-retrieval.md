# 0004: Time-aware retrieval by topic

## Status
Accepted

## Context
An expired event must never be described as active, and the compensation policy changed on 2026-10-01.

## Decision
Retrieval groups chunks by topic. Within a topic, the version valid on `as_of` wins; if none is valid, the
nearest version is used and the answer is marked `expired` or `upcoming` with a dated note. `as_of` is an API
field so support can answer "what applied on the day of the outage".

## Consequences
Documents need a `topic` and non-overlapping validity per topic; `kb.validate` rejects overlaps at ingest.
