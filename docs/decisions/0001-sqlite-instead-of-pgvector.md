# 0001: SQLite through SQLAlchemy instead of PostgreSQL + pgvector

## Status
Accepted

## Context
The proposal names PostgreSQL with pgvector, with validity ranges and language metadata on every chunk. The
goal of this repo is a service a reviewer can run with `uv sync` and no database server.

## Decision
- Tables are SQLAlchemy Core (`liveops/db.py`); the default URL is SQLite. Every chunk row carries
  `valid_from`, `valid_to`, `lang`, `topic` and `kind`, which is the metadata the proposal asks for.
- Vectors are stored as JSON and scored in Python (`liveops/retrieval.py`).

## Consequences
Fine for a knowledge base of tens of documents. For thousands, move to Postgres + pgvector: the schema
already has the date and language columns, so the change is the vector column, an index, and pushing the date
filter and the cosine ordering into SQL. The Postgres driver is a dependency, but this path is not tested.
