"""Board column endpoints (ADR 0029, PAN-251; owner/member-gated).

- GET    /boards/{id}/columns               — live columns in order (``?archived=true`` adds more)
- POST   /boards/{id}/columns               — add a column (owner)
- PUT    /boards/{id}/columns               — replace the whole ordered set (owner)
- PATCH  /boards/{id}/columns/{key}         — rename, recategorise, recolour, WIP, move (owner)
- DELETE /boards/{id}/columns/{key}         — archive; a non-empty column needs ``?move_to=<key>``

A key is immutable and never reused; deleting archives, so history keeps resolving. Nothing else
in the app reads these yet: moves still validate against the three default keys (PAN-252).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..activity import record_activity
from ..auth_models import User
from ..authz import Access, authorize_board, get_principal
from ..board_columns import (
    _422,
    all_keys,
    card_counts,
    check_column_set,
    live_columns,
    make_key,
    now,
)
from ..db import get_db
from ..models import BoardColumn, Card
from ..ordering import next_position, renumber_column
from ..schemas import BoardColumnInput, BoardColumnRead, BoardColumnUpdate

router = APIRouter(tags=["columns"])


def _read(columns: list[BoardColumn], counts: dict[str, int]) -> list[BoardColumnRead]:
    out = []
    for c in columns:
        item = BoardColumnRead.model_validate(c)
        item.card_count = counts.get(c.key, 0)
        out.append(item)
    return out


def _renumber(columns: list[BoardColumn]) -> None:
    for index, column in enumerate(columns):
        column.position = index


def _get_live(db: Session, board_id: int, key: str) -> BoardColumn:
    column = db.scalar(
        select(BoardColumn).where(
            BoardColumn.board_id == board_id,
            BoardColumn.key == key,
            BoardColumn.archived_at.is_(None),
        )
    )
    if column is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="column not found")
    return column


def _log(db: Session, principal: User, board_id: int, summary: str) -> None:
    record_activity(
        db, principal, board_id=board_id, entity_type="board", entity_id=board_id,
        action="updated", summary=summary,
    )


@router.get("/boards/{board_id}/columns", response_model=list[BoardColumnRead])
def list_columns(
    board_id: int,
    archived: bool = Query(False),
    db: Session = Depends(get_db),
    principal: User = Depends(get_principal),
) -> list[BoardColumnRead]:
    authorize_board(db, principal, board_id, Access.READ)
    query = select(BoardColumn).where(BoardColumn.board_id == board_id)
    if not archived:
        query = query.where(BoardColumn.archived_at.is_(None))
    columns = list(db.scalars(query.order_by(BoardColumn.position, BoardColumn.id)).all())
    return _read(columns, card_counts(db, board_id))


@router.post(
    "/boards/{board_id}/columns",
    response_model=BoardColumnRead,
    status_code=status.HTTP_201_CREATED,
)
def create_column(
    board_id: int,
    payload: BoardColumnInput,
    db: Session = Depends(get_db),
    principal: User = Depends(get_principal),
) -> BoardColumnRead:
    authorize_board(db, principal, board_id, Access.MANAGE)
    live = live_columns(db, board_id)
    check_column_set(
        [(c.name, c.category) for c in live] + [(payload.name, payload.category.value)]
    )
    taken = all_keys(db, board_id)
    if payload.key is not None and payload.key in taken:
        raise _422(f"column key {payload.key!r} was already used on this board")
    column = BoardColumn(
        board_id=board_id,
        key=payload.key or make_key(payload.name, taken),
        name=payload.name,
        category=payload.category.value,
        position=len(live),
        color=payload.color,
        wip_limit=payload.wip_limit,
        wip_strict=payload.wip_strict,
    )
    db.add(column)
    _log(db, principal, board_id, f"added column {payload.name}")
    db.commit()
    db.refresh(column)
    return _read([column], {})[0]


@router.put("/boards/{board_id}/columns", response_model=list[BoardColumnRead])
def replace_columns(
    board_id: int,
    payload: list[BoardColumnInput],
    db: Session = Depends(get_db),
    principal: User = Depends(get_principal),
) -> list[BoardColumnRead]:
    """Replace the live set, in the order sent. An item with a ``key`` edits that column; one
    without is new; a live column left out is archived, which is refused while it holds cards
    (use ``DELETE`` with ``move_to`` for those)."""
    authorize_board(db, principal, board_id, Access.MANAGE)
    check_column_set([(c.name, c.category.value) for c in payload])
    live = {c.key: c for c in live_columns(db, board_id)}
    keys = [c.key for c in payload if c.key]
    if len(set(keys)) != len(keys):
        raise _422("a column key is repeated")
    unknown = [k for k in keys if k not in live]
    if unknown:
        raise _422(f"unknown or archived column key(s): {', '.join(unknown)}")
    counts = card_counts(db, board_id)
    dropped = [c for k, c in live.items() if k not in keys]
    full = [c.name for c in dropped if counts.get(c.key)]
    if full:
        raise _422(
            f"column(s) {', '.join(full)} still hold cards; DELETE them with move_to first"
        )
    taken = all_keys(db, board_id)
    ordered: list[BoardColumn] = []
    for item in payload:
        column = live.get(item.key) if item.key else None
        if column is None:
            column = BoardColumn(
                board_id=board_id, key=make_key(item.name, taken), name=item.name,
                category=item.category.value, position=0,
            )
            taken.add(column.key)
            db.add(column)
        column.name, column.category = item.name, item.category.value
        column.color, column.wip_limit = item.color, item.wip_limit
        column.wip_strict = item.wip_strict
        ordered.append(column)
    for column in dropped:
        column.archived_at = now()
    _renumber(ordered)
    _log(db, principal, board_id, "replaced the board's columns")
    db.commit()
    return _read(ordered, counts)


@router.patch("/boards/{board_id}/columns/{key}", response_model=BoardColumnRead)
def update_column(
    board_id: int,
    key: str,
    payload: BoardColumnUpdate,
    db: Session = Depends(get_db),
    principal: User = Depends(get_principal),
) -> BoardColumnRead:
    authorize_board(db, principal, board_id, Access.MANAGE)
    column = _get_live(db, board_id, key)
    data = payload.model_dump(exclude_unset=True)
    position = data.pop("position", None)
    for field, value in data.items():
        setattr(column, field, value.value if field == "category" else value)
    live = live_columns(db, board_id)
    check_column_set([(c.name, c.category) for c in live])
    if position is not None:
        live.remove(column)
        live.insert(min(position, len(live)), column)
        _renumber(live)
    _log(db, principal, board_id, f"edited column {column.name}")
    db.commit()
    db.refresh(column)
    return _read([column], card_counts(db, board_id))[0]


@router.delete("/boards/{board_id}/columns/{key}", response_model=dict)
def delete_column(
    board_id: int,
    key: str,
    move_to: str | None = Query(None),
    db: Session = Depends(get_db),
    principal: User = Depends(get_principal),
) -> dict:
    """Archive a column. A column holding cards needs ``move_to``, the key of another live
    column; the cards are appended there in one transaction and each move is recorded as a
    transition. This is an administrative move, so WIP limits, the Definition of Done and
    approval rules do not run."""
    authorize_board(db, principal, board_id, Access.MANAGE)
    column = _get_live(db, board_id, key)
    live = live_columns(db, board_id)
    check_column_set([(c.name, c.category) for c in live if c.key != key])
    cards = list(
        db.scalars(
            select(Card)
            .where(Card.board_id == board_id, Card.column == key, Card.deleted_at.is_(None))
            .order_by(Card.position, Card.id)
        ).all()
    )
    if cards:
        if not move_to:
            raise _422(f"column {key!r} holds {len(cards)} card(s); pass move_to=<column key>")
        if move_to == key or move_to not in {c.key for c in live}:
            raise _422(f"move_to {move_to!r} is not another live column of this board")
        for card in cards:
            card.column, card.position = move_to, next_position(db, board_id, move_to)
            db.flush()
            record_activity(
                db, principal, board_id=board_id, entity_type="card", entity_id=card.id,
                action="moved", summary=f"moved {card.ticket_number} from {key} to {move_to}",
                from_column=key, to_column=move_to,
            )
        renumber_column(db, board_id, move_to)
    column.archived_at = now()
    _renumber([c for c in live if c.key != key])
    _log(db, principal, board_id, f"deleted column {column.name}")
    db.commit()
    return {"deleted": key, "moved": len(cards), "move_to": move_to if cards else None}
