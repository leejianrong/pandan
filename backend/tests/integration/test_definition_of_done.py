"""Board Definition of Done (PAN-269)."""
from __future__ import annotations

BOARDS = "/api/v1/boards"
CARDS = "/api/v1/cards"


def _setup(c, strict=True, items=("tests pass", "docs updated")):
    board = c.post(BOARDS, json={"name": "B"}).json()["id"]
    r = c.patch(
        f"{BOARDS}/{board}",
        json={"definition_of_done": [{"text": t} for t in items], "dod_strict": strict},
    )
    assert r.status_code == 200, r.text
    card = c.post(CARDS, json={"title": "t", "board_id": board}).json()
    return board, r.json(), card


def test_the_checklist_shows_on_every_card_unchecked(logged_in_client):
    c = logged_in_client
    _, board, card = _setup(c)
    assert [i["text"] for i in board["definition_of_done"]] == ["tests pass", "docs updated"]
    assert board["dod_strict"] is True
    got = c.get(f"{CARDS}/{card['id']}").json()
    assert [(i["text"], i["checked"]) for i in got["dod"]] == [
        ("tests pass", False),
        ("docs updated", False),
    ]


def test_strict_refuses_a_move_to_done_until_every_item_is_checked(logged_in_client):
    c = logged_in_client
    _, board, card = _setup(c)
    a, b = board["definition_of_done"]
    r = c.post(f"{CARDS}/{card['id']}/move", json={"column": "done"})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "dod_unchecked"
    assert r.json()["detail"]["unchecked"] == ["tests pass", "docs updated"]
    # Other moves are unaffected.
    assert c.post(f"{CARDS}/{card['id']}/move", json={"column": "in_progress"}).status_code == 200

    c.post(f"{CARDS}/{card['id']}/dod/{a['id']}", json={"checked": True})
    r = c.post(f"{CARDS}/{card['id']}/move", json={"column": "done"})
    assert r.status_code == 422 and r.json()["detail"]["unchecked"] == ["docs updated"]

    r = c.post(f"{CARDS}/{card['id']}/dod/{b['id']}", json={"checked": True})
    assert [i["checked"] for i in r.json()["dod"]] == [True, True]
    assert c.post(f"{CARDS}/{card['id']}/move", json={"column": "done"}).status_code == 200


def test_a_non_strict_checklist_never_blocks(logged_in_client):
    c = logged_in_client
    _, _, card = _setup(c, strict=False)
    assert c.post(f"{CARDS}/{card['id']}/move", json={"column": "done"}).status_code == 200


def test_unchecking_works_and_unknown_items_are_404(logged_in_client):
    c = logged_in_client
    _, board, card = _setup(c)
    item = board["definition_of_done"][0]["id"]
    c.post(f"{CARDS}/{card['id']}/dod/{item}", json={"checked": True})
    r = c.post(f"{CARDS}/{card['id']}/dod/{item}", json={"checked": False})
    assert r.json()["dod"][0]["checked"] is False
    assert c.post(f"{CARDS}/{card['id']}/dod/999", json={"checked": True}).status_code == 404


def test_editing_the_list_keeps_checks_by_id_and_rejects_unknown_ids(logged_in_client):
    c = logged_in_client
    board_id, board, card = _setup(c)
    a, b = board["definition_of_done"]
    c.post(f"{CARDS}/{card['id']}/dod/{a['id']}", json={"checked": True})
    r = c.patch(
        f"{BOARDS}/{board_id}",
        json={"definition_of_done": [
            {"id": b["id"], "text": "docs updated (renamed)"},
            {"id": a["id"], "text": "tests pass"},
            {"text": "reviewed"},
        ]},
    )
    assert r.status_code == 200, r.text
    got = c.get(f"{CARDS}/{card['id']}").json()["dod"]
    assert [(i["text"], i["checked"]) for i in got] == [
        ("docs updated (renamed)", False),
        ("tests pass", True),
        ("reviewed", False),
    ]
    bad = c.patch(f"{BOARDS}/{board_id}", json={"definition_of_done": [{"id": 99, "text": "x"}]})
    assert bad.status_code == 422
    assert c.patch(f"{BOARDS}/{board_id}", json={"definition_of_done": None}).status_code == 422
    cleared = c.patch(f"{BOARDS}/{board_id}", json={"definition_of_done": []}).json()
    assert cleared["definition_of_done"] == []
    assert c.get(f"{CARDS}/{card['id']}").json()["dod"] == []


def test_a_removed_item_no_longer_blocks(logged_in_client):
    c = logged_in_client
    board_id, board, card = _setup(c, items=("only",))
    assert c.post(f"{CARDS}/{card['id']}/move", json={"column": "done"}).status_code == 422
    c.patch(f"{BOARDS}/{board_id}", json={"definition_of_done": []})
    assert c.post(f"{CARDS}/{card['id']}/move", json={"column": "done"}).status_code == 200


def test_dod_checked_can_be_set_through_a_card_patch(logged_in_client):
    c = logged_in_client
    _, board, card = _setup(c)
    ids = [i["id"] for i in board["definition_of_done"]]
    r = c.patch(f"{CARDS}/{card['id']}", json={"dod_checked": ids})
    assert r.status_code == 200 and all(i["checked"] for i in r.json()["dod"])
    assert c.post(f"{CARDS}/{card['id']}/move", json={"column": "done"}).status_code == 200
    assert c.patch(f"{CARDS}/{card['id']}", json={"dod_checked": [99]}).status_code == 422
    assert c.patch(f"{CARDS}/{card['id']}", json={"dod_checked": None}).status_code == 422
    cleared = c.patch(f"{CARDS}/{card['id']}", json={"dod_checked": []}).json()
    assert not any(i["checked"] for i in cleared["dod"])
