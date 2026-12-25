"""Moves and creates validate against the board's own columns; WIP limits (PAN-252)."""
from __future__ import annotations

BOARDS = "/api/v1/boards"
CARDS = "/api/v1/cards"


def _setup(client):
    board = client.post(BOARDS, json={"name": "Flow"}).json()["id"]
    client.post(
        f"{BOARDS}/{board}/columns", json={"name": "Review", "category": "active", "key": "review"}
    )
    return board


def _card(client, board, column="todo"):
    return client.post(CARDS, json={"title": "c", "board_id": board, "column": column}).json()


def test_a_card_can_move_to_a_custom_column(logged_in_client):
    board = _setup(logged_in_client)
    card = _card(logged_in_client, board)
    r = logged_in_client.post(f"{CARDS}/{card['id']}/move", json={"column": "review"})
    assert r.status_code == 200 and r.json()["column"] == "review"
    created = logged_in_client.post(
        CARDS, json={"title": "n", "board_id": board, "column": "review"}
    )
    assert created.status_code == 201


def test_a_column_of_another_board_or_an_archived_one_is_a_422(logged_in_client):
    board = _setup(logged_in_client)
    other = logged_in_client.post(BOARDS, json={"name": "Other"}).json()["id"]
    card = _card(logged_in_client, other)
    r = logged_in_client.post(f"{CARDS}/{card['id']}/move", json={"column": "review"})
    assert r.status_code == 422 and "not a column of this board" in r.text
    assert logged_in_client.post(
        CARDS, json={"title": "n", "board_id": other, "column": "review"}
    ).status_code == 422
    logged_in_client.delete(f"{BOARDS}/{board}/columns/review")
    mine = _card(logged_in_client, board)
    assert logged_in_client.post(
        f"{CARDS}/{mine['id']}/move", json={"column": "review"}
    ).status_code == 422


def test_a_soft_wip_limit_warns_in_a_header_and_a_strict_one_refuses(logged_in_client):
    board = _setup(logged_in_client)
    logged_in_client.patch(f"{BOARDS}/{board}/columns/review", json={"wip_limit": 1})
    a, b = _card(logged_in_client, board), _card(logged_in_client, board)
    r = logged_in_client.post(f"{CARDS}/{a['id']}/move", json={"column": "review"})
    assert r.status_code == 200 and "x-wip-exceeded" not in r.headers
    r = logged_in_client.post(f"{CARDS}/{b['id']}/move", json={"column": "review"})
    assert r.status_code == 200 and r.headers["x-wip-exceeded"] == "review 2/1"
    logged_in_client.patch(f"{BOARDS}/{board}/columns/review", json={"wip_strict": True})
    c = _card(logged_in_client, board)
    r = logged_in_client.post(f"{CARDS}/{c['id']}/move", json={"column": "review"})
    assert r.status_code == 409
    assert logged_in_client.get(f"{CARDS}/{c['id']}").json()["column"] == "todo"
    # Reordering inside the full column is not an entry.
    r = logged_in_client.post(f"{CARDS}/{a['id']}/move", json={"column": "review", "position": 0})
    assert r.status_code == 200
