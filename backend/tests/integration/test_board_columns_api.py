"""Board column API (PAN-251, ADR 0029). App imports live inside test bodies."""
from __future__ import annotations

BOARDS = "/api/v1/boards"


def _board(client, name="Cols"):
    return client.post(BOARDS, json={"name": name}).json()["id"]


def _url(board, suffix=""):
    return f"{BOARDS}/{board}/columns{suffix}"


def test_list_returns_the_defaults_in_order_with_counts(logged_in_client):
    board = _board(logged_in_client)
    logged_in_client.post("/api/v1/cards", json={"title": "a", "board_id": board})
    rows = logged_in_client.get(_url(board)).json()
    assert [(r["key"], r["category"]) for r in rows] == [
        ("todo", "todo"), ("in_progress", "active"), ("done", "done"),
    ]
    assert [r["card_count"] for r in rows] == [1, 0, 0]


def test_create_derives_a_key_and_appends(logged_in_client):
    board = _board(logged_in_client)
    r = logged_in_client.post(_url(board), json={"name": "In Review!", "category": "active"})
    assert r.status_code == 201, r.text
    assert r.json()["key"] == "in_review" and r.json()["position"] == 3
    again = logged_in_client.post(_url(board), json={"name": " in REVIEW! ", "category": "active"})
    assert again.status_code == 422  # names are unique ignoring case


def test_limits_and_required_categories(logged_in_client):
    board = _board(logged_in_client)
    for i in range(9):
        assert logged_in_client.post(
            _url(board), json={"name": f"Extra {i}", "category": "active"}
        ).status_code == 201
    over = logged_in_client.post(_url(board), json={"name": "Over", "category": "active"})
    assert over.status_code == 422
    # Cannot recategorise the only done column away, nor delete it.
    r = logged_in_client.patch(_url(board, "/done"), json={"category": "active"})
    assert r.status_code == 422
    assert logged_in_client.delete(_url(board, "/done")).status_code == 422


def test_rename_keeps_the_key_and_reorder_works(logged_in_client):
    board = _board(logged_in_client)
    r = logged_in_client.patch(
        _url(board, "/in_progress"), json={"name": "Doing", "position": 0, "wip_limit": 3}
    )
    assert r.status_code == 200 and r.json()["key"] == "in_progress" and r.json()["wip_limit"] == 3
    keys = [c["key"] for c in logged_in_client.get(_url(board)).json()]
    assert keys == ["in_progress", "todo", "done"]
    r = logged_in_client.patch(
        _url(board, "/in_progress"), json={"wip_limit": None, "color": "sky"}
    )
    assert r.json()["wip_limit"] is None and r.json()["color"] == "sky"
    assert logged_in_client.patch(_url(board, "/todo"), json={"name": None}).status_code == 422
    assert logged_in_client.patch(_url(board, "/nope"), json={"name": "x"}).status_code == 404


def test_delete_non_empty_needs_a_target_and_moves_cards(logged_in_client):
    board = _board(logged_in_client)
    logged_in_client.post(_url(board), json={"name": "Review", "category": "active"})
    card = logged_in_client.post(
        "/api/v1/cards", json={"title": "c", "board_id": board}
    ).json()
    logged_in_client.post(f"/api/v1/cards/{card['id']}/move", json={"column": "in_progress"})
    r = logged_in_client.delete(_url(board, "/in_progress"))
    assert r.status_code == 422
    r = logged_in_client.delete(_url(board, "/in_progress") + "?move_to=in_progress")
    assert r.status_code == 422
    r = logged_in_client.delete(_url(board, "/in_progress") + "?move_to=todo")
    assert r.status_code == 200 and r.json()["moved"] == 1
    assert logged_in_client.get(f"/api/v1/cards/{card['id']}").json()["column"] == "todo"
    live = [c["key"] for c in logged_in_client.get(_url(board)).json()]
    assert "in_progress" not in live
    archived = [c["key"] for c in logged_in_client.get(_url(board) + "?archived=true").json()]
    assert "in_progress" in archived
    # A key is never reused.
    r = logged_in_client.post(
        _url(board), json={"name": "x", "key": "in_progress", "category": "active"}
    )
    assert r.status_code == 422


def test_put_replaces_the_set(logged_in_client):
    board = _board(logged_in_client)
    body = [
        {"key": "todo", "name": "Backlog", "category": "todo"},
        {"name": "Ready", "category": "todo"},
        {"key": "done", "name": "Done", "category": "done"},
    ]
    r = logged_in_client.put(_url(board), json=body)
    assert r.status_code == 200, r.text
    assert [(c["key"], c["name"]) for c in r.json()] == [
        ("todo", "Backlog"), ("ready", "Ready"), ("done", "Done"),
    ]
    # in_progress was empty, so it is archived; a bad set is rejected whole.
    assert logged_in_client.put(_url(board), json=body[:1]).status_code == 422
    assert logged_in_client.put(
        _url(board), json=[body[0], {"key": "ghost", "name": "G", "category": "done"}]
    ).status_code == 422


def test_put_refuses_to_drop_a_column_with_cards(logged_in_client):
    board = _board(logged_in_client)
    logged_in_client.post("/api/v1/cards", json={"title": "c", "board_id": board})
    body = [
        {"key": "in_progress", "name": "Doing", "category": "todo"},
        {"key": "done", "name": "Done", "category": "done"},
    ]
    assert logged_in_client.put(_url(board), json=body).status_code == 422


def test_a_non_member_cannot_touch_columns(login_as):
    owner = login_as("owner@example.com", "gh-1")
    board = _board(owner)
    other = login_as("other@example.com", "gh-2")
    assert other.get(_url(board)).status_code == 403
    assert other.post(_url(board), json={"name": "x", "category": "active"}).status_code == 403
