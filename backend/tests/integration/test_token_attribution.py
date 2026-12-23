"""Attribution of writes to the acting token (ADR 0027 step 2, PAN-225).

An agent-token write records the token and its label on the activity row and the
comment; a cookie or personal-token write shows the human only; rows written before
the columns existed stay as they were. Per the suite convention, app imports live
inside test bodies.
"""
from __future__ import annotations

TOKENS = "/api/v1/tokens"
BOARDS = "/api/v1/boards"
CARDS = "/api/v1/cards"

ALICE = ("alice@example.com", "gh-alice")


def _bearer(raw: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {raw}"}


def _token(alice, **body) -> dict:
    r = alice.post(TOKENS, json={"name": "t", **body})
    assert r.status_code == 201, r.text
    return r.json()


def _board_id(alice) -> int:
    return alice.get(BOARDS).json()[0]["id"]


def _latest_created(alice, board_id: int) -> dict:
    rows = alice.get(f"{BOARDS}/{board_id}/activity").json()
    return next(r for r in rows if r["action"] == "created")


def test_agent_token_write_is_attributed_to_label_and_owner(login_as, client):
    alice = login_as(*ALICE)
    board_id = _board_id(alice)
    tok = _token(alice, kind="agent", label="alex")

    r = client.post(
        CARDS, json={"title": "by the agent", "board_id": board_id}, headers=_bearer(tok["token"])
    )
    assert r.status_code == 201, r.text

    row = _latest_created(alice, board_id)
    assert row["actor_kind"] == "agent"
    assert row["actor_agent_label"] == "alex"
    assert row["actor_label"] == "alice@example.com"  # the owner it acted for


def test_cookie_write_shows_the_human_only(login_as):
    alice = login_as(*ALICE)
    board_id = _board_id(alice)
    alice.post(CARDS, json={"title": "by a human", "board_id": board_id})

    row = _latest_created(alice, board_id)
    assert row["actor_kind"] == "human"
    assert row["actor_agent_label"] is None


def test_personal_token_write_shows_the_human_only(login_as, client):
    alice = login_as(*ALICE)
    board_id = _board_id(alice)
    tok = _token(alice)
    client.post(
        CARDS, json={"title": "personal", "board_id": board_id}, headers=_bearer(tok["token"])
    )

    row = _latest_created(alice, board_id)
    assert (row["actor_kind"], row["actor_agent_label"]) == ("human", None)


def test_agent_token_comment_carries_its_label(login_as, client):
    alice = login_as(*ALICE)
    board_id = _board_id(alice)
    card = alice.post(CARDS, json={"title": "c", "board_id": board_id}).json()
    tok = _token(alice, kind="agent", label="alex")

    url = f"{CARDS}/{card['id']}/comments"
    r = client.post(url, json={"body": "from the agent"}, headers=_bearer(tok["token"]))
    assert r.status_code == 201, r.text
    assert r.json()["author_agent_label"] == "alex"
    human = alice.post(url, json={"body": "from me"}).json()
    assert human["author_agent_label"] is None

    listed = {c["body"]: c["author_agent_label"] for c in alice.get(url).json()}
    assert listed == {"from the agent": "alex", "from me": None}


def test_revoking_the_token_keeps_the_label_in_history(login_as, client):
    alice = login_as(*ALICE)
    board_id = _board_id(alice)
    tok = _token(alice, kind="agent", label="alex")
    client.post(CARDS, json={"title": "x", "board_id": board_id}, headers=_bearer(tok["token"]))

    assert alice.delete(f"{TOKENS}/{tok['id']}").status_code == 204

    row = _latest_created(alice, board_id)
    assert row["actor_agent_label"] == "alex"  # denormalised: survives revocation


def test_history_written_before_the_columns_is_unchanged(login_as):
    from sqlalchemy import text

    from app.db import engine

    alice = login_as(*ALICE)
    board_id = _board_id(alice)
    alice_id = alice.get("/users/me").json()["id"]
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO activity (board_id, actor_user_id, actor_label, entity_type, "
                "entity_id, action, summary) "
                "VALUES (:b, :u, 'alice@example.com', 'card', 1, 'created', 'created KAN-1: old')"
            ),
            {"b": board_id, "u": alice_id},
        )
    feed = alice.get(f"{BOARDS}/{board_id}/activity").json()
    row = next(r for r in feed if r["summary"].endswith("old"))
    assert row["actor_kind"] is None
    assert row["actor_agent_label"] is None
