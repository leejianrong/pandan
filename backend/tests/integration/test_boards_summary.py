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


# --- health signals (PAN-261) -----------------------------------------------


def _codes(c, board_id, query=""):
    rows = c.get(f"{SUMMARY}{query}").json()
    return {s["code"]: s["reason"] for s in next(r for r in rows if r["id"] == board_id)["signals"]}


def _age_activity(board_id, days):
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import update

    from app.db import SessionLocal
    from app.models import Activity

    with SessionLocal() as db:
        db.execute(
            update(Activity)
            .where(Activity.board_id == board_id)
            .values(ts=datetime.now(timezone.utc) - timedelta(days=days))
        )
        db.commit()


def test_a_healthy_board_has_no_signals(login_as):
    alice = login_as(*ALICE)
    board = alice.post(BOARDS, json={"name": "Fine"}).json()["id"]
    _card(alice, board, "x")
    assert _codes(alice, board) == {}


def test_stale_flags_a_quiet_active_board_but_not_a_paused_one(login_as):
    alice = login_as(*ALICE)
    active = alice.post(BOARDS, json={"name": "Quiet"}).json()["id"]
    paused = alice.post(BOARDS, json={"name": "Napping", "lifecycle": "paused"}).json()["id"]
    for b in (active, paused):
        _card(alice, b, "x")
        _age_activity(b, 30)
    assert "14" in _codes(alice, active)["stale"]
    assert "stale" not in _codes(alice, paused)
    # The threshold is the caller's to move.
    assert "stale" not in _codes(alice, active, "?stale_days=60")


def test_over_wip_uses_the_limit_you_pass(login_as):
    alice = login_as(*ALICE)
    board = alice.post(BOARDS, json={"name": "Busy"}).json()["id"]
    for i in range(3):
        c = _card(alice, board, f"c{i}")
        alice.post(f"{CARDS}/{c['id']}/move", json={"column": "in_progress"})
    assert "over_wip" not in _codes(alice, board)
    assert "3 in progress (limit 2)" == _codes(alice, board, "?wip_limit=2")["over_wip"]


def test_blocked_too_long_and_ci_failing(login_as):
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import select, update

    alice = login_as(*ALICE)
    board = alice.post(BOARDS, json={"name": "Stuck"}).json()["id"]
    blocker = _card(alice, board, "blocker")
    blocked = _card(alice, board, "blocked")
    alice.post(f"{CARDS}/{blocked['id']}/dependencies", json={"blocker_id": blocker["id"]})
    assert "blocked_too_long" not in _codes(alice, board)

    from app.db import SessionLocal
    from app.models import Board, CardDependency, Notification

    with SessionLocal() as db:
        db.execute(
            update(CardDependency).values(
                created_at=datetime.now(timezone.utc) - timedelta(days=10)
            )
        )
        owner_id = db.scalar(select(Board.owner_id).where(Board.id == board))
        db.add(Notification(user_id=owner_id, board_id=board, kind="ci_failed", body="red"))
        db.commit()
    codes = _codes(alice, board)
    assert codes["blocked_too_long"] == "blocked for 10 days (limit 7)"
    assert codes["ci_failing"] == "CI failed in the last 3 days"
    assert "blocked_too_long" not in _codes(alice, board, "?blocked_days=30")
