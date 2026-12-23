"""The cross-board "needs you" list (PAN-259).

``GET /api/v1/needs-you`` answers one question for a person who runs several boards:
*what is waiting on me, across all of them?* It is every live card flagged
``needs_human`` on a board the caller can read, with the ask (the note, or the
structured decision), how long it has waited and which board it is on, most urgent
first. Answering is the existing ``POST /cards/{id}/resolve`` — a resolved card simply
stops matching, so it drops off this list.

Urgency: a decision with a **deadline** outranks one without, soonest first; then
higher card priority; then the longest wait. Sorted in Python because the deadline
lives inside ``card.decision`` (JSON) and the list — what one person has pending — is
small by nature. A ``limit`` still caps it.

Scoped by :func:`app.authz.visible_board_ids`, so a token's board allow-list and board
membership are honoured exactly like every other cross-board read.
"""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth_models import User
from ..authz import get_principal, visible_board_ids
from ..board_seq import card_ref
from ..db import get_db
from ..models import Board, Card
from ..schemas import NeedsYouItem

router = APIRouter(prefix="/needs-you", tags=["needs-you"])

_PRIORITY_RANK = {"urgent": 4, "high": 3, "medium": 2, "low": 1, "none": 0}
_FAR_FUTURE = datetime.max.replace(tzinfo=timezone.utc)


def _deadline(card: Card) -> datetime | None:
    raw = (card.decision or {}).get("deadline") if card.decision else None
    if not raw or (card.decision or {}).get("answer") is not None:
        return None
    try:
        parsed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


@router.get("", response_model=list[NeedsYouItem])
def list_needs_you(
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    principal: User = Depends(get_principal),
) -> list[NeedsYouItem]:
    rows = db.execute(
        select(Card, Board)
        .join(Board, Board.id == Card.board_id)
        .where(
            Card.needs_human.is_(True),
            Card.deleted_at.is_(None),
            Card.board_id.in_(visible_board_ids(principal)),
        )
    ).all()
    now = datetime.now(timezone.utc)

    def urgency(pair: tuple[Card, Board]):
        card = pair[0]
        deadline = _deadline(card)
        return (
            deadline or _FAR_FUTURE,
            -_PRIORITY_RANK.get(card.priority, 0),
            card.needs_human_at or card.updated_at,
        )

    items = []
    for card, board in sorted(rows, key=urgency)[:limit]:
        flagged = card.needs_human_at or card.updated_at
        deadline = _deadline(card)
        items.append(
            NeedsYouItem(
                card_id=card.id,
                ticket_number=card.ticket_number,
                ref=card_ref(board.key, card.board_seq) if card.board_seq else None,
                title=card.title,
                board_id=board.id,
                board_name=board.name,
                priority=card.priority,
                attention_note=card.attention_note,
                decision=card.decision,
                flagged_at=flagged,
                age_seconds=max(0, int((now - flagged).total_seconds())),
                overdue=deadline is not None and deadline < now,
            )
        )
    return items
