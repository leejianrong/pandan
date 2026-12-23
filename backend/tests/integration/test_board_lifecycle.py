"""Board lifecycle state (PAN-257). App imports live inside test bodies."""
from __future__ import annotations

BOARDS = "/api/v1/boards"


def test_a_new_board_is_active_by_default(logged_in_client):
    board = logged_in_client.post(BOARDS, json={"name": "Fresh"}).json()
    assert board["lifecycle"] == "active"


def test_lifecycle_can_be_set_on_create_and_changed_on_update(logged_in_client):
    board = logged_in_client.post(
        BOARDS, json={"name": "Idea", "lifecycle": "incubating"}
    ).json()
    assert board["lifecycle"] == "incubating"
    r = logged_in_client.patch(f"{BOARDS}/{board['id']}", json={"lifecycle": "paused"})
    assert r.status_code == 200 and r.json()["lifecycle"] == "paused"
    # An update that omits it leaves it alone.
    r = logged_in_client.patch(f"{BOARDS}/{board['id']}", json={"name": "Idea 2"})
    assert r.json()["lifecycle"] == "paused"


def test_an_unknown_or_null_state_is_a_422(logged_in_client):
    assert (
        logged_in_client.post(BOARDS, json={"name": "x", "lifecycle": "dormant"}).status_code
        == 422
    )
    board = logged_in_client.post(BOARDS, json={"name": "y"}).json()
    for bad in ("dormant", None):
        r = logged_in_client.patch(f"{BOARDS}/{board['id']}", json={"lifecycle": bad})
        assert r.status_code == 422, bad


def test_list_filters_by_one_or_more_states(logged_in_client):
    a = logged_in_client.post(BOARDS, json={"name": "A"}).json()
    b = logged_in_client.post(BOARDS, json={"name": "B", "lifecycle": "paused"}).json()
    c = logged_in_client.post(BOARDS, json={"name": "C", "lifecycle": "archived"}).json()

    def ids(query: str) -> set[int]:
        return {x["id"] for x in logged_in_client.get(f"{BOARDS}{query}").json()}

    assert {a["id"], b["id"], c["id"]} <= ids("")
    assert ids("?lifecycle=paused") == {b["id"]}
    assert ids("?lifecycle=paused&lifecycle=archived") == {b["id"], c["id"]}
    assert a["id"] in ids("?lifecycle=active") and b["id"] not in ids("?lifecycle=active")
    assert logged_in_client.get(f"{BOARDS}?lifecycle=dormant").status_code == 422
