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
