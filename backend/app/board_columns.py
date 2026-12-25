"""Per-board columns (ADR 0029). PAN-250 stores them; later slices read and edit them."""
from __future__ import annotations

from sqlalchemy.orm import Session

from .models import DEFAULT_COLUMNS, BoardColumn


def seed_default_columns(db: Session, board_id: int) -> None:
    """Give a new board the default three columns: the same keys cards have always used."""
    for position, (key, name, category) in enumerate(DEFAULT_COLUMNS):
        db.add(
            BoardColumn(
                board_id=board_id, key=key, name=name, category=category, position=position
            )
        )
