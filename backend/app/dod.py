"""Definition of Done gate (PAN-269), shared by the move route and GitHub auto-sync."""
from __future__ import annotations

from sqlalchemy.orm import Session

from .models import Board, Card


def unchecked_dod(db: Session, card: Card) -> list[str]:
    """Texts of the board's strict Definition-of-Done items not yet checked on ``card`` —
    empty when the board has none, or is not strict. An id the board no longer lists is
    ignored on both sides."""
    board = db.get(Board, card.board_id)
    if board is None or not board.dod_strict:
        return []
    checked = set(card.dod_checked or [])
    return [i["text"] for i in board.definition_of_done or [] if i["id"] not in checked]
