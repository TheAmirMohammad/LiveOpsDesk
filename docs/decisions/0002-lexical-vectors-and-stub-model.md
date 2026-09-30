# 0002: Hashed lexical vectors and a deterministic stub model

## Status
Accepted

## Context
Answers and tests must be reproducible offline with no API key and no model download.

## Decision
- `retrieval.embed` hashes words and character trigrams into 512 buckets. It is lexical matching, not a
  semantic embedding; each document also carries per-language keywords that add a bonus.
- The model sits behind the `LLM` protocol in `liveops/llm.py`. `StubLLM` composes answers only from the
  retrieved passages and account lines, and drafts a patch note from a ticket's `player_impact` text.

## Consequences
Paraphrases that share no words with a document fall below the confidence threshold and escalate. That is the
safe failure, but it means recall on real player phrasing would be lower than the eval set shows. A hosted model
can be added as a second `LLM` implementation without touching the pipeline.
