"""Eval runner: support cases + patch-note claim checks against an in-memory DB.

The rules and threshold were tuned while writing these cases, so the numbers are a regression
gate, not a held-out quality claim.
"""

import tempfile
from datetime import date
from pathlib import Path

import yaml

from liveops import kb, patchnotes, players, rules, support
from liveops.db import init_db, make_engine
from liveops.llm import StubLLM

GATES = {
    "support_pass_rate": 1.0,
    "escalation_recall": 1.0,
    "patch_draft_unmapped": 0,
    "claim_check_accuracy": 1.0,
    "unclear_flag_recall": 1.0,
}
UNCLEAR_EXPECTED = {"LOD-204", "LOD-205", "LOD-208"}


def _support_case(engine, cfg, c: dict) -> list[str]:  # type: ignore[no-untyped-def]
    a = support.ask(
        engine,
        StubLLM(),
        cfg,
        c["q"],
        as_of=date.fromisoformat(str(c["as_of"])),
        player_id=c.get("player_id"),
    )
    e, errs = c["expect"], []
    if "doc" in e:
        got = a.sources[0].doc_id if a.sources else None
        if got != e["doc"]:
            errs.append(f"doc {got} != {e['doc']}")
    for k in ("status", "escalate", "reason", "used_account", "lang"):
        if k in e and getattr(a, k) != e[k]:
            errs.append(f"{k} {getattr(a, k)} != {e[k]}")
    errs += [f"missing {s!r}" for s in e.get("contains", []) if s not in a.answer]
    errs += [f"leaked {s!r}" for s in e.get("absent", []) if s in a.answer]
    return errs


def evaluate(root: Path = Path(".")) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        engine = make_engine(f"sqlite:///{tmp}/eval.db")
        init_db(engine)
        kb.ingest(engine, root / "data/kb")
        players.seed_synthetic(engine)
        cfg = rules.load_rules(str(root / "config/escalation.yaml"))
        cases = yaml.safe_load((root / "evals/support_cases.yaml").read_text(encoding="utf-8"))
        failures = {c["id"]: errs for c in cases if (errs := _support_case(engine, cfg, c))}
        engine.dispose()
    esc = [c for c in cases if c["expect"].get("escalate")]
    esc_ok = [c for c in esc if c["id"] not in failures]

    tickets = patchnotes.load_csv(root / "data/tickets/sprint-42.csv")
    d = patchnotes.draft(StubLLM(), tickets)
    flagged = {f.ticket_id for f in d.needs_decision}
    pn = yaml.safe_load((root / "evals/patchnote_cases.yaml").read_text(encoding="utf-8"))
    claim_ok = 0
    for c in pn:
        mapped = patchnotes.check_claims(patchnotes.split_sentences(c["notes"]), tickets)
        n = sum(1 for _, ids in mapped if not ids)
        if n == c["expect_unmapped"]:
            claim_ok += 1
        else:
            failures[c["id"]] = [f"unmapped {n} != {c['expect_unmapped']}"]
    return {
        "support_cases": len(cases),
        "support_pass_rate": round(
            (len(cases) - sum(1 for c in cases if c["id"] in failures)) / len(cases), 3
        ),
        "escalation_recall": round(len(esc_ok) / len(esc), 3),
        "patch_draft_notes": sum(len(v) for v in d.sections.values()),
        "patch_draft_unmapped": len(d.unmapped),
        "claim_check_accuracy": round(claim_ok / len(pn), 3),
        "unclear_flag_recall": round(len(flagged & UNCLEAR_EXPECTED) / len(UNCLEAR_EXPECTED), 3),
        "unclear_flag_false_positives": len(flagged - UNCLEAR_EXPECTED),
        "failures": failures,
    }


def run(gate: bool = False) -> int:
    r = evaluate()
    for k, v in r.items():
        if k != "failures":
            print(f"{k:32} {v}")
    for cid, errs in r["failures"].items():
        print(f"FAIL {cid}: {'; '.join(errs)}")
    missed = [
        k for k, t in GATES.items() if (r[k] > t if k == "patch_draft_unmapped" else r[k] < t)
    ]
    if missed:
        print(f"gate missed: {', '.join(missed)}")
    return 1 if gate and missed else 0
