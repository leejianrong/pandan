"""The cross-board "needs you" list (PAN-259). App imports live inside test bodies."""
from __future__ import annotations

CARDS = "/api/v1/cards"
BOARDS = "/api/v1/boards"
NEEDS = "/api/v1/needs-you"
TOKENS = "/api/v1/tokens"

ALICE = ("alice@example.com", "gh-alice")
BOB = ("bob@example.com", "gh-bob")


def _flag(c, board_id, title, **body):
    card = c.post(CARDS, json={"title": title, "board_id": board_id}).json()
    r = c.post(f"{CARDS}/{card['id']}/needs-human", json=body)
    assert r.status_code == 200, r.text
    return card


def test_lists_flagged_cards_across_boards_with_board_and_age(login_as):
    alice = login_as(*ALICE)
    first = alice.get(BOARDS).json()[0]["id"]
    second = alice.post(BOARDS, json={"name": "Second"}).json()["id"]
    _flag(alice, first, "one", attention_note="look at this")
    _flag(alice, second, "two", attention_note="and this")
    alice.post(CARDS, json={"title": "unflagged", "board_id": first})

    rows = alice.get(NEEDS).json()
    assert {r["title"] for r in rows} == {"one", "two"}
    assert {r["board_id"] for r in rows} == {first, second}
    row = next(r for r in rows if r["title"] == "two")
    assert row["board_name"] == "Second"
    assert row["attention_note"] == "and this"
    assert row["age_seconds"] >= 0 and row["flagged_at"]


def test_answering_a_card_clears_it_from_the_list(login_as):
    alice = login_as(*ALICE)
    board = alice.get(BOARDS).json()[0]["id"]
    card = _flag(
        alice, board, "d", decision={"question": "Which?", "options": ["a", "b"]}
    )
    assert [r["card_id"] for r in alice.get(NEEDS).json()] == [card["id"]]
    alice.post(f"{CARDS}/{card['id']}/resolve", json={"answer": "a"})
    assert alice.get(NEEDS).json() == []


def test_a_deadline_outranks_priority_and_age(login_as):
    alice = login_as(*ALICE)
    board = alice.get(BOARDS).json()[0]["id"]
    old = _flag(alice, board, "oldest, no deadline", attention_note="x")
    urgent = alice.post(
        CARDS, json={"title": "urgent prio", "board_id": board, "priority": "urgent"}
    ).json()
    alice.post(f"{CARDS}/{urgent['id']}/needs-human", json={"attention_note": "y"})
    soon = _flag(
        alice,
        board,
        "soon",
        decision={
            "question": "q",
            "options": ["a", "b"],
            "deadline": "2030-01-01T00:00:00Z",
        },
    )
    later = _flag(
        alice,
        board,
        "later",
        decision={
            "question": "q",
            "options": ["a", "b"],
            "deadline": "2031-01-01T00:00:00Z",
        },
    )
    order = [r["card_id"] for r in alice.get(NEEDS).json()]
    assert order == [soon["id"], later["id"], urgent["id"], old["id"]]


def test_a_past_deadline_is_flagged_overdue(login_as):
    alice = login_as(*ALICE)
    board = alice.get(BOARDS).json()[0]["id"]
    _flag(
        alice,
        board,
        "late",
        decision={"question": "q", "options": ["a", "b"], "deadline": "2020-01-01T00:00:00Z"},
    )
    assert alice.get(NEEDS).json()[0]["overdue"] is True


def test_only_boards_you_can_read_are_listed(login_as):
    alice = login_as(*ALICE)
    board = alice.get(BOARDS).json()[0]["id"]
    _flag(alice, board, "private", attention_note="x")
    bob = login_as(*BOB)
    assert bob.get(NEEDS).json() == []


def test_a_token_board_allow_list_narrows_the_list(login_as, client):
    alice = login_as(*ALICE)
    first = alice.get(BOARDS).json()[0]["id"]
    second = alice.post(BOARDS, json={"name": "Second"}).json()["id"]
    _flag(alice, first, "on first", attention_note="x")
    _flag(alice, second, "on second", attention_note="x")

    # A device-flow style board-scoped token: create via the API's allow-list route.
    from sqlalchemy import text

    from app.db import engine
    from app.tokens import generate_token

    raw, prefix, token_hash = generate_token()
    alice_id = alice.get("/users/me").json()["id"]
    with engine.begin() as conn:
        pat_id = conn.execute(
            text(
                "INSERT INTO personal_access_token (user_id, name, token_hash, token_prefix) "
                "VALUES (:u, 't', :h, :p) RETURNING id"
            ),
            {"u": alice_id, "h": token_hash, "p": prefix},
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO personal_access_token_board (personal_access_token_id, board_id) "
                "VALUES (:t, :b)"
            ),
            {"t": pat_id, "b": second},
        )
    rows = client.get(NEEDS, headers={"Authorization": f"Bearer {raw}"}).json()
    assert [r["title"] for r in rows] == ["on second"]


def test_requires_auth(client):
    assert client.get(NEEDS).status_code == 401
