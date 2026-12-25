"""Behaviour follows a column's category, not its name (PAN-256, ADR 0029)."""
from __future__ import annotations

BOARDS = "/api/v1/boards"
CARDS = "/api/v1/cards"

AGENTIC = [
    {"key": "todo", "name": "Backlog", "category": "todo"},
    {"name": "Ready", "category": "todo", "key": None},
    {"key": "in_progress", "name": "Doing", "category": "active"},
    {"name": "Verification", "category": "active", "key": None},
    {"key": "done", "name": "Shipped", "category": "done"},
]


def _board(client):
    board = client.post(BOARDS, json={"name": "Agentic"}).json()["id"]
    body = [{k: v for k, v in c.items() if v is not None} for c in AGENTIC]
    r = client.put(f"{BOARDS}/{board}/columns", json=body)
    assert r.status_code == 200, r.text
    return board, {c["name"]: c["key"] for c in r.json()}


def _card(client, board, column, **extra):
    r = client.post(CARDS, json={"title": "c", "board_id": board, "column": column, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def _move(client, card, column):
    r = client.post(f"{CARDS}/{card['id']}/move", json={"column": column})
    assert r.status_code == 200, r.text
    return r.json()


def test_metrics_count_by_category(logged_in_client):
    board, keys = _board(logged_in_client)
    a = _card(logged_in_client, board, keys["Backlog"], assignee="agent-a")
    b = _card(logged_in_client, board, keys["Backlog"], assignee="agent-a")
    for card in (a, b):
        _move(logged_in_client, card, keys["Ready"])  # todo -> todo: not a transition
        _move(logged_in_client, card, keys["Doing"])
    _move(logged_in_client, a, keys["Verification"])  # active -> active: not a transition
    _move(logged_in_client, a, keys["Shipped"])
    _move(logged_in_client, b, keys["Verification"])
    m = logged_in_client.get(f"{BOARDS}/{board}/metrics").json()
    assert m["throughput"] == 1
    assert m["cycle_time"]["count"] == 1
    assert m["aging_wip"]["count"] == 1  # b sits in Verification, an active column


def test_blockers_clear_when_the_blocker_reaches_a_done_column(logged_in_client):
    board, keys = _board(logged_in_client)
    blocker = _card(logged_in_client, board, keys["Backlog"])
    blocked = _card(logged_in_client, board, keys["Backlog"])
    r = logged_in_client.post(
        f"{CARDS}/{blocked['id']}/dependencies", json={"blocker_id": blocker["id"]}
    )
    assert r.status_code in (200, 201), r.text
    assert logged_in_client.get(f"{CARDS}/{blocked['id']}").json()["blocked"] is True
    _move(logged_in_client, blocker, keys["Verification"])  # active, still blocking
    assert logged_in_client.get(f"{CARDS}/{blocked['id']}").json()["blocked"] is True
    _move(logged_in_client, blocker, keys["Shipped"])
    assert logged_in_client.get(f"{CARDS}/{blocked['id']}").json()["blocked"] is False


def test_dispatch_takes_from_the_last_todo_column_into_the_first_active_one(logged_in_client):
    board, keys = _board(logged_in_client)
    _card(logged_in_client, board, keys["Backlog"])
    assert logged_in_client.post(f"{BOARDS}/{board}/dispatch", json={}).status_code == 204
    ready = _card(logged_in_client, board, keys["Ready"])
    r = logged_in_client.post(f"{BOARDS}/{board}/dispatch", json={})
    assert r.status_code == 200 and r.json()["id"] == ready["id"]
    assert r.json()["column"] == keys["Doing"]


def test_portfolio_counts_roll_up_by_category(logged_in_client):
    board, keys = _board(logged_in_client)
    _card(logged_in_client, board, keys["Backlog"])
    _card(logged_in_client, board, keys["Ready"])
    _card(logged_in_client, board, keys["Verification"])
    rows = {b["id"]: b for b in logged_in_client.get(f"{BOARDS}/summary").json()}
    assert rows[board]["counts"] == {"todo": 2, "in_progress": 1, "done": 0}


def test_the_definition_of_done_gate_follows_the_done_category(logged_in_client):
    board, keys = _board(logged_in_client)
    logged_in_client.patch(
        f"{BOARDS}/{board}",
        json={"definition_of_done": [{"text": "tested"}], "dod_strict": True},
    )
    card = _card(logged_in_client, board, keys["Doing"])
    r = logged_in_client.post(f"{CARDS}/{card['id']}/move", json={"column": keys["Shipped"]})
    assert r.status_code == 422
