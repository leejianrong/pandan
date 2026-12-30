"""Board folders (PAN-299). App imports live inside test bodies."""
from __future__ import annotations

BOARDS = "/api/v1/boards"


def test_a_new_board_is_in_no_folder(logged_in_client):
    assert logged_in_client.post(BOARDS, json={"name": "Loose"}).json()["folder"] is None


def test_folder_round_trips_and_clears(logged_in_client):
    board = logged_in_client.post(BOARDS, json={"name": "Filed", "folder": "  Work "}).json()
    assert board["folder"] == "Work"
    r = logged_in_client.patch(f"{BOARDS}/{board['id']}", json={"name": "Renamed"})
    assert r.json()["folder"] == "Work"
    r = logged_in_client.patch(f"{BOARDS}/{board['id']}", json={"folder": "Home"})
    assert r.json()["folder"] == "Home"
    for clear in (None, "   "):
        logged_in_client.patch(f"{BOARDS}/{board['id']}", json={"folder": "Home"})
        r = logged_in_client.patch(f"{BOARDS}/{board['id']}", json={"folder": clear})
        assert r.status_code == 200 and r.json()["folder"] is None


def test_folder_reaches_the_summary(logged_in_client):
    board = logged_in_client.post(BOARDS, json={"name": "InSummary", "folder": "Work"}).json()
    rows = logged_in_client.get(f"{BOARDS}/summary").json()
    assert [r["folder"] for r in rows if r["id"] == board["id"]] == ["Work"]


def test_bad_folders_are_422(logged_in_client):
    board = logged_in_client.post(BOARDS, json={"name": "Bad"}).json()
    for body in ({"folder": "x" * 61}, {"folder": "a\nb"}):
        assert logged_in_client.post(BOARDS, json={"name": "n", **body}).status_code == 422, body
        assert logged_in_client.patch(f"{BOARDS}/{board['id']}", json=body).status_code == 422, body
