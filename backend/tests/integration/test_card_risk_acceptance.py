"""Risk tier and acceptance criteria on a card (PAN-265, PAN-266)."""
from __future__ import annotations

BOARDS = "/api/v1/boards"
CARDS = "/api/v1/cards"


def _board(c, **fields):
    r = c.post(BOARDS, json={"name": "B", **fields})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _card(c, board_id, **fields):
    r = c.post(CARDS, json={"title": "t", "board_id": board_id, **fields})
    assert r.status_code == 201, r.text
    return r.json()


# --- risk (PAN-266) ----------------------------------------------------------


def test_a_new_card_takes_its_boards_default_risk(logged_in_client):
    c = logged_in_client
    plain = _board(c)
    careful = _board(c, default_risk="high")
    assert _card(c, plain)["risk"] == "normal"
    assert _card(c, careful)["risk"] == "high"
    assert _card(c, careful, risk="low")["risk"] == "low"  # explicit wins


def test_risk_is_settable_filterable_and_never_null(logged_in_client):
    c = logged_in_client
    board = _board(c)
    a, b = _card(c, board), _card(c, board)
    assert c.patch(f"{CARDS}/{a['id']}", json={"risk": "high"}).json()["risk"] == "high"
    got = c.get(CARDS, params={"board_id": board, "risk": "high"}).json()
    assert [x["id"] for x in got] == [a["id"]]
    assert c.patch(f"{CARDS}/{b['id']}", json={"risk": "extreme"}).status_code == 422
    assert c.patch(f"{CARDS}/{b['id']}", json={"risk": None}).status_code == 422
    # an update that omits it leaves it alone
    c.patch(f"{CARDS}/{a['id']}", json={"title": "renamed"})
    assert c.get(f"{CARDS}/{a['id']}").json()["risk"] == "high"


def test_board_default_risk_is_settable_and_validated(logged_in_client):
    c = logged_in_client
    board = _board(c)
    r = c.patch(f"{BOARDS}/{board}", json={"default_risk": "low"})
    assert r.status_code == 200 and r.json()["default_risk"] == "low"
    assert c.patch(f"{BOARDS}/{board}", json={"default_risk": "x"}).status_code == 422
    assert c.patch(f"{BOARDS}/{board}", json={"default_risk": None}).status_code == 422


# --- acceptance criteria (PAN-265) ------------------------------------------


def test_criteria_are_stored_in_order_with_ids_and_a_progress_count(logged_in_client):
    c = logged_in_client
    card = _card(
        c,
        _board(c),
        acceptance=[{"text": "works"}, {"text": "documented", "status": "pass"}],
    )
    assert [(i["text"], i["status"]) for i in card["acceptance"]] == [
        ("works", "untested"),
        ("documented", "pass"),
    ]
    assert len({i["id"] for i in card["acceptance"]}) == 2
    assert card["acceptance_progress"] == {"total": 2, "passed": 1, "failed": 0}
    assert _card(c, _board(c))["acceptance_progress"] is None


def test_a_reviewer_marks_one_item_without_touching_the_rest(logged_in_client):
    c = logged_in_client
    card = _card(c, _board(c), acceptance=[{"text": "a"}, {"text": "b"}])
    first, second = card["acceptance"]
    r = c.post(f"{CARDS}/{card['id']}/acceptance/{second['id']}", json={"status": "fail"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert [i["status"] for i in body["acceptance"]] == ["untested", "fail"]
    assert body["acceptance_progress"] == {"total": 2, "passed": 0, "failed": 1}
    mark = f"{CARDS}/{card['id']}/acceptance"
    assert c.post(f"{mark}/999", json={"status": "pass"}).status_code == 404
    assert c.post(f"{mark}/{first['id']}", json={"status": "maybe"}).status_code == 422


def test_replacing_the_list_keeps_marks_by_id_and_rejects_unknown_ids(logged_in_client):
    c = logged_in_client
    card = _card(c, _board(c), acceptance=[{"text": "a"}, {"text": "b"}])
    a, b = card["acceptance"]
    c.post(f"{CARDS}/{card['id']}/acceptance/{a['id']}", json={"status": "pass"})
    # reorder, keep b, drop nothing, add one — a's mark survives because its id is echoed
    r = c.patch(
        f"{CARDS}/{card['id']}",
        json={
            "acceptance": [
                {"id": b["id"], "text": "b"},
                {"id": a["id"], "text": "a", "status": "pass"},
                {"text": "new"},
            ]
        },
    )
    assert r.status_code == 200, r.text
    items = r.json()["acceptance"]
    assert [i["text"] for i in items] == ["b", "a", "new"]
    assert items[2]["id"] > max(a["id"], b["id"])  # never reuses an id
    bad = c.patch(f"{CARDS}/{card['id']}", json={"acceptance": [{"id": 999, "text": "x"}]})
    assert bad.status_code == 422
    # [] clears; null is rejected
    assert c.patch(f"{CARDS}/{card['id']}", json={"acceptance": []}).json()["acceptance"] == []
    assert c.patch(f"{CARDS}/{card['id']}", json={"acceptance": None}).status_code == 422


def test_blank_and_oversized_criteria_are_a_422(logged_in_client):
    c = logged_in_client
    board = _board(c)
    for bad in ([{"text": "   "}], [{"text": "x" * 501}], [{"text": "x"}] * 51):
        r = c.post(CARDS, json={"title": "t", "board_id": board, "acceptance": bad})
        assert r.status_code == 422, bad
