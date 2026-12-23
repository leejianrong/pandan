"""Scoped-token tests (M5 V18, KAN-251).

A PAT carries a ``scope``: ``read`` (observer — GET only) or ``write`` (operator —
the owning user's full board access, the default and the legacy behaviour). The
principal resolver (:func:`app.authz.get_principal`) is the one chokepoint: a
``read`` PAT may make safe reads but any write (POST/PATCH/DELETE/move, and even
POST /tokens) is **403** — authenticated but not authorized. Cookie-session humans
and ``write``/legacy PATs are unaffected.

Per the suite convention, all ``import app.*`` live inside test bodies.
"""
from __future__ import annotations

TOKENS = "/api/v1/tokens"
BOARDS = "/api/v1/boards"
CARDS = "/api/v1/cards"

ALICE = ("alice@example.com", "gh-alice")
BOB = ("bob@example.com", "gh-bob")


def _bearer(raw: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {raw}"}


def _seed(login_as):
    """Alice logs in (claiming the default board), and seeds one card on it.

    Returns ``(alice, board_id, card_id)``.
    """
    alice = login_as(*ALICE)
    board_id = alice.get(BOARDS).json()[0]["id"]
    card_id = alice.post(
        CARDS, json={"title": "seed", "board_id": board_id}
    ).json()["id"]
    return alice, board_id, card_id


# --- scope round-trips through create + list ---------------------------------


def test_create_defaults_to_write_and_list_reports_scope(login_as):
    alice = login_as(*ALICE)
    default = alice.post(TOKENS, json={"name": "no-scope"}).json()
    assert default["scope"] == "write"

    reader = alice.post(TOKENS, json={"name": "obs", "scope": "read"}).json()
    assert reader["scope"] == "read"

    listed = {t["name"]: t["scope"] for t in alice.get(TOKENS).json()}
    assert listed == {"no-scope": "write", "obs": "read"}


def test_create_rejects_unknown_scope(login_as):
    alice = login_as(*ALICE)
    r = alice.post(TOKENS, json={"name": "bad", "scope": "admin"})
    assert r.status_code == 422


# --- a read PAT: reads pass, every write is 403 ------------------------------


def test_read_pat_can_read(login_as, client):
    alice, board_id, card_id = _seed(login_as)
    raw = alice.post(TOKENS, json={"name": "obs", "scope": "read"}).json()["token"]
    h = _bearer(raw)

    assert client.get(BOARDS, headers=h).status_code == 200
    assert client.get(CARDS, params={"board_id": board_id}, headers=h).status_code == 200
    assert client.get(f"{CARDS}/{card_id}", headers=h).status_code == 200


def test_read_pat_is_forbidden_from_every_write(login_as, client):
    alice, board_id, card_id = _seed(login_as)
    raw = alice.post(TOKENS, json={"name": "obs", "scope": "read"}).json()["token"]
    h = _bearer(raw)

    # create / edit / move / delete a card
    assert client.post(
        CARDS, json={"title": "x", "board_id": board_id}, headers=h
    ).status_code == 403
    assert client.patch(f"{CARDS}/{card_id}", json={"title": "y"}, headers=h).status_code == 403
    assert client.post(
        f"{CARDS}/{card_id}/move", json={"column": "doing", "position": 0}, headers=h
    ).status_code == 403
    assert client.delete(f"{CARDS}/{card_id}", headers=h).status_code == 403

    # per-user write: minting a token via a read PAT is also denied (one chokepoint)
    assert client.post(TOKENS, json={"name": "nope"}, headers=h).status_code == 403

    # ...and the card is untouched (the delete really was refused)
    assert alice.get(f"{CARDS}/{card_id}").status_code == 200


# --- a write PAT + a legacy (pre-migration) PAT: writes pass -----------------


def test_write_pat_can_write(login_as, client):
    alice, board_id, card_id = _seed(login_as)
    raw = alice.post(TOKENS, json={"name": "op", "scope": "write"}).json()["token"]
    h = _bearer(raw)

    created = client.post(CARDS, json={"title": "by-op", "board_id": board_id}, headers=h)
    assert created.status_code == 201
    edit = client.patch(f"{CARDS}/{card_id}", json={"title": "edited"}, headers=h)
    assert edit.status_code == 200


def test_legacy_pat_without_scope_defaults_to_write(login_as, client):
    """A row inserted without a ``scope`` (as if predating the migration) picks up
    the ``server_default 'write'`` and behaves as an operator (back-compat, R5.3)."""
    from sqlalchemy import text

    from app.db import engine
    from app.tokens import generate_token

    alice, board_id, card_id = _seed(login_as)
    # Learn alice's user_id from a normally-created token, then insert a legacy row
    # that omits `scope` entirely so only the DB server_default fills it.
    alice.post(TOKENS, json={"name": "probe"})
    raw, prefix, token_hash = generate_token()
    with engine.begin() as conn:
        user_id = conn.execute(
            text("SELECT user_id FROM personal_access_token LIMIT 1")
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO personal_access_token "
                "(user_id, name, token_hash, token_prefix) "
                "VALUES (:uid, :name, :hash, :prefix)"
            ),
            {"uid": user_id, "name": "legacy", "hash": token_hash, "prefix": prefix},
        )
        stored_scope = conn.execute(
            text("SELECT scope FROM personal_access_token WHERE name = 'legacy'")
        ).scalar_one()
    assert stored_scope == "write"

    h = _bearer(raw)
    assert client.post(
        CARDS, json={"title": "by-legacy", "board_id": board_id}, headers=h
    ).status_code == 201


# --- a cookie-session human is never scope-limited ---------------------------


def test_cookie_session_user_is_unaffected(login_as):
    alice, board_id, card_id = _seed(login_as)
    # No bearer, just the cookie session — writes succeed as before.
    assert alice.patch(f"{CARDS}/{card_id}", json={"title": "human-edit"}).status_code == 200


# --- presets, move_into, approve, agent expiry (ADR 0027 steps 3-5, PAN-226) --


def _mint(alice, **body) -> dict:
    r = alice.post(TOKENS, json={"name": "t", **body})
    assert r.status_code == 201, r.text
    return r.json()


def test_no_delete_token_gets_a_structured_403_on_delete(login_as, client):
    alice, _board_id, card_id = _seed(login_as)
    raw = _mint(alice, scope="write-no-delete")["token"]

    r = client.delete(f"{CARDS}/{card_id}", headers=_bearer(raw))
    assert r.status_code == 403
    detail = r.json()["detail"]
    assert detail["code"] == "delete_not_permitted"
    assert detail["scope"] == "cards:delete"
    # ...and the card is untouched.
    assert alice.get(f"{CARDS}/{card_id}").status_code == 200


def test_no_delete_token_can_still_create_edit_and_move(login_as, client):
    alice, board_id, card_id = _seed(login_as)
    h = _bearer(_mint(alice, scope="write-no-delete")["token"])

    created = client.post(CARDS, json={"title": "n", "board_id": board_id}, headers=h)
    assert created.status_code == 201
    assert client.patch(f"{CARDS}/{card_id}", json={"title": "e"}, headers=h).status_code == 200
    moved = client.post(f"{CARDS}/{card_id}/move", json={"column": "in_progress"}, headers=h)
    assert moved.status_code == 200


def test_move_into_limits_where_a_token_may_move(login_as, client):
    alice, board_id, card_id = _seed(login_as)
    h = _bearer(_mint(alice, move_into=["todo", "in_progress"])["token"])

    ok = client.post(f"{CARDS}/{card_id}/move", json={"column": "in_progress"}, headers=h)
    assert ok.status_code == 200
    denied = client.post(f"{CARDS}/{card_id}/move", json={"column": "done"}, headers=h)
    assert denied.status_code == 403
    assert denied.json()["detail"]["code"] == "move_not_permitted"
    assert alice.get(f"{CARDS}/{card_id}").json()["column"] == "in_progress"

    # Creating straight into a column it may not move into is the same refusal.
    r = client.post(CARDS, json={"title": "x", "board_id": board_id, "column": "done"}, headers=h)
    assert r.status_code == 403


def test_move_into_also_gates_dispatch(login_as, client):
    alice, board_id, _card_id = _seed(login_as)
    h = _bearer(_mint(alice, move_into=["todo"])["token"])
    r = client.post(f"{BOARDS}/{board_id}/dispatch", headers=h)
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "move_not_permitted"


def test_approve_cannot_be_granted_to_an_agent_token(login_as):
    alice = login_as(*ALICE)
    r = alice.post(
        TOKENS, json={"name": "t", "kind": "agent", "label": "alex", "approve": True}
    )
    assert r.status_code == 422
    # A personal token may hold it.
    assert _mint(alice, approve=True)["approve"] is True


def test_the_database_refuses_an_agent_token_holding_approve(login_as):
    """The rule is a CHECK, not only API validation: no code path can slip past it."""
    import pytest
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError

    from app.db import engine

    alice = login_as(*ALICE)
    alice_id = alice.get("/users/me").json()["id"]
    with pytest.raises(IntegrityError), engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO personal_access_token (user_id, name, token_hash, token_prefix, "
                "kind, label, can_approve) VALUES (:u, 'x', repeat('b', 64), 'pandan_pat_bbbb', "
                "'agent', 'alex', true)"
            ),
            {"u": alice_id},
        )


def test_read_only_token_cannot_take_approve_or_move_into(login_as):
    alice = login_as(*ALICE)
    r = alice.post(TOKENS, json={"name": "t", "scope": "read", "approve": True})
    assert r.status_code == 422
    assert (
        alice.post(TOKENS, json={"name": "t", "scope": "read", "move_into": ["todo"]}).status_code
        == 422
    )


def test_agent_token_defaults_to_a_90_day_expiry_and_can_override(login_as):
    from datetime import datetime, timedelta, timezone

    alice = login_as(*ALICE)
    default = _mint(alice, kind="agent", label="alex")
    exp = datetime.fromisoformat(default["expires_at"])
    delta = exp - datetime.now(timezone.utc)
    assert timedelta(days=89) < delta <= timedelta(days=90)

    explicit = _mint(alice, kind="agent", label="bo", expires_at="2031-01-01T00:00:00Z")
    assert explicit["expires_at"].startswith("2031-01-01")
    never = _mint(alice, kind="agent", label="cy", expires_at=None)
    assert never["expires_at"] is None
    # A personal token keeps no default expiry.
    assert _mint(alice)["expires_at"] is None


def test_effective_rights_are_the_intersection(login_as, client):
    """A token can never exceed its owner: write-no-delete on a board the owner has
    only viewer access to is still read-only there."""
    alice, board_id, card_id = _seed(login_as)
    bob = login_as(*BOB)
    bob_id = bob.get("/users/me").json()["id"]
    alice.post(f"{BOARDS}/{board_id}/members", json={"user_id": bob_id, "role": "viewer"})
    h = _bearer(_mint(bob, scope="write-no-delete")["token"])

    assert client.get(f"{CARDS}/{card_id}", headers=h).status_code == 200
    r = client.patch(f"{CARDS}/{card_id}", json={"title": "nope"}, headers=h)
    assert r.status_code == 403
