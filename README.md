# LiveOps Desk

[![CI](https://github.com/TheAmirMohammad/LiveOpsDesk/actions/workflows/ci.yml/badge.svg)](https://github.com/TheAmirMohammad/LiveOpsDesk/actions/workflows/ci.yml)

A support and patch-notes assistant for a live game. Players get answers grounded in the rules, known issues,
compensation policy and events **that are valid on the day they ask**. The live team gets patch notes drafted from
change tickets, where every sentence is traced back to a ticket and tickets with unclear impact are held for a
human. All data is synthetic; the model is a deterministic offline stub, so no API key is needed.

## The problem

Live-game support is repetitive and error-sensitive. Typical failures of a naive chatbot:

- it describes last month's event as running, or quotes the old compensation policy;
- it "answers" a refund or hacked-account question that must go to a human;
- it guesses where a purchase is instead of looking it up;
- patch notes promise things no ticket delivered.

Each of these is a test or eval case in this repo.

## Architecture

```mermaid
flowchart LR
    Q[POST /support/ask] --> R{escalation rules<br/>config/escalation.yaml}
    R -- billing / security / upset --> H[handover message,<br/>no KB content]
    R -- otherwise --> A{item-status intent<br/>+ player_id?}
    A -- yes --> T[account tool<br/>allowlisted fields only]
    A --> V[time-aware retrieval<br/>valid on as_of, per topic]
    T --> M[LLM interface<br/>StubLLM]
    V -- score < threshold --> H
    V --> M --> O[answer + dated sources<br/>+ status expired/upcoming]
    P[POST /patchnotes/draft] --> U{impact clear?}
    U -- no --> N[needs_decision]
    U -- yes --> D[draft sentence] --> C[claim check:<br/>sentence maps to a ticket?]
    C -- no --> X[unmapped, removed]
    C -- yes --> S[section by system]
```

- `liveops/support.py`: rules first, then the account tool, then retrieval, then the model. PII is redacted
  before retrieval and storage; the player id is stored only as a hash.
- `liveops/retrieval.py`: hashed word/trigram vectors plus per-language keywords, grouped by topic; the version
  valid on `as_of` wins, otherwise the nearest one is returned and flagged `expired` or `upcoming`.
- `liveops/kb.py`: one YAML per document with facts rendered into EN/DE/FR/NL from one source of truth; ingest
  rejects missing languages, mismatched placeholders and overlapping versions of a topic.
- `liveops/players.py`: read-only lookup that only selects allowlisted columns (`email`, `card_last4` exist
  in the synthetic table and can never be read).
- `liveops/patchnotes.py`: drafting, unclear-impact flags, claim-to-ticket check, CSV importer.
- `liveops/llm.py`: `LLM` protocol and `StubLLM`.

Decisions are in [docs/decisions](docs/decisions): SQLite instead of pgvector (0001), lexical vectors and the stub
model (0002), escalation rules as config (0003), time-aware retrieval (0004), patch-note claim check (0005),
eval gate (0006).

## Quickstart

```bash
uv sync
uv run liveops serve                    # http://127.0.0.1:8000/docs
curl -s localhost:8000/support/ask -H 'content-type: application/json' \
  -d '{"question": "Is Ember Rush still on?", "as_of": "2026-12-01"}'
curl -s localhost:8000/support/ask -H 'content-type: application/json' \
  -d '{"question": "Where is my item?", "player_id": "P-1001"}'
```

Without HTTP:

```bash
uv run liveops ask "Läuft Ember Rush noch?" --as-of 2026-12-01
uv run liveops draft data/tickets/sprint-42.csv
```

With Docker: `docker compose up --build` starts the API on :8000, Prometheus on :9090 and Grafana on :3000
(dashboard "LiveOps Desk"). Configuration: [.env.example](.env.example); `LIVEOPS_TODAY` pins the date for demos.

### API

| Endpoint | Purpose |
|---|---|
| `POST /support/ask` | `question`, optional `lang`, `player_id` (`P-1234`), `as_of`. Returns `answer`, `status` (`answered`/`expired`/`upcoming`/`escalated`), `escalate`, `reason`, dated `sources`, `used_account` |
| `POST /support/feedback` | agent verdict (`helpful`/`wrong`) on an `answer_id` |
| `POST /patchnotes/draft` | tickets in; notes grouped by system with ticket ids, `needs_decision`, `unmapped`, Markdown |
| `POST /patchnotes/check` | check human-written notes against tickets; lists unsupported sentences |
| `GET /kb/validity?date=` | which documents are valid on a date |
| `GET /healthz`, `GET /metrics` | health, Prometheus metrics |

The spec is committed at [docs/openapi.json](docs/openapi.json); a test and a CI step fail if it drifts
(`uv run liveops openapi` regenerates it).

## Tests, eval and benchmark

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy liveops
uv run pytest -q                          # 23 tests
uv run liveops eval --gate                # eval set, fails below thresholds
uv run python benchmarks/bench_ask.py     # in-process latency
```

Measured on an Apple Silicon Mac (arm64), Python 3.14, stub model, SQLite:

| Metric | Value |
|---|---|
| Support cases (EN/DE/FR/NL, dated, escalations, account lookup, PII) | 24 |
| Support pass rate | 1.0 |
| Escalation recall (cases that must escalate) | 1.0 |
| Patch-note claim check accuracy (4 cases) | 1.0 |
| Unclear-impact tickets flagged (sample sprint, 3 of 8) | 3/3, 0 false positives |
| Drafted notes not mapped to a ticket | 0 |
| `POST /support/ask` latency, 480 in-process requests | p50 3.58 ms, p95 4.07 ms, p99 5.12 ms |

**These numbers are a regression gate, not a quality claim.** I tuned the keywords, rules and threshold while
writing the eval cases, so the set is not held out. Latency is in-process through `TestClient` with the stub
model; a real LLM call would dominate it.

## Limitations

- Retrieval is lexical. A paraphrase that shares no words with a document escalates as low confidence.
- The stub model stitches passages together; it does not write fluent answers. Swapping in a hosted model is
  a second `LLM` implementation, not done here.
- SQLite only; PostgreSQL + pgvector from the proposal is not implemented (ADR 0001).
- The "upset" rule is keywords plus exclamation marks and capitals; it misses polite or sarcastic frustration.
- The claim check is word overlap: it catches invented claims, not every wrong number.
- No authentication; the account tool trusts the `player_id` it is given.
- Docker images and the compose stack were written but not run on the development machine.

## What I would do next

- A held-out eval set written by someone else, plus real player phrasings, to measure retrieval honestly.
- Postgres + pgvector with the date filter in SQL, and a multilingual embedding model behind the same interface.
- A hosted-model `LLM` with a groundedness check on the output against the retrieved passages.
- Auth on the account tool (the player id should come from a session, not the request body).
- A small review UI for `needs_decision` tickets and agent feedback.

## License

MIT, see [LICENSE](LICENSE).
