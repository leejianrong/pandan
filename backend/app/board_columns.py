"""Per-board columns (ADR 0029). PAN-250 stores them; later slices read and edit them."""
from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from .models import BOARD_TEMPLATES, BoardColumn, Card
from .schemas import MAX_BOARD_COLUMNS, MIN_BOARD_COLUMNS


def seed_default_columns(db: Session, board_id: int, template: str = "default") -> None:
    """Give a new board its columns from a template (the default three: the same keys cards
    have always used)."""
    for position, (key, name, category) in enumerate(BOARD_TEMPLATES[template]):
        db.add(
            BoardColumn(
                board_id=board_id, key=key, name=name, category=category, position=position
            )
        )


def _422(detail: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=detail)


def live_columns(db: Session, board_id: int) -> list[BoardColumn]:
    return list(
        db.scalars(
            select(BoardColumn)
            .where(BoardColumn.board_id == board_id, BoardColumn.archived_at.is_(None))
            .order_by(BoardColumn.position, BoardColumn.id)
        ).all()
    )


def all_keys(db: Session, board_id: int) -> set[str]:
    return set(db.scalars(select(BoardColumn.key).where(BoardColumn.board_id == board_id)).all())


def make_key(name: str, taken: set[str]) -> str:
    """A key from a name: lowercase letters, digits, underscores. Never reuses a taken one."""
    base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:28] or "column"
    if not base[0].isalpha():
        base = "c_" + base
    key, n = base, 2
    while key in taken:
        key, n = f"{base}_{n}", n + 1
    return key


def check_column_set(columns: list[tuple[str, str]]) -> None:
    """``columns`` is the live set as ``(name, category)``: 2 to 12, one todo, one done,
    names unique ignoring case (ADR 0029 §5)."""
    if not MIN_BOARD_COLUMNS <= len(columns) <= MAX_BOARD_COLUMNS:
        raise _422(f"a board needs {MIN_BOARD_COLUMNS} to {MAX_BOARD_COLUMNS} columns")
    categories = {category for _, category in columns}
    for needed in ("todo", "done"):
        if needed not in categories:
            raise _422(f"a board needs at least one column in the '{needed}' category")
    names = [name.lower() for name, _ in columns]
    if len(set(names)) != len(names):
        raise _422("column names must be unique on a board")


def card_counts(db: Session, board_id: int) -> dict[str, int]:
    rows = db.execute(
        select(Card.column, func.count())
        .where(Card.board_id == board_id, Card.deleted_at.is_(None))
        .group_by(Card.column)
    ).all()
    return {column: count for column, count in rows}


def now() -> datetime:
    return datetime.now(timezone.utc)


def require_live_column(db: Session, board_id: int, key: str) -> BoardColumn:
    """The live column ``key`` of this board, else a ``422`` (a card can only sit in a column
    of its own board, so a key from another board, an archived key or a typo all land here)."""
    column = db.scalar(
        select(BoardColumn).where(
            BoardColumn.board_id == board_id,
            BoardColumn.key == key,
            BoardColumn.archived_at.is_(None),
        )
    )
    if column is None:
        names = ", ".join(c.key for c in live_columns(db, board_id))
        raise _422(f"column {key!r} is not a column of this board; its columns are: {names}")
    return column


def check_wip(db: Session, board_id: int, key: str) -> str | None:
    """What a card entering ``key`` does to its WIP limit (ADR 0029 §7). Returns
    ``"<key> <count>/<limit>"`` when the entry would exceed a soft limit, raises ``409`` when
    the limit is strict, and returns ``None`` when there is room or no limit."""
    column = require_live_column(db, board_id, key)
    if column.wip_limit is None:
        return None
    count = db.scalar(
        select(func.count())
        .select_from(Card)
        .where(Card.board_id == board_id, Card.column == key, Card.deleted_at.is_(None))
    ) or 0
    if count + 1 <= column.wip_limit:
        return None
    if column.wip_strict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"column {column.name!r} is at its WIP limit ({count}/{column.wip_limit})",
        )
    return f"{key} {count + 1}/{column.wip_limit}"


# --- reading behaviour by category (ADR 0029 §2) -----------------------------------------


def column_in(card_cls, category: str):
    """SQL predicate: ``card_cls`` (``Card`` or an alias) sits in a column of ``category`` on
    its own board. Archived columns count, so a card left in one still reads right."""
    return exists().where(
        BoardColumn.board_id == card_cls.board_id,
        BoardColumn.key == card_cls.column,
        BoardColumn.category == category,
    )


def category_of(db: Session, board_id: int, key: str) -> str | None:
    return db.scalar(
        select(BoardColumn.category).where(BoardColumn.board_id == board_id, BoardColumn.key == key)
    )


def metric_names(db: Session, board_id: int) -> dict[str, str]:
    """Every column key of the board (archived too, so history resolves) mapped to the
    vocabulary the metrics code speaks: ``todo`` / ``in_progress`` (the ``active`` category) /
    ``done``. The default board maps each key to itself, so its numbers cannot change."""
    rename = {"todo": "todo", "active": "in_progress", "done": "done"}
    rows = db.execute(
        select(BoardColumn.key, BoardColumn.category).where(BoardColumn.board_id == board_id)
    ).all()
    return {key: rename[category] for key, category in rows}


def first_live(db: Session, board_id: int, category: str, *, last: bool = False) -> str | None:
    """The key of the first (or ``last``) live column in ``category`` by position."""
    columns = [c for c in live_columns(db, board_id) if c.category == category]
    if not columns:
        return None
    return (columns[-1] if last else columns[0]).key
