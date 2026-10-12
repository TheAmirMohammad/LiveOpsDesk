import json
from pathlib import Path

from liveops.api import create_app
from liveops.config import Settings


def ask(client, q, **kw):
    r = client.post("/support/ask", json={"question": q, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_healthz_and_metrics(client):
    assert client.get("/healthz").json()["status"] == "ok"
    ask(client, "Is crossplay supported?")
    m = client.get("/metrics").text
    assert "liveops_answers_total" in m and 'path="/support/ask"' in m


def test_expired_event_is_never_described_as_active(client):
    a = ask(client, "Is Ember Rush still on?", as_of="2026-12-01")
    assert a["status"] == "expired" and a["sources"][0]["doc_id"] == "event-ember-rush"
    assert "no longer active" in a["answer"]


def test_same_question_different_day_picks_policy_version(client):
    old = ask(client, "How much compensation for an outage?", as_of="2026-06-15")
    new = ask(client, "How much compensation for an outage?", as_of="2026-11-15")
    assert old["sources"][0]["doc_id"] == "policy-compensation-v1"
    assert new["sources"][0]["doc_id"] == "policy-compensation-v2"
    assert new["escalate"] and new["reason"] == "compensation_request"


def test_billing_and_security_hand_over_without_kb_content(client):
    for q, reason in [
        ("I want a refund", "billing"),
        ("Mein Konto wurde gehackt", "account_security"),
    ]:
        a = ask(client, q)
        assert a["status"] == "escalated" and a["reason"] == reason and a["sources"] == []


def test_answers_in_detected_language(client):
    for q, lang in [
        ("Läuft Ember Rush noch?", "de"),
        ("Ember Rush est-il actif ?", "fr"),
        ("Kan ik cadeaus sturen naar vrienden?", "nl"),
    ]:
        assert ask(client, q)["lang"] == lang


def test_unknown_topic_escalates_low_confidence(client):
    a = ask(client, "What is the best pizza topping?")
    assert a["escalate"] and a["reason"] == "low_confidence"


def test_account_lookup_uses_data_and_never_leaks_pii(client):
    a = ask(client, "Where is my item?", player_id="P-1001")
    assert a["used_account"] and "ORD-" in a["answer"]
    assert "@" not in a["answer"]
    assert (
        client.post("/support/ask", json={"question": "x", "player_id": "bob"}).status_code == 422
    )


def test_pii_redacted_from_stored_question(client):
    ask(client, "My email is ada@example.com, is crossplay supported?")
    from sqlalchemy import select

    from liveops.db import answers

    with client.app.state.engine.connect() as c:
        stored = c.execute(select(answers.c.question_redacted)).scalars().all()
    assert stored and all("ada@example.com" not in s for s in stored)


def test_feedback_roundtrip(client):
    a = ask(client, "Is crossplay supported?")
    r = client.post("/support/feedback", json={"answer_id": a["answer_id"], "verdict": "wrong"})
    assert r.json()["recorded"]
    missing = client.post("/support/feedback", json={"answer_id": "0" * 32, "verdict": "helpful"})
    assert missing.status_code == 404


def test_patchnotes_draft_groups_and_flags(client):
    tickets = [
        {
            "id": "T1",
            "title": "Gift limit",
            "description": "Raise limit to 5",
            "systems": ["social"],
            "player_impact": "You can now send up to 5 gifts per day.",
        },
        {"id": "T2", "title": "Cache refactor", "systems": ["inventory"], "player_impact": "TBD"},
    ]
    d = client.post("/patchnotes/draft", json={"tickets": tickets}).json()
    assert d["sections"][0]["system"] == "social"
    assert d["sections"][0]["notes"][0]["ticket_ids"] == ["T1"]
    assert [f["ticket_id"] for f in d["needs_decision"]] == ["T2"]


def test_patchnotes_check_flags_invented_claim(client):
    tickets = [
        {
            "id": "T1",
            "title": "Ranger rebalance",
            "systems": ["classes"],
            "player_impact": "Ranger longbow damage is reduced by 8 percent.",
        }
    ]
    r = client.post(
        "/patchnotes/check",
        json={
            "notes": "Ranger longbow damage is reduced by 8 percent. Everyone gets 500 free Embers.",
            "tickets": tickets,
        },
    ).json()
    assert r["unmapped"] == ["Everyone gets 500 free Embers."]


def test_kb_validity_endpoint(client):
    ids = {d["doc_id"] for d in client.get("/kb/validity?date=2026-11-15").json()["active"]}
    assert "event-ember-rush" in ids and "policy-compensation-v1" not in ids


def test_committed_openapi_matches_app(tmp_path):
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path}/o.db"))
    committed = json.loads(Path("docs/openapi.json").read_text())
    assert committed == json.loads(json.dumps(app.openapi())), "run `liveops openapi`"
