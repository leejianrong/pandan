"""Board tile styling: logo and background (PAN-232). App imports live inside test bodies."""
from __future__ import annotations

BOARDS = "/api/v1/boards"


def test_a_new_board_is_unstyled(logged_in_client):
    board = logged_in_client.post(BOARDS, json={"name": "Plain"}).json()
    assert board["logo"] is None and board["background"] is None


def test_style_round_trips_on_create_and_update(logged_in_client):
    board = logged_in_client.post(
        BOARDS, json={"name": "Styled", "logo": "🧪", "background": "sky"}
    ).json()
    assert (board["logo"], board["background"]) == ("🧪", "sky")
    r = logged_in_client.patch(
        f"{BOARDS}/{board['id']}",
        json={"logo": "https://example.com/l.png", "background": "fuchsia"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["logo"] == "https://example.com/l.png"
    # Omitting a field leaves it alone; an explicit null clears it.
    r = logged_in_client.patch(f"{BOARDS}/{board['id']}", json={"name": "Renamed"})
    assert r.json()["background"] == "fuchsia"
    r = logged_in_client.patch(f"{BOARDS}/{board['id']}", json={"logo": None})
    assert r.json()["logo"] is None and r.json()["background"] == "fuchsia"


def test_a_multi_codepoint_emoji_is_one_logo(logged_in_client):
    r = logged_in_client.post(BOARDS, json={"name": "Flag", "logo": "🇺🇸"})
    assert r.status_code == 201, r.text


def test_bad_values_are_422(logged_in_client):
    board = logged_in_client.post(BOARDS, json={"name": "Bad"}).json()
    for body in (
        {"logo": "ab"},
        {"logo": "javascript:alert(1)"},
        {"logo": "http://x.com/a b.png"},
        {"logo": "x" * 501},
        {"background": "banana"},
        {"background": "#0ea5e9"},
    ):
        assert logged_in_client.post(BOARDS, json={"name": "n", **body}).status_code == 422, body
        r = logged_in_client.patch(f"{BOARDS}/{board['id']}", json=body)
        assert r.status_code == 422, body


def test_project_links_round_trip_clear_and_validate(logged_in_client):
    """PAN-264: links to the project in Cuttlefish and Kaya."""
    board = logged_in_client.post(
        BOARDS, json={"name": "Linked", "cuttlefish_url": "https://cf.example/p/1"}
    ).json()
    assert board["cuttlefish_url"] == "https://cf.example/p/1" and board["kaya_url"] is None
    r = logged_in_client.patch(f"{BOARDS}/{board['id']}", json={"kaya_url": "https://kaya.example/w/2"})
    assert r.status_code == 200 and r.json()["kaya_url"] == "https://kaya.example/w/2"
    assert r.json()["cuttlefish_url"] == "https://cf.example/p/1"
    r = logged_in_client.patch(f"{BOARDS}/{board['id']}", json={"cuttlefish_url": None})
    assert r.json()["cuttlefish_url"] is None and r.json()["kaya_url"] is not None
    summary = {b["id"]: b for b in logged_in_client.get(f"{BOARDS}/summary").json()}
    assert summary[board["id"]]["kaya_url"] == "https://kaya.example/w/2"
    for bad in ("javascript:alert(1)", "not a url", "https://a b"):
        r = logged_in_client.patch(f"{BOARDS}/{board['id']}", json={"kaya_url": bad})
        assert r.status_code == 422, bad


def test_board_summary_carries_the_tile(logged_in_client):
    """PAN-294: Home and the sidebar draw each project's tile from the summary read."""
    board = logged_in_client.post(
        "/api/v1/boards", json={"name": "Styled", "logo": "🌿", "background": "sky"}
    ).json()["id"]
    rows = logged_in_client.get("/api/v1/boards/summary").json()
    mine = next(r for r in rows if r["id"] == board)
    assert mine["logo"] == "🌿" and mine["background"] == "sky"
