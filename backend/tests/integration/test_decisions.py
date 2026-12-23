"""Structured decisions riding the needs-human flag (PAN-270).

The ask carries a question, options, a recommendation, a deadline and the cost of
waiting; a human answers by choosing an option through ``POST /cards/{id}/resolve``.
An agent token may raise the question but never answer it. Per the suite convention,
app imports live inside test bodies.
"""
from __future__ import annotations

import pytest

CARDS = "/api/v1/cards"
TOKENS = "/api/v1/tokens"

ALICE = ("alice@example.com", "gh-alice")

ASK = {
    "question": "Which auth provider?",
    "options": ["github", "google"],
    "recommendation": "github",
    "deadline": "2030-01-01T00:00:00Z",
    "consequence": "login work is blocked",
}


@pytest.fixture
def owner(login_as):
    """A cookie-session human. (The bare ``client`` fixture has no cookie, so a bearer
    header on it is the only credential — a cookie would win over it.)"""
    return login_as(*ALICE)


def _flagged(owner, **extra):
    card = owner.post(CARDS, json={"title": "T"}).json()
    r = owner.post(f"{CARDS}/{card['id']}/needs-human", json={"decision": ASK, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def test_a_decision_is_returned_pending_with_its_options_and_default(owner):
    card = _flagged(owner)
    d = card["decision"]
    assert d["status"] == "pending"
    assert d["options"] == ["github", "google"]
    assert d["recommendation"] == "github"
    assert d["consequence"] == "login work is blocked"
    assert card["needs_human"] is True
    assert card["attention_note"] == "Which auth provider?"  # question stands in
    assert card["needs_human_at"] is not None


def test_answering_clears_the_flag_and_records_who_and_what(owner):
    card = _flagged(owner)
    r = owner.post(f"{CARDS}/{card['id']}/resolve", json={"answer": "google", "note": "SSO"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["needs_human"] is False
    assert body["attention_note"] is None
    assert body["needs_human_at"] is None
    d = body["decision"]
    assert (d["status"], d["answer"], d["answer_note"]) == ("answered", "google", "SSO")
    assert d["answered_by"] == "alice@example.com"
    assert d["answered_at"] is not None
    comments = owner.get(f"{CARDS}/{card['id']}/comments").json()
    assert [c["body"] for c in comments] == ["SSO"]


def test_answer_must_be_one_of_the_options_and_is_required(owner):
    card = _flagged(owner)
    url = f"{CARDS}/{card['id']}/resolve"
    assert owner.post(url, json={"answer": "okta"}).status_code == 422
    assert owner.post(url).status_code == 422  # a decision needs an answer
    assert owner.get(f"{CARDS}/{card['id']}").json()["needs_human"] is True


def test_answering_without_a_decision_is_422_but_plain_resolve_still_works(owner):
    card = owner.post(CARDS, json={"title": "plain"}).json()
    owner.post(f"{CARDS}/{card['id']}/needs-human", json={"attention_note": "help"})
    url = f"{CARDS}/{card['id']}/resolve"
    assert owner.post(url, json={"answer": "x"}).status_code == 422
    plain = owner.post(url)
    assert plain.status_code == 200
    assert plain.json()["needs_human"] is False


@pytest.mark.parametrize(
    "bad",
    [
        {"question": "q", "options": ["only"]},
        {"question": "q", "options": ["a", "A"]},
        {"question": "q", "options": ["a", "b"], "recommendation": "c"},
        {"question": " ", "options": ["a", "b"]},
        {"question": "q", "options": ["a", "b", "c", "d", "e", "f", "g"]},
    ],
)
def test_malformed_decisions_are_422(owner, bad):
    card = owner.post(CARDS, json={"title": "T"}).json()
    r = owner.post(f"{CARDS}/{card['id']}/needs-human", json={"decision": bad})
    assert r.status_code == 422


def test_an_agent_token_can_ask_but_not_answer(login_as, client):
    alice = login_as(*ALICE)
    raw = alice.post(
        TOKENS, json={"name": "t", "kind": "agent", "label": "alex"}
    ).json()["token"]
    h = {"Authorization": f"Bearer {raw}"}
    card = alice.post(CARDS, json={"title": "T"}).json()

    asked = client.post(f"{CARDS}/{card['id']}/needs-human", json={"decision": ASK}, headers=h)
    assert asked.status_code == 200

    r = client.post(f"{CARDS}/{card['id']}/resolve", json={"answer": "github"}, headers=h)
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "answer_requires_human"
    # still pending, and a human can still answer it
    assert alice.get(f"{CARDS}/{card['id']}").json()["decision"]["status"] == "pending"
    assert alice.post(f"{CARDS}/{card['id']}/resolve", json={"answer": "github"}).status_code == 200


def test_a_fresh_flag_replaces_an_answered_decision(owner):
    card = _flagged(owner)
    owner.post(f"{CARDS}/{card['id']}/resolve", json={"answer": "github"})
    again = owner.post(f"{CARDS}/{card['id']}/needs-human", json={"attention_note": "again"})
    assert again.json()["decision"] is None
