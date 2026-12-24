"""Evidence links and reviewer verdicts (PAN-267, PAN-268)."""
from __future__ import annotations

CARDS = "/api/v1/cards"
BOARDS = "/api/v1/boards"


def _card(c):
    board = c.post(BOARDS, json={"name": "B"}).json()["id"]
    return c.post(CARDS, json={"title": "t", "board_id": board}).json()


def _link(c, card, **body):
    r = c.post(f"{CARDS}/{card['id']}/links", json=body)
    assert r.status_code == 201, r.text
    return r.json()["links"][-1]


def test_evidence_carries_a_kind_and_who_added_it(logged_in_client):
    c = logged_in_client
    card = _card(c)
    pr = _link(c, card, url="https://github.com/o/r/pull/1", kind="pr")
    assert pr["kind"] == "pr" and pr["label"] == "pr"  # label defaults to the kind
    assert pr["added_by"] and pr["added_by_agent_label"] is None
    plain = _link(c, card, label="branch", url="https://x/y")
    assert plain["kind"] == "link"


def test_kaya_and_cuttlefish_artifacts_are_accepted(logged_in_client):
    c = logged_in_client
    card = _card(c)
    for url in ("https://kaya.example/notes/42", "https://cuttlefish.example/runs/9/artifact"):
        assert _link(c, card, url=url, kind="artifact")["kind"] == "artifact"


def test_a_plain_link_still_needs_a_label_and_bad_kinds_are_422(logged_in_client):
    c = logged_in_client
    card = _card(c)
    assert c.post(f"{CARDS}/{card['id']}/links", json={"url": "https://x"}).status_code == 422
    r = c.post(f"{CARDS}/{card['id']}/links", json={"url": "https://x", "kind": "vibes"})
    assert r.status_code == 422


def test_an_agent_token_is_named_on_the_evidence_it_adds(login_as, client):
    owner = login_as("alice@example.com", "gh-alice")
    card = _card(owner)
    tok = owner.post(
        "/api/v1/tokens", json={"name": "bot", "kind": "agent", "label": "reviewer-bot"}
    ).json()["token"]
    r = client.post(
        f"{CARDS}/{card['id']}/links",
        json={"url": "https://ci/1", "kind": "ci_run"},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["links"][-1]["added_by_agent_label"] == "reviewer-bot"


def test_verdicts_are_append_only_with_history_and_a_latest(logged_in_client):
    c = logged_in_client
    card = _card(c)
    assert c.get(f"{CARDS}/{card['id']}").json()["verdict"] is None
    shot = _link(c, card, url="https://s/1.png", kind="screenshot")
    first = c.post(
        f"{CARDS}/{card['id']}/verdicts",
        json={"verdict": "fail", "summary": "button misaligned", "evidence_ids": [shot["id"]]},
    )
    assert first.status_code == 201, first.text
    assert first.json()["evidence_ids"] == [shot["id"]]
    c.post(f"{CARDS}/{card['id']}/verdicts", json={"verdict": "pass"})

    latest = c.get(f"{CARDS}/{card['id']}").json()["verdict"]
    assert latest["verdict"] == "pass" and latest["actor_kind"] == "human"
    history = c.get(f"{CARDS}/{card['id']}/verdicts").json()
    assert [v["verdict"] for v in history] == ["pass", "fail"]  # newest first, none edited


def test_verdict_must_be_valid_and_evidence_must_be_on_the_card(logged_in_client):
    c = logged_in_client
    card, other = _card(c), _card(c)
    foreign = _link(c, other, url="https://elsewhere", kind="note")
    url = f"{CARDS}/{card['id']}/verdicts"
    assert c.post(url, json={"verdict": "maybe"}).status_code == 422
    assert c.post(url, json={"verdict": "pass", "evidence_ids": [foreign["id"]]}).status_code == 422
    assert c.post(f"{CARDS}/999999/verdicts", json={"verdict": "pass"}).status_code == 404


def test_the_verdict_rides_on_list_reads_too(logged_in_client):
    c = logged_in_client
    card = _card(c)
    c.post(f"{CARDS}/{card['id']}/verdicts", json={"verdict": "needs_po"})
    rows = c.get(CARDS, params={"board_id": card["board_id"]}).json()
    assert rows[0]["verdict"]["verdict"] == "needs_po"
