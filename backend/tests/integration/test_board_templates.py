"""Board templates choose a board's starting columns (PAN-255, ADR 0029)."""
from __future__ import annotations

BOARDS = "/api/v1/boards"
CARDS = "/api/v1/cards"


def _keys(client, board):
    return [(c["key"], c["category"]) for c in client.get(f"{BOARDS}/{board}/columns").json()]


def test_default_template_is_todays_three(logged_in_client):
    board = logged_in_client.post(BOARDS, json={"name": "D"}).json()["id"]
    assert _keys(logged_in_client, board) == [
        ("todo", "todo"), ("in_progress", "active"), ("done", "done"),
    ]


def test_scrum_and_agentic_templates(logged_in_client):
    scrum = logged_in_client.post(BOARDS, json={"name": "S", "template": "scrum"}).json()["id"]
    assert [k for k, _ in _keys(logged_in_client, scrum)] == [
        "backlog", "todo", "in_progress", "in_review", "done",
    ]
    agentic = logged_in_client.post(
        BOARDS, json={"name": "A", "template": "agentic"}
    ).json()["id"]
    assert _keys(logged_in_client, agentic) == [
        ("backlog", "todo"), ("refining", "todo"), ("ready", "todo"),
        ("in_progress", "active"), ("verification", "active"), ("done", "done"),
    ]


def test_an_unknown_template_is_a_422(logged_in_client):
    r = logged_in_client.post(BOARDS, json={"name": "X", "template": "kanbanish"})
    assert r.status_code == 422


def test_a_card_with_no_column_lands_in_the_first_todo_column(logged_in_client):
    agentic = logged_in_client.post(
        BOARDS, json={"name": "A", "template": "agentic"}
    ).json()["id"]
    card = logged_in_client.post(CARDS, json={"title": "c", "board_id": agentic}).json()
    assert card["column"] == "backlog"
    default = logged_in_client.post(BOARDS, json={"name": "D"}).json()["id"]
    card = logged_in_client.post(CARDS, json={"title": "c", "board_id": default}).json()
    assert card["column"] == "todo"
