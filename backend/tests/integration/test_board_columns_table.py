"""Per-board columns storage (PAN-250, ADR 0029). App imports live inside test bodies."""
from __future__ import annotations

BOARDS = "/api/v1/boards"
DEFAULTS = [
    ("todo", "Todo", "todo"),
    ("in_progress", "In Progress", "active"),
    ("done", "Done", "done"),
]


def _columns(board_id: int):
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import BoardColumn

    with SessionLocal() as db:
        rows = db.scalars(
            select(BoardColumn)
            .where(BoardColumn.board_id == board_id)
            .order_by(BoardColumn.position)
        ).all()
        return [(r.key, r.name, r.category) for r in rows]


def test_a_new_board_gets_the_default_three_columns(logged_in_client):
    board = logged_in_client.post(BOARDS, json={"name": "Fresh"}).json()
    assert _columns(board["id"]) == DEFAULTS


def test_the_migration_seeded_the_default_board(logged_in_client):
    assert _columns(1) == DEFAULTS


def test_the_card_column_check_is_gone_so_the_app_owns_validation(logged_in_client):
    """Existing behaviour is unchanged: the API still refuses an unknown column."""
    board = logged_in_client.post(BOARDS, json={"name": "Cards"}).json()
    r = logged_in_client.post(
        "/api/v1/cards", json={"title": "x", "board_id": board["id"], "column": "nope"}
    )
    assert r.status_code == 422
