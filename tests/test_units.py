from datetime import date

from liveops import patchnotes, rules
from liveops.i18n import detect_lang
from liveops.llm import Ticket
from liveops.pii import pseudonym, redact
from liveops.players import ALLOWED_PLAYER_FIELDS
from liveops.retrieval import status_on

CFG = rules.load_rules("config/escalation.yaml")


def test_status_on_boundaries():
    f, t = date(2026, 11, 14), date(2026, 11, 22)
    assert status_on(f, t, date(2026, 11, 13)) == "upcoming"
    assert status_on(f, t, f) == "active" and status_on(f, t, t) == "active"
    assert status_on(f, t, date(2026, 11, 23)) == "expired"
    assert status_on(f, None, date(2030, 1, 1)) == "active"


def test_rules_first_match_and_upset_heuristics():
    assert (
        rules.check(CFG, "someone hacked me and I want a refund", "en").rule_id
        == "account_security"
    )
    assert rules.check(CFG, "WHY IS THE SERVER DOWN AGAIN", "en").rule_id == "upset"
    assert rules.check(CFG, "where??? help!!!", "en").rule_id == "upset"
    assert rules.check(CFG, "Is crossplay supported?", "en") is None


def test_rules_match_other_languages():
    assert rules.check(CFG, "Remboursement please", "en").rule_id == "billing"


def test_detect_lang():
    assert detect_lang("Wo ist mein Artikel?") == "de"
    assert detect_lang("Where is my item?") == "en"


def test_redact_and_pseudonym():
    out = redact("mail ada@example.com card 4111 1111 1111 1111")
    assert "ada@example.com" not in out and "4111" not in out
    assert pseudonym("P-1") == pseudonym("P-1") != pseudonym("P-2")
    assert pseudonym(None) is None


def test_account_allowlist_excludes_sensitive_fields():
    assert "email" not in ALLOWED_PLAYER_FIELDS and "card_last4" not in ALLOWED_PLAYER_FIELDS


def test_impact_unclear():
    mk = lambda impact: Ticket("T", "t", "", [], impact)
    assert patchnotes.impact_unclear(mk("TBD"))
    assert patchnotes.impact_unclear(mk("Fewer stalls"))
    assert patchnotes.impact_unclear(mk("Daily rewards now reset at midnight.")) is None


def test_supporting_tickets_requires_overlap():
    t = Ticket("T1", "Gift limit", "Raise daily limit", ["social"], "You can send 5 gifts per day.")
    assert patchnotes.supporting_tickets("You can now send 5 gifts per day.", [t]) == ["T1"]
    assert patchnotes.supporting_tickets("Flying mounts are added.", [t]) == []


def test_load_csv_and_eval_gate():
    from liveops.evals import evaluate

    assert len(patchnotes.load_csv("data/tickets/sprint-42.csv")) == 8
    r = evaluate()
    assert r["failures"] == {} and r["support_pass_rate"] == 1.0


def test_kb_rejects_overlapping_versions():
    import pytest

    from liveops import kb

    docs = kb.load_docs("data/kb")
    kb.validate(docs)  # shipped KB is clean
    v1 = next(d for d in docs if d["id"] == "policy-compensation-v1")
    v1["valid_to"] = date(2026, 10, 1)  # same day v2 starts
    with pytest.raises(ValueError, match="overlaps"):
        kb.validate(docs)
