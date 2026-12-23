"""GET /api/v1/boards/summary — the portfolio's one call (PAN-258)."""
from __future__ import annotations

BOARDS = "/api/v1/boards"
CARDS = "/api/v1/cards"
SUMMARY = f"{BOARDS}/summary"

ALICE = ("alice@example.com", "gh-alice")
BOB = ("bob@example.com", "gh-bob")


def _card(c, board_id, title, **fields):
    r = c.post(CARDS, json={"title": title, "board_id": board_id, **fields})
    assert r.status_code == 201, r.text
    return r.json()


def _row(c, board_id):
    return next(r for r in c.get(SUMMARY).json() if r["id"] == board_id)


def test_counts_by_column_and_an_untouched_board_is_all_zero(login_as):
    alice = login_as(*ALICE)
    empty = alice.post(BOARDS, json={"name": "Empty"}).json()["id"]
    busy = alice.post(BOARDS, json={"name": "Busy"}).json()["id"]
    _card(alice, busy, "a")
    _card(alice, busy, "b")
    c = _card(alice, busy, "c")
    alice.post(f"{CARDS}/{c['id']}/move", json={"column": "in_progress"})
    gone = _card(alice, busy, "trashed")
    alice.delete(f"{CARDS}/{gone['id']}")

    assert _row(alice, empty)["counts"] == {"todo": 0, "in_progress": 0, "done": 0}
    row = _row(alice, busy)
    assert row["counts"] == {"todo": 2, "in_progress": 1, "done": 0}  # trashed not counted
    assert row["lifecycle"] == "active" and row["key"]
    assert row["oldest_in_progress_seconds"] is not None
    assert _row(alice, empty)["oldest_in_progress_seconds"] is None


def test_needs_human_overdue_and_blocked_tallies(login_as):
    alice = login_as(*ALICE)
    board = alice.post(BOARDS, json={"name": "Signals"}).json()["id"]
    plain = _card(alice, board, "flagged")
    alice.post(f"{CARDS}/{plain['id']}/needs-human", json={"attention_note": "x"})
    late = _card(alice, board, "late decision")
    alice.post(
        f"{CARDS}/{late['id']}/needs-human",
        json={
            "decision": {
                "question": "q",
                "options": ["a", "b"],
                "deadline": "2020-01-01T00:00:00Z",
            }
        },
    )
    blocker = _card(alice, board, "blocker")
    blocked = _card(alice, board, "blocked")
    r = alice.post(
        f"{CARDS}/{blocked['id']}/dependencies", json={"blocker_id": blocker["id"]}
    )
    assert r.status_code == 201, r.text

    row = _row(alice, board)
    assert (row["needs_human"], row["overdue_decisions"], row["blocked"]) == (2, 1, 1)

    # Finishing the blocker un-blocks the card.
    alice.post(f"{CARDS}/{blocker['id']}/move", json={"column": "done"})
    assert _row(alice, board)["blocked"] == 0


def test_last_activity_and_current_cycle(login_as):
    from datetime import datetime, timedelta, timezone

    alice = login_as(*ALICE)
    board = alice.post(BOARDS, json={"name": "Sprints"}).json()["id"]
    _card(alice, board, "x")
    now = datetime.now(timezone.utc)
    alice.post(
        f"{BOARDS}/{board}/cycles",
        json={
            "name": "Past",
            "starts_on": (now - timedelta(days=20)).isoformat(),
            "ends_on": (now - timedelta(days=6)).isoformat(),
        },
    )
    alice.post(
        f"{BOARDS}/{board}/cycles",
        json={
            "name": "Now",
            "starts_on": (now - timedelta(days=2)).isoformat(),
            "ends_on": (now + timedelta(days=12)).isoformat(),
        },
    )
    row = _row(alice, board)
    assert row["last_activity_at"] is not None
    assert row["current_cycle"]["name"] == "Now"


def test_lifecycle_filter_and_visibility_scope(login_as):
    alice = login_as(*ALICE)
    live = alice.post(BOARDS, json={"name": "Live"}).json()["id"]
    old = alice.post(BOARDS, json={"name": "Old", "lifecycle": "archived"}).json()["id"]
    got = {r["id"] for r in alice.get(f"{SUMMARY}?lifecycle=archived").json()}
    assert got == {old}
    assert live in {r["id"] for r in alice.get(SUMMARY).json()}

    bob = login_as(*BOB)
    assert {live, old}.isdisjoint({r["id"] for r in bob.get(SUMMARY).json()})


def test_query_count_does_not_grow_with_the_number_of_boards(login_as):
    """The 100-board promise: a fixed handful of statements, not one set per board."""
    from sqlalchemy import event

    from app.db import engine

    alice = login_as(*ALICE)

    def statements() -> int:
        seen = []
        def count(conn, cursor, statement, *a):
            seen.append(statement)
        event.listen(engine, "before_cursor_execute", count)
        try:
            assert alice.get(SUMMARY).status_code == 200
        finally:
            event.remove(engine, "before_cursor_execute", count)
        return len(seen)

    for i in range(2):
        _card(alice, alice.post(BOARDS, json={"name": f"B{i}"}).json()["id"], "c")
    few = statements()
    for i in range(2, 12):
        _card(alice, alice.post(BOARDS, json={"name": f"B{i}"}).json()["id"], "c")
    assert statements() == few


def test_requires_auth(client):
    assert client.get(SUMMARY).status_code == 401
