"""Thin synchronous httpx client over the Pandan REST API (`/api/v1`).

Shared single source of truth for talking to the API: the MCP server and the
CLI both import ``PandanClient`` from here so the two thin adapters never drift
(DRY; API-first, ADR 0005). One method per API endpoint. The transport is
injectable so unit tests can drive every method against an ``httpx.MockTransport``
with no real server. Non-2xx responses become a ``PandanApiError`` carrying the
API's own ``detail`` string, so the caller sees a useful message (e.g. a 401 when
a token is required).

Config (base_url / token / timeout / connect_timeout / retry_backoff) is passed
in by the caller — this module reads no environment, so each adapter (MCP, CLI)
owns its own env parsing.

Cold-start resilience (KAN-25): the Fly free tier scales to zero, so the first
request after idle fails while the machine wakes. The request path uses a
generous read timeout plus a single automatic retry to ride that out; see
``PandanClient._send_with_retry`` for the exact policy.
"""
from __future__ import annotations

import time
from typing import Any

import httpx

# The Fly free tier scales the app to zero, so the FIRST request after idle does
# not just come back slow — the machine takes ~30-40s to wake and the request
# fails mid-flight (connect/handshake error or a read timeout) before it serves
# 200s normally. So we ride it out with a generous READ timeout and a short
# CONNECT timeout (a dead host should fail fast; a waking one just reads slowly),
# plus a single automatic retry (see ``_request``). Read timeout is deliberately
# > the observed ~30s cold-start window. ``timeout`` is caller-configurable.
DEFAULT_TIMEOUT = 35.0
DEFAULT_CONNECT_TIMEOUT = 5.0

# Fixed backoff before the single cold-start retry, giving the machine a moment
# to finish waking. One retry, not a loop — caller-configurable (tests set 0).
DEFAULT_RETRY_BACKOFF = 1.0

# Transport failures where the request provably never reached the server (no
# connection / broken handshake). Safe to retry for ANY method — nothing was
# applied server-side. ``RemoteProtocolError`` is the raw symptom of Fly's
# TLS "UNEXPECTED_EOF" mid-handshake while the machine wakes.
_RETRY_ALWAYS_ERRORS = (httpx.ConnectError, httpx.ConnectTimeout, httpx.RemoteProtocolError)

# Agent-facing hints for the auth failures V10 cares about (ADR 0015): a bad/
# expired token vs. a board the caller's user doesn't own. The raw server detail
# is preserved on ``.detail``; the hint just frames it usefully for the agent.
_FRIENDLY_HINTS = {
    401: "bad or expired token — set PANDAN_TOKEN to a valid PAT (create one in the Tokens UI)",
    403: "that board isn't yours — call list_boards to see the boards you can use",
}


class PandanApiError(RuntimeError):
    """A non-2xx response from the Pandan API (status + server-provided detail)."""

    def __init__(self, status_code: int, detail: str) -> None:
        hint = _FRIENDLY_HINTS.get(status_code)
        message = f"{status_code}: {hint} ({detail})" if hint else f"{status_code}: {detail}"
        super().__init__(message)
        self.status_code = status_code
        self.detail = detail


def _detail(response: httpx.Response) -> str:
    """Best-effort extraction of the API's ``{"detail": ...}`` error message."""
    try:
        body = response.json()
    except ValueError:
        return response.text or f"request failed ({response.status_code})"
    if isinstance(body, dict) and body.get("detail") is not None:
        detail = body["detail"]
        if isinstance(detail, str):
            return detail
        # A structured refusal (ADR 0027): {"code", "message", "scope"}.
        if isinstance(detail, dict) and isinstance(detail.get("message"), str):
            code = detail.get("code")
            return f"{detail['message']} [{code}]" if code else detail["message"]
        if isinstance(detail, list):
            formatted = _format_validation_errors(detail)
            if formatted is not None:
                return formatted
        return str(detail)
    return f"request failed ({response.status_code})"


def _format_validation_errors(errors: list[Any]) -> str | None:
    """Join a FastAPI/Pydantic-v2 422 ``detail`` list into one readable clause per
    error, e.g. ``"story_points: Value error, story_points must be one of {1, 2,
    3, 5, 8, 13} or null"`` — replacing Python's raw ``repr`` of the list of dicts
    that used to reach the CLI/agent unreadable.

    Each entry is ``{"loc": [...], "msg": ..., "type": ..., ...}``; ``loc``'s
    first element is always the request part (``"body"``/``"query"``/...), so
    it's dropped and the rest joined with ``"."`` to name the field. Returns
    ``None`` (never raises) the moment an entry doesn't match this shape, so a
    differently-shaped list falls back to ``str(detail)`` rather than producing
    a mangled message.
    """
    clauses = []
    for error in errors:
        if not isinstance(error, dict):
            return None
        loc, msg = error.get("loc"), error.get("msg")
        if not isinstance(loc, list) or not loc or not isinstance(msg, str):
            return None
        field = ".".join(str(part) for part in loc[1:]) or str(loc[0])
        clauses.append(f"{field}: {msg}")
    return "; ".join(clauses) if clauses else None


def _clean(fields: dict[str, Any]) -> dict[str, Any]:
    """Drop unset (None) fields so we send only what the caller provided."""
    return {key: value for key, value in fields.items() if value is not None}


def split_card_selectors(raw: str) -> tuple[str | None, str | None]:
    """Split one mixed selector list into the API's ``(ids, refs)`` pair.

    The REST endpoint keeps ``ids=`` and ``refs=`` separate, which is right for a
    machine caller that already knows which it holds. A human or an agent usually
    does not — a note's wikilinks are ``KAN-12``, a script's are numeric, and a list
    pasted from somewhere is both. So the CLI and the MCP server take one mixed list
    and this puts each token in the right bucket, exactly as every other
    id-or-ticket argument in the CLI already behaves.

    Tokens are not validated here beyond "is it all digits" — a malformed selector is
    the API's ``422`` to raise, and duplicating that rule client-side is how the two
    drift. Returns ``(None, None)`` for an all-empty input so the caller sends
    neither param.
    """
    ids = [t.strip() for t in raw.split(",") if t.strip().isdigit()]
    refs = [t.strip() for t in raw.split(",") if t.strip() and not t.strip().isdigit()]
    return (",".join(ids) or None, ",".join(refs) or None)


class PandanClient:
    def __init__(
        self,
        base_url: str,
        token: str | None = None,
        *,
        transport: httpx.BaseTransport | None = None,
        timeout: float = DEFAULT_TIMEOUT,
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
        retry_backoff: float = DEFAULT_RETRY_BACKOFF,
    ) -> None:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        self._retry_backoff = retry_backoff
        self._client = httpx.Client(
            base_url=base_url.rstrip("/") + "/api/v1",
            headers=headers,
            # Generous read/write/pool timeout to ride out a cold start, but a
            # short connect timeout so a genuinely-down host fails fast.
            timeout=httpx.Timeout(timeout, connect=connect_timeout),
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "PandanClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        response = self._send_with_retry(method, path, **kwargs)
        if not response.is_success:
            # An HTTP error *response* (4xx/5xx) is not a cold start — never
            # retried; the existing error mapping is unchanged.
            raise PandanApiError(response.status_code, _detail(response))
        return response

    def _send_with_retry(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        """Send once, with a single cold-start retry on transient transport errors.

        A scale-to-zero cold start surfaces as a transport-level exception, not an
        error response, so the retry lives here and never fires on 4xx/5xx:

        - connection/handshake errors (``_RETRY_ALWAYS_ERRORS``) mean the request
          never reached the server, so retry is safe for **any** method;
        - a ``ReadTimeout`` means the request *may* have been applied server-side,
          so we only retry **idempotent** ``GET``s. This app is last-write-wins
          with no idempotency keys (ADR 0007), so we never risk a double
          POST/PATCH/DELETE.

        Exactly one retry — if the retry also fails, the exception propagates.
        """
        try:
            return self._client.request(method, path, **kwargs)
        except _RETRY_ALWAYS_ERRORS:
            return self._retry(method, path, **kwargs)
        except httpx.ReadTimeout:
            if method.upper() != "GET":
                raise
            return self._retry(method, path, **kwargs)

    def _retry(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        if self._retry_backoff > 0:
            time.sleep(self._retry_backoff)
        return self._client.request(method, path, **kwargs)

    # --- identity (KAN-530 API / KAN-614 adapter) ---------------------------

    def list_tokens(self) -> list[dict[str, Any]]:
        """GET ``/api/v1/tokens`` — the caller's own tokens (metadata, never a secret).
        ``pandan auth status`` matches the configured token's prefix against this to
        report its kind and label (ADR 0027)."""
        return self._request("GET", "/tokens").json()

    def me(self) -> dict[str, Any]:
        """GET ``/api/v1/me`` — who this credential authenticates as (``id`` + ``email``).

        The one ``/api/v1`` route with **no board** (KAN-530, issue #253), which is
        exactly why it answers the question a caller has *before* picking one: did my
        token work, and whose is it? There is nothing to authorize against, so the only
        outcomes are **200** and the resolver's **401** — never a 403.

        Returns the API's own body unchanged. It is deliberately the minimum (id +
        email) because it is a cross-app contract — kaya delegates identity here and
        mirrors the returned UUID — so this adapter neither reshapes nor wraps it.
        """
        return self._request("GET", "/me").json()

    # --- device flow (ADR 0024, KAN-1727/1730) -------------------------------
    #
    # Neither call is under ``/api/v1`` (the base_url this client is built with
    # already includes). Mirrors ``health()``'s own fix for the identical problem:
    # ``base_url.join(...)`` performs a real RFC 3986 join (a leading ``/`` resets
    # to the origin's root), producing a fully-qualified URL that httpx then sends
    # as-is — passing the plain string path straight to ``.request()`` instead
    # would have httpx *merge* it onto ``base_url``'s own ``/api/v1`` path rather
    # than reset it, landing on ``/api/v1/auth/device/...`` instead. Both routes
    # are unauthenticated by design (a CLI with no credential yet is the whole
    # point), so neither call sends the bearer this client otherwise always
    # attaches — there is none yet to send.

    def create_device_code(
        self,
        *,
        scope: str = "write",
        board_ids: list[int] | None = None,
        label: str | None = None,
    ) -> dict[str, Any]:
        """``POST /auth/device/code`` — start a device-flow login. A genuine
        failure here (network, 5xx) is exceptional and raises, unlike
        :meth:`poll_device_token`'s expected polling states."""
        payload = _clean({"scope": scope, "board_ids": board_ids, "label": label})
        url = self._client.base_url.join("/auth/device/code")
        response = self._client.request("POST", str(url), json=payload)
        if not response.is_success:
            raise PandanApiError(response.status_code, _detail(response))
        return response.json()

    def poll_device_token(self, device_code: str) -> dict[str, Any]:
        """``POST /auth/device/token`` — poll once. Returns the parsed JSON body
        **regardless of status code**, unlike every other method here: RFC 8628's
        ``authorization_pending``/``slow_down``/``access_denied``/``expired_token``
        are normal, expected outcomes of one poll in a loop, not exceptional
        failures — raising and immediately catching an exception for each one
        would just be control flow wearing a costume. The caller distinguishes
        success (a ``token`` key) from a polling state (an ``error`` key) by
        inspecting the dict; a genuine transport failure still raises (httpx's own
        exception), since that really is exceptional."""
        url = self._client.base_url.join("/auth/device/token")
        response = self._client.request("POST", str(url), json={"device_code": device_code})
        return response.json()

    # --- boards (discovery — V10) -------------------------------------------

    def list_boards(self, *, lifecycle: list[str] | None = None) -> dict[str, Any]:
        """List the boards the caller can see (owner/member-scoped by the API).

        ``lifecycle`` (PAN-257) keeps only boards in those states — ``active``,
        ``maintenance``, ``incubating``, ``paused``, ``archived``."""
        params = {"lifecycle": lifecycle} if lifecycle else None
        return {"boards": self._request("GET", "/boards", params=params).json()}

    def portfolio(
        self,
        *,
        lifecycle: list[str] | None = None,
        stale_days: int | None = None,
        wip_limit: int | None = None,
        blocked_days: int | None = None,
        ci_days: int | None = None,
    ) -> dict[str, Any]:
        """Every board you can see, one row each, with attention counts and health
        signals (PAN-258/261): ``GET /boards/summary``. ``lifecycle`` keeps only those
        states; the four thresholds tune the signals (server defaults when omitted)."""
        params: dict[str, Any] = _clean(
            {
                "lifecycle": lifecycle,
                "stale_days": stale_days,
                "wip_limit": wip_limit,
                "blocked_days": blocked_days,
                "ci_days": ci_days,
            }
        )
        return {"portfolio": self._request("GET", "/boards/summary", params=params).json()}

    def needs_you(self) -> dict[str, Any]:
        """Everything waiting on a person across every board you can read, most urgent
        first (PAN-259): ``GET /needs-you``."""
        return {"needs_you": self._request("GET", "/needs-you").json()}

    def create_board(
        self,
        name: str,
        *,
        key: str | None = None,
        workspace_id: int | None = None,
        lifecycle: str | None = None,
        logo: str | None = None,
        background: str | None = None,
        cuttlefish_url: str | None = None,
        kaya_url: str | None = None,
        template: str | None = None,
    ) -> dict[str, Any]:
        """Create a board owned by the caller's user.

        ``logo`` (an emoji or an http(s) image URL) and ``background`` (a palette token)
        style its tile (PAN-232); a bad value is a 422. ``template`` (PAN-255) picks its
        columns: ``default`` (todo / in_progress / done), ``scrum`` or ``agentic``.

        ``key`` (V51, KAN-972) is the board's short ref prefix — the ``ENG`` in
        ``ENG-14`` — and is **optional on purpose**: omit it and the server derives
        one from the name, suffixing on collision, so a create can never fail on
        naming. Name it and you get that exact key or an error: a malformed or
        reserved key is a 422, one already used by your boards is a 409.

        ``workspace_id`` (M9 V67, KAN-1056) optionally links the new board to a workspace you
        are a member of — 403 if you aren't (uniformly for an unknown workspace id too).
        Omit it and the board stays personal (``workspace_id: null``), today's unchanged
        default."""
        payload = _clean(
            {
                "name": name,
                "key": key,
                "workspace_id": workspace_id,
                "lifecycle": lifecycle,
                "logo": logo,
                "background": background,
                "cuttlefish_url": cuttlefish_url,
                "kaya_url": kaya_url,
                "template": template,
            }
        )
        return self._request("POST", "/boards", json=payload).json()

    def update_board(
        self,
        board_id: int,
        *,
        name: str | None = None,
        key: str | None = None,
        lifecycle: str | None = None,
        default_risk: str | None = None,
        definition_of_done: list[dict[str, Any]] | None = None,
        dod_strict: bool | None = None,
        autosync_enabled: bool | None = None,
        autosync_advance_to_done: bool | None = None,
        outbound_webhook_url: str | None = None,
        outbound_webhook_secret: str | None = None,
        outbound_webhook_enabled: bool | None = None,
        workspace_id: int | None = None,
        logo: str | None = None,
        background: str | None = None,
        cuttlefish_url: str | None = None,
        kaya_url: str | None = None,
        folder: str | None = None,
    ) -> dict[str, Any]:
        """PATCH a board's settings — only the arguments you pass are sent.

        ``folder`` (PAN-299) files the board under a sidebar group; ``""`` takes it out.

        ``logo``/``background`` (PAN-232) style the tile; pass ``""`` to clear one
        (sent as an explicit ``null``). ``cuttlefish_url``/``kaya_url`` (PAN-264) link the
        project to its Cuttlefish project and Kaya workspace; ``""`` clears them too.

        ``name`` renames it; ``key`` changes its board-local ref prefix (V51 — 422 if
        malformed or reserved, 409 if another of your boards already uses it, and
        renaming it is safe because nothing about a card is stored per key); the
        ``autosync_*`` pair is the EPIC-10 / ADR 0016 GitHub
        PR→board opt-in (``autosync_enabled`` is the master switch, and
        ``autosync_advance_to_done`` separately gates merge→Done, which only has effect
        while the master switch is on); the ``outbound_webhook_*`` trio configures the
        V38 signed outbound webhook (``_url`` target, ``_secret`` write-only HMAC key,
        ``_enabled`` on/off); ``workspace_id`` (M9 V67, KAN-1056) links the board to a workspace
        you're a member of (403 otherwise).

        These are eight of the API's ``BoardUpdate`` fields. ``_clean`` drops unset
        (None) args — and only ``None``, so an explicit ``False`` *is* sent — meaning an
        omitted field is left untouched (clearing a string value, or unlinking a workspace,
        needs the raw API, which accepts explicit null)."""
        payload = _clean(
            {
                "name": name,
                "key": key,
                "lifecycle": lifecycle,
                "default_risk": default_risk,
                # REPLACES the board's checklist ([] clears it); echo an item's id to keep it.
                "definition_of_done": definition_of_done,
                "dod_strict": dod_strict,
                "autosync_enabled": autosync_enabled,
                "autosync_advance_to_done": autosync_advance_to_done,
                "outbound_webhook_url": outbound_webhook_url,
                "outbound_webhook_secret": outbound_webhook_secret,
                "outbound_webhook_enabled": outbound_webhook_enabled,
                "workspace_id": workspace_id,
                "logo": logo,
                "background": background,
                "cuttlefish_url": cuttlefish_url,
                "kaya_url": kaya_url,
                "folder": folder,
            }
        )
        for style in ("logo", "background", "cuttlefish_url", "kaya_url", "folder"):
            if payload.get(style) == "":
                payload[style] = None
        return self._request("PATCH", f"/boards/{board_id}", json=payload).json()

    def get_board(self, board_id: int) -> dict[str, Any]:
        return self._request("GET", f"/boards/{board_id}").json()

    def delete_board(self, board_id: int) -> dict[str, Any]:
        # 204 No Content — no body to parse.
        self._request("DELETE", f"/boards/{board_id}")
        return {"deleted": board_id}

    # --- workspaces (M9 V65-V68; ADR 0021) ----------------------------------------
    # A workspace is the tenant tier above a User. Full entity CRUD mirrors the board
    # methods above 1:1 (list/create/get/update/delete); member management is a
    # separate group below.

    def list_workspaces(self) -> dict[str, Any]:
        """List the workspaces the caller is a member of."""
        return {"workspaces": self._request("GET", "/workspaces").json()}

    def create_workspace(self, name: str) -> dict[str, Any]:
        """Create a workspace; the caller is auto-added as an owner-role member."""
        return self._request("POST", "/workspaces", json={"name": name}).json()

    def get_workspace(self, workspace_id: int) -> dict[str, Any]:
        return self._request("GET", f"/workspaces/{workspace_id}").json()

    def update_workspace(self, workspace_id: int, *, name: str | None = None) -> dict[str, Any]:
        """Rename a workspace. Owner-role members only (403 otherwise)."""
        payload = _clean({"name": name})
        return self._request("PATCH", f"/workspaces/{workspace_id}", json=payload).json()

    def delete_workspace(self, workspace_id: int) -> dict[str, Any]:
        """Delete a workspace. Owner-role members only. Any board pointing at it is
        unclaimed (``workspace_id`` set to null), not deleted."""
        self._request("DELETE", f"/workspaces/{workspace_id}")
        return {"deleted": workspace_id}

    # --- workspace membership (M9 V66, KAN-1055) ----------------------------------
    # No MCP twin (ADR 0019 amendment, KAN-1058): mirrors board_member, which has
    # none either — membership management is a CLI/human-ergonomics affordance,
    # not something an agent's normal workflow needs.

    def list_workspace_members(self, workspace_id: int) -> dict[str, Any]:
        return {"members": self._request("GET", f"/workspaces/{workspace_id}/members").json()}

    def add_workspace_member(
        self,
        workspace_id: int,
        *,
        user_id: str | None = None,
        email: str | None = None,
        role: str = "viewer",
    ) -> dict[str, Any]:
        """Add a member by **either** ``user_id`` or ``email`` (exactly one), with a
        ``role`` (default ``viewer``). Owner-role gated; 404 if the user doesn't
        exist, 409 if already a member."""
        payload = _clean({"user_id": user_id, "email": email, "role": role})
        return self._request("POST", f"/workspaces/{workspace_id}/members", json=payload).json()

    def update_workspace_member(
        self, workspace_id: int, member_id: int, *, role: str
    ) -> dict[str, Any]:
        """Change a member's role. Owner-role gated; 409 if this would demote the
        workspace's last owner."""
        return self._request(
            "PATCH", f"/workspaces/{workspace_id}/members/{member_id}", json={"role": role}
        ).json()

    def remove_workspace_member(self, workspace_id: int, member_id: int) -> dict[str, Any]:
        """Remove a member. Owner-role gated; 409 if they are the workspace's last owner."""
        self._request("DELETE", f"/workspaces/{workspace_id}/members/{member_id}")
        return {"deleted": member_id}

    # --- health / warmup ----------------------------------------------------

    def origin(self) -> str:
        """The origin this client reaches ``/api/health`` at — ``scheme://host[:port]``,
        i.e. the value ``PANDAN_API_URL`` takes, with the ``/api/v1`` prefix removed.

        Exists so a caller can **name the URL it tried** in an error (KAN-613). It is
        derived the same way ``health()`` derives its URL (swap the whole path), so
        the two cannot disagree about where the ping went.
        """
        return str(self._client.base_url.copy_with(raw_path=b"/")).rstrip("/")

    def health(self) -> dict[str, Any]:
        """GET the **unversioned** ``/api/health`` (it lives at the origin, not
        under ``/api/v1``). Rides a cold start via the shared retry/timeout and
        raises ``PandanApiError`` on a non-2xx response; returns the parsed body
        (``{"status": "ok"}``)."""
        # base_url is ``<origin>/api/v1/``; joining an absolute path swaps the
        # whole path (RFC 3986) so we reach ``<origin>/api/health`` without the
        # ``/api/v1`` prefix and without hard-coding the origin. The result is a
        # fully-qualified URL, so httpx sends it as-is (no base_url merge).
        url = self._client.base_url.join("/api/health")
        return self._request("GET", str(url)).json()

    def warmup(self) -> dict[str, Any]:
        """Wake a scaled-to-zero server by pinging ``/api/health``.

        Rides the cold start via the shared retry/timeout (an idempotent GET is
        retried once), but **does not throw** on a slow wake — the outcome is a
        status the caller can act on. Every result carries ``origin``: the URL that
        was actually tried, which is the one thing a failed warmup could never tell
        you before (KAN-613).

        Three failure statuses, because "it didn't answer" has three very different
        cures:

        - ``unreachable`` — the connection was refused, or the host did not resolve.
          Nothing is listening there. **Retrying will not help**; the origin is
          wrong, or the server is down. This is the case that used to be reported as
          a cold start, which sent an unconfigured machine into an endless retry loop.
        - ``waking`` — the origin answered, or at least held the connection, but
          isn't serving yet: a timeout, a dropped handshake, or a ``5xx``. This is a
          genuine cold start (the Fly free tier scales to zero) and "retry shortly"
          is the right advice.
        - ``error`` — any other API failure (a ``4xx``), which is neither.

        A healthy server returns ``{"status": "ok", "origin": ..., "health": {...}}``.
        """
        origin = self.origin()
        try:
            body = self.health()
        except httpx.ConnectError as exc:
            # ConnectError is refusal or DNS failure — the request provably never
            # reached a server. (``_send_with_retry`` has already retried it once, so
            # a momentary blip during a wake is absorbed before we get here.) It is
            # NOT a TimeoutException, so this branch cannot swallow a slow wake:
            # httpx keeps ``ConnectTimeout`` on a separate arm of the hierarchy, and
            # that one falls through to ``waking`` below.
            return {
                "status": "unreachable",
                "origin": origin,
                "detail": (
                    f"nothing is listening at {origin} ({exc.__class__.__name__}: {exc}). "
                    "This is not a cold start — check the origin."
                ),
            }
        except httpx.TransportError as exc:
            return {
                "status": "waking",
                "origin": origin,
                "detail": f"server not ready yet ({exc.__class__.__name__}); retry shortly",
            }
        except PandanApiError as exc:
            if exc.status_code >= 500:
                # Reachable, answering, but not serving — a proxy in front of a
                # machine that is still booting. That is the cold start warmup exists
                # for, so it retries like one rather than reporting a hard error.
                return {
                    "status": "waking",
                    "origin": origin,
                    "detail": f"server not ready yet ({exc}); retry shortly",
                }
            return {"status": "error", "origin": origin, "detail": str(exc)}
        return {"status": "ok", "origin": origin, "health": body}

    # --- reads --------------------------------------------------------------

    def list_cards(
        self,
        *,
        board_id: int | None = None,
        ids: str | None = None,
        refs: str | None = None,
        column: str | None = None,
        epic_id: int | None = None,
        cycle_id: int | None = None,
        updated_since: str | None = None,
        priority: str | None = None,
        risk: str | None = None,
        label: int | None = None,
        due_before: str | None = None,
        overdue: bool | None = None,
        needs_human: bool | None = None,
        backlog: bool | None = None,
        parked: bool | None = None,
        assignee: str | None = None,
        q: str | None = None,
        sort: str | None = None,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        params = _clean(
            {
                "board_id": board_id,
                # Batch read by numeric id / ticket ref (issue #254).
                "ids": ids,
                "refs": refs,
                "column": column,
                "epic_id": epic_id,
                "cycle_id": cycle_id,
                "updated_since": updated_since,
                "priority": priority,
                "risk": risk,
                "label": label,
                "due_before": due_before,
                "overdue": overdue,
                "needs_human": needs_human,
                # The backlog (M8 V56, KAN-977): derived (backlog=true → no cycle)
                # + the stored, independent "deliberately parked" flag.
                "backlog": backlog,
                "parked": parked,
                "assignee": assignee,
                # Free-text full-text search over title+description (M5 V15).
                "q": q,
                "sort": sort,
                "limit": limit,
                "cursor": cursor,
            }
        )
        response = self._request("GET", "/cards", params=params)
        result: dict[str, Any] = {"cards": response.json()}
        # The keyset pagination cursor for the next page rides a header (V3).
        next_cursor = response.headers.get("X-Next-Cursor")
        if next_cursor:
            result["next_cursor"] = next_cursor
        # Selectors from an ids=/refs= batch read that matched nothing (issue #254).
        # Lifted out of its header into the envelope, and only when non-empty, so a
        # caller sees the miss without having to know the endpoint reports in headers.
        unresolved = response.headers.get("X-Unresolved-Selectors")
        if unresolved:
            result["unresolved"] = unresolved.split(",")
        return result

    def list_epics(self, *, board_id: int | None = None) -> dict[str, Any]:
        params = _clean({"board_id": board_id})
        return {"epics": self._request("GET", "/epics", params=params).json()}

    def get_card(self, card_id: int) -> dict[str, Any]:
        return self._request("GET", f"/cards/{card_id}").json()

    def get_epic(self, epic_id: int) -> dict[str, Any]:
        return self._request("GET", f"/epics/{epic_id}").json()

    # --- writes -------------------------------------------------------------

    def create_card(
        self,
        title: str,
        *,
        board_id: int | None = None,
        description: str | None = None,
        column: str | None = None,
        story_points: int | None = None,
        assignee: str | None = None,
        epic_id: int | None = None,
        cycle_id: int | None = None,
        priority: str | None = None,
        risk: str | None = None,
        acceptance: list[dict[str, Any]] | None = None,
        due_date: str | None = None,
        label_ids: list[int] | None = None,
        parked: bool | None = None,
    ) -> dict[str, Any]:
        payload = _clean(
            {
                "board_id": board_id,
                "title": title,
                "description": description,
                "column": column,
                "story_points": story_points,
                "assignee": assignee,
                "epic_id": epic_id,
                "cycle_id": cycle_id,
                "priority": priority,
                # PAN-266 / PAN-265: risk tier (omitted → the board's default) and the
                # acceptance checklist, a list of {"text", "status"?} objects.
                "risk": risk,
                "acceptance": acceptance,
                "due_date": due_date,
                "label_ids": label_ids,
                # Deliberately-parked flag (M8 V56, KAN-977); omitted → server default false.
                "parked": parked,
            }
        )
        return self._request("POST", "/cards", json=payload).json()

    def create_cards(self, cards: list[dict[str, Any]]) -> dict[str, Any]:
        """Batch-create stories: loop ``create_card`` for each dict in ``cards``
        (a warm-connection convenience for filing a whole epic's worth of stories
        in one call — the shared client's cold-start retry only bites the first
        request). Each dict takes the same fields as ``create_card`` (``title``
        required; optional ``board_id``/``description``/``column``/``story_points``/
        ``assignee``/``epic_id``). Returns ``{"created": [<card>, ...]}``.

        **Fail-fast, not atomic:** on the first error the exception propagates and
        cards created before it **stay created** (no rollback — there is no batch
        endpoint; ADR 0007 last-write-wins). Order is preserved.
        """
        created = [self.create_card(**card) for card in cards]
        return {"created": created}

    def create_epic(
        self,
        name: str,
        *,
        board_id: int | None = None,
        description: str | None = None,
        target_date: str | None = None,
        lead: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        payload = _clean(
            {
                "board_id": board_id,
                "name": name,
                "description": description,
                # Project fields (V31, KAN-295): target_date (ISO-8601) + lead.
                "target_date": target_date,
                "lead": lead,
                # Epic colour (M8 V63, KAN-984) — a palette token or hex; omit for
                # no colour, same as omitting on the raw API.
                "color": color,
            }
        )
        return self._request("POST", "/epics", json=payload).json()

    def update_epic(
        self,
        epic_id: int,
        *,
        name: str | None = None,
        description: str | None = None,
        target_date: str | None = None,
        lead: str | None = None,
        color: str | None = None,
    ) -> dict[str, Any]:
        """Edit an epic. Like ``update_cycle``, ``None`` means *omit* here (``_clean``
        drops it), so clearing ``target_date``/``lead``/``color`` to null is not
        reachable through this method — the same limitation every other optional
        field on this method already has, not a new one ``color`` introduces."""
        payload = _clean(
            {
                "name": name,
                "description": description,
                "target_date": target_date,
                "lead": lead,
                "color": color,
            }
        )
        return self._request("PATCH", f"/epics/{epic_id}", json=payload).json()

    def delete_epic(self, epic_id: int) -> dict[str, Any]:
        # 204 No Content — no body to parse.
        self._request("DELETE", f"/epics/{epic_id}")
        return {"deleted": epic_id}

    def update_card(
        self,
        card_id: int,
        *,
        title: str | None = None,
        description: str | None = None,
        story_points: int | None = None,
        assignee: str | None = None,
        epic_id: int | None = None,
        cycle_id: int | None = None,
        priority: str | None = None,
        risk: str | None = None,
        acceptance: list[dict[str, Any]] | None = None,
        dod_checked: list[int] | None = None,
        due_date: str | None = None,
        label_ids: list[int] | None = None,
        parked: bool | None = None,
    ) -> dict[str, Any]:
        payload = _clean(
            {
                "title": title,
                "description": description,
                "story_points": story_points,
                "assignee": assignee,
                "epic_id": epic_id,
                "cycle_id": cycle_id,
                "priority": priority,
                "risk": risk,
                # REPLACES the whole checklist ([] clears it); echo an item's ``id`` to
                # keep its mark. To mark a single item use ``mark_criterion``.
                "acceptance": acceptance,
                # REPLACES the board's Definition-of-Done item ids checked on the card.
                "dod_checked": dod_checked,
                "due_date": due_date,
                "label_ids": label_ids,
                # Mark/unmark deliberately parked (M8 V56, KAN-977); unlike the
                # other nullable fields here, `parked` has no "clear to null"
                # meaning, so `_clean` dropping None is exactly "omit = unchanged".
                "parked": parked,
            }
        )
        return self._request("PATCH", f"/cards/{card_id}", json=payload).json()

    def mark_criterion(self, card_id: int, item_id: int, status: str) -> dict[str, Any]:
        """Mark one acceptance criterion ``pass``/``fail``/``untested`` (PAN-265) without
        rewriting the rest of the checklist."""
        return self._request(
            "POST", f"/cards/{card_id}/acceptance/{item_id}", json={"status": status}
        ).json()

    def move_card(
        self, card_id: int, column: str, *, position: int | None = None
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"column": column}
        if position is not None:
            payload["position"] = position
        return self._request("POST", f"/cards/{card_id}/move", json=payload).json()

    def claim_card(self, card_id: int, assignee: str) -> dict[str, Any]:
        """Atomically 'pull' a card: move it to ``in_progress`` **and** set its
        ``assignee`` in one call. Composes the two existing endpoints — first
        ``move_card`` (column change), then ``update_card`` (field edit), since the
        move/edit split is deliberate (ADR 0005). Returns the resulting card (the
        PATCH response, reflecting both changes). Not transactional: if the PATCH
        fails after the move, the card stays moved but unassigned.
        """
        self.move_card(card_id, "in_progress")
        return self.update_card(card_id, assignee=assignee)

    def delete_card(self, card_id: int) -> dict[str, Any]:
        # 204 No Content — no body to parse.
        self._request("DELETE", f"/cards/{card_id}")
        return {"deleted": card_id}

    # --- card-to-card dependencies (KAN-28 API / KAN-31 adapter) ------------

    def add_dependency(self, card_id: int, blocker_id: int) -> dict[str, Any]:
        """Record that card ``card_id`` is **blocked-by** ``blocker_id`` (insert the
        edge ``blocker_id → card_id``). Returns the now-blocked card with its
        refreshed ``blocked_by`` / ``blocks`` arrays."""
        return self._request(
            "POST", f"/cards/{card_id}/dependencies", json={"blocker_id": blocker_id}
        ).json()

    def remove_dependency(self, card_id: int, blocker_id: int) -> dict[str, Any]:
        """Remove the ``blocker_id → card_id`` edge (card ``card_id`` is no longer
        blocked-by ``blocker_id``). Returns the card with refreshed dependency
        arrays (the DELETE responds with the card body, not 204)."""
        return self._request(
            "DELETE", f"/cards/{card_id}/dependencies/{blocker_id}"
        ).json()

    def list_dependencies(self, card_id: int) -> dict[str, Any]:
        """List a card's dependency edges. There is no dedicated endpoint — the
        API surfaces ``blocked_by`` / ``blocks`` on the card itself — so this reads
        the card (``GET /cards/{id}``) and shapes just its dependency arrays:
        ``{"card_id": id, "blocked_by": [...], "blocks": [...]}``.
        ``blocked_by`` = ids that block this card; ``blocks`` = ids it blocks."""
        card = self.get_card(card_id)
        return {
            "card_id": card_id,
            "blocked_by": card.get("blocked_by", []),
            "blocks": card.get("blocks", []),
        }

    # --- card work-links (KAN-32 API / KAN-34 adapter) ----------------------

    def add_link(
        self, card_id: int, label: str | None, url: str, *, kind: str | None = None
    ) -> dict[str, Any]:
        """Attach a work-link (``label`` + ``url`` — e.g. a PR URL, branch, or CI
        run) to card ``card_id``. Returns the card with its refreshed ``links``
        array (the POST responds with the card body, not 204).

        ``kind`` (PAN-267) marks it as evidence — ``pr``, ``ci_run``, ``screenshot``,
        ``recording``, ``note`` or ``artifact`` (a Kaya note, a Cuttlefish run); then
        ``label`` may be ``None`` and defaults to the kind. Omitted → a plain ``link``."""
        payload = _clean({"label": label, "url": url, "kind": kind})
        return self._request("POST", f"/cards/{card_id}/links", json=payload).json()

    def add_verdict(
        self,
        card_id: int,
        verdict: str,
        *,
        summary: str | None = None,
        evidence_ids: list[int] | None = None,
    ) -> dict[str, Any]:
        """Record a reviewer verdict — ``pass``/``fail``/``needs_po`` — on a card
        (PAN-268). Append-only; ``evidence_ids`` are link ids already on the card."""
        payload = _clean(
            {"verdict": verdict, "summary": summary, "evidence_ids": evidence_ids}
        )
        return self._request("POST", f"/cards/{card_id}/verdicts", json=payload).json()

    def remove_link(self, card_id: int, link_id: int) -> dict[str, Any]:
        """Detach work-link ``link_id`` from card ``card_id``. Returns the card with
        its refreshed ``links`` array (the DELETE responds with the card body, not
        204)."""
        return self._request("DELETE", f"/cards/{card_id}/links/{link_id}").json()

    # --- card notes / comments (KAN-33 API / KAN-34 adapter) ----------------

    def add_comment(self, card_id: int, body: str) -> dict[str, Any]:
        """Post a note to card ``card_id``. Returns the created comment (id, body,
        author_id, created_at). The author is the acting principal, never the
        body."""
        return self._request(
            "POST", f"/cards/{card_id}/comments", json={"body": body}
        ).json()

    def edit_comment(self, card_id: int, comment_id: int, body: str) -> dict[str, Any]:
        """Replace the body of **your own** note ``comment_id`` on card ``card_id``.
        Returns the updated comment. 404 if it isn't on that card, 403 if someone
        else wrote it."""
        return self._request(
            "PATCH", f"/cards/{card_id}/comments/{comment_id}", json={"body": body}
        ).json()

    def delete_comment(self, card_id: int, comment_id: int) -> dict[str, Any]:
        """Delete **your own** note ``comment_id`` (hard delete). 204 No Content, so
        returns ``{"deleted": comment_id}`` like ``delete_card``."""
        self._request("DELETE", f"/cards/{card_id}/comments/{comment_id}")
        return {"deleted": comment_id}

    def list_comments(self, card_id: int) -> dict[str, Any]:
        """List a card's notes, oldest-first (creation order). Returns
        ``{"comments": [<comment>, ...]}``."""
        return {"comments": self._request("GET", f"/cards/{card_id}/comments").json()}

    # --- board labels (M5 V11 API / KAN-244 adapter) ------------------------

    def list_labels(self, board_id: int) -> dict[str, Any]:
        """List a board's labels (id, name, color, usage_count), oldest-first.
        Returns ``{"labels": [<label>, ...]}``.

        ``usage_count`` (V61, KAN-982) is how many cards carry the label — present
        here and **only** here; the labels nested under a card read do not carry it."""
        return {
            "labels": self._request("GET", f"/boards/{board_id}/labels").json()
        }

    def create_label(
        self, board_id: int, name: str, color: str, *, emoji: str | None = None
    ) -> dict[str, Any]:
        """Create a board-scoped label (``name`` + ``color`` — e.g. a hex string).
        ``emoji`` (M8 V64, KAN-985) is an optional single grapheme cluster — a
        second, independent visual dimension from colour — omitted for no emoji.
        Returns the created label. The label can then be attached to cards on that
        board via ``label_ids`` on create/update."""
        payload = _clean({"name": name, "color": color, "emoji": emoji})
        return self._request(
            "POST", f"/boards/{board_id}/labels", json=payload
        ).json()

    def update_label(
        self,
        label_id: int,
        *,
        name: str | None = None,
        color: str | None = None,
        emoji: str | None = None,
    ) -> dict[str, Any]:
        """Rename, recolour, and/or re-emoji a label by id (V61, KAN-982; ``emoji``
        added M8 V64, KAN-985). Only the arguments you pass are sent, so
        ``update_label(3, color="#0ea5e9")`` leaves the name alone. Returns the
        updated label.

        This is the non-destructive edit: unlike :meth:`delete_label` the label keeps
        every card attachment. ``name``/``color`` are not clearable — a label with no
        name or no colour cannot render — so for those two ``None`` means "not sent",
        never "clear". ``emoji`` genuinely IS clearable on the raw API (unlike
        name/color), but this method still drops it when ``None`` like every other
        optional field here — the same limitation ``update_epic`` documents for its
        own clearable fields."""
        payload = {
            k: v
            for k, v in (("name", name), ("color", color), ("emoji", emoji))
            if v is not None
        }
        return self._request(
            "PATCH", f"/labels/{label_id}", json=payload
        ).json()

    # --- board columns (ADR 0029, PAN-253) ------------------------------------

    def list_columns(self, board_id: int, *, archived: bool = False) -> dict[str, Any]:
        """A board's columns in order: ``{"columns": [{key, name, category, position, color,
        wip_limit, wip_strict, card_count}, ...]}``. ``archived=True`` adds archived ones."""
        params = {"archived": "true"} if archived else None
        return {
            "columns": self._request(
                "GET", f"/boards/{board_id}/columns", params=params
            ).json()
        }

    def create_column(self, board_id: int, fields: dict[str, Any]) -> dict[str, Any]:
        """Add a column: ``name`` and ``category`` (todo/active/done) are required; ``key``,
        ``color``, ``wip_limit``, ``wip_strict`` optional."""
        return self._request("POST", f"/boards/{board_id}/columns", json=fields).json()

    def update_column(self, board_id: int, key: str, fields: dict[str, Any]) -> dict[str, Any]:
        """PATCH one column. ``fields`` is sent as-is, so an explicit ``None`` clears
        ``color`` or ``wip_limit``; ``position`` is the 0-based index among live columns."""
        return self._request("PATCH", f"/boards/{board_id}/columns/{key}", json=fields).json()

    def delete_column(
        self, board_id: int, key: str, *, move_to: str | None = None
    ) -> dict[str, Any]:
        """Archive a column. One that holds cards needs ``move_to`` (another live key)."""
        params = {"move_to": move_to} if move_to else None
        return self._request(
            "DELETE", f"/boards/{board_id}/columns/{key}", params=params
        ).json()

    def set_columns(self, board_id: int, columns: list[dict[str, Any]]) -> dict[str, Any]:
        """Replace the board's whole ordered column set in one call. An item with a ``key``
        edits that column, one without is new, and a live column left out is archived (refused
        while it holds cards)."""
        return {
            "columns": self._request(
                "PUT", f"/boards/{board_id}/columns", json=columns
            ).json()
        }

    def delete_label(self, label_id: int) -> dict[str, Any]:
        """Delete a label by id; it detaches from every card that carried it (ON
        DELETE CASCADE). 204 No Content — no body to parse."""
        self._request("DELETE", f"/labels/{label_id}")
        return {"deleted": label_id}

    # --- dispatch + fleet-safe claim (M5 V12 API / KAN-245 adapter) ---------

    def dispatch(
        self,
        board_id: int,
        *,
        assignee: str | None = None,
        label: int | None = None,
        priority: str | None = None,
    ) -> dict[str, Any]:
        """Atomically claim the next ready-to-work card on ``board_id`` (M5 V12):
        the API selects the next unblocked ``todo`` card (``priority`` DESC then
        position), assigns it (``assignee``, else the caller), and moves it to
        ``in_progress`` in one ``FOR UPDATE SKIP LOCKED`` transaction — so a whole
        fleet can dispatch at once and never collide. ``label``/``priority`` narrow
        the selection (``priority`` is a *minimum*). Returns ``{"card": <card>}``,
        or ``{"card": None}`` when nothing is ready (the API's 204)."""
        payload = _clean({"assignee": assignee, "label": label, "priority": priority})
        response = self._request("POST", f"/boards/{board_id}/dispatch", json=payload)
        # 204 No Content = nothing ready; it has no body to parse.
        if response.status_code == 204:
            return {"card": None}
        return {"card": response.json()}

    def next_ready(
        self,
        board_id: int,
        *,
        label: int | None = None,
        priority: str | None = None,
    ) -> dict[str, Any]:
        """Peek at the next ready-to-work card on ``board_id`` **without** claiming
        it (M5 V12) — the same selection as ``dispatch`` but read-only. Returns
        ``{"card": <card>}``, or ``{"card": None}`` when nothing is ready (204)."""
        params = _clean({"label": label, "priority": priority})
        response = self._request("GET", f"/boards/{board_id}/next", params=params)
        if response.status_code == 204:
            return {"card": None}
        return {"card": response.json()}

    # --- needs-human handoff (M5 V13 API / KAN-246 adapter) -----------------

    def flag_needs_human(
        self,
        card_id: int,
        *,
        attention_note: str | None = None,
        decision: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Flag card ``card_id`` as needing a human, with an optional
        ``attention_note`` describing the ask. Returns the updated card
        (``needs_human=true``). Records an ``attention`` activity event."""
        payload = _clean({"attention_note": attention_note, "decision": decision})
        return self._request(
            "POST", f"/cards/{card_id}/needs-human", json=payload
        ).json()

    def resolve_card(
        self, card_id: int, *, answer: str | None = None, note: str | None = None
    ) -> dict[str, Any]:
        """Clear the needs-human flag on card ``card_id`` (``needs_human=false``,
        note cleared). Returns the updated card. Records a ``resolved`` activity
        event. The resolution channel for the agent is the card's comments.

        A card carrying a pending decision (PAN-270) is answered instead: pass
        ``answer`` (one of its options) and optionally ``note`` (posted as a comment)."""
        body = _clean({"answer": answer, "note": note})
        return self._request("POST", f"/cards/{card_id}/resolve", json=body or None).json()

    # --- fleet reporting / metrics (M5 V17 API / KAN-250 adapter) -----------

    def board_metrics(
        self,
        board_id: int,
        *,
        since: str | None = None,
        window: str | None = None,
    ) -> dict[str, Any]:
        """Fetch derived flow metrics for ``board_id`` (M5 V17): throughput, cycle
        time, aging WIP, and a per-assignee breakdown — all computed from the
        activity feed + card timestamps (no stored metric). ``since`` (an ISO-8601
        timestamp) or ``window`` (``7d``/``24h``/``30m``) bound the period; omit
        both for all time. Returns the metrics object as-is."""
        params = _clean({"since": since, "window": window})
        return self._request("GET", f"/boards/{board_id}/metrics", params=params).json()

    def list_activity(
        self,
        board_id: int,
        *,
        limit: int | None = None,
        cursor: str | None = None,
        actor: str | None = None,
        action: str | None = None,
    ) -> dict[str, Any]:
        """Fetch ``board_id``'s activity feed (KAN-18), newest-first — one row per
        successful create / update / delete / move of a card, epic or board.
        Optional filters (M5 V16, KAN-249, AND-ed): ``actor`` (exact match on an
        actor's email / agent handle) and ``action`` (the action verb, e.g.
        created/updated/deleted/moved/restored). Paginate with ``limit``; when a
        full page is returned the next page's cursor rides the ``X-Next-Cursor``
        header, surfaced as ``next_cursor`` and echoed back as ``cursor``. Returns
        ``{"activity": [...], "next_cursor"?: str}``."""
        params = _clean(
            {
                "limit": limit,
                "cursor": cursor,
                "actor": actor,
                "action": action,
            }
        )
        response = self._request(
            "GET", f"/boards/{board_id}/activity", params=params
        )
        result: dict[str, Any] = {"activity": response.json()}
        next_cursor = response.headers.get("X-Next-Cursor")
        if next_cursor:
            result["next_cursor"] = next_cursor
        return result

    # --- notification inbox (V37 API / KAN-301 adapter) ---------------------

    def list_notifications(self, *, unread: bool | None = None) -> dict[str, Any]:
        """List the caller's own notifications (V37, KAN-301), newest-first — inbox
        items for events a human shouldn't miss (``needs_human`` / ``blocked`` /
        ``ci_failed`` / ``assigned``). ``unread=True`` returns only the unread ones;
        omit (or ``None``) for all. Owner-scoped by the API (you only see your own).
        Poll/pull only (ADR 0007). Returns ``{"notifications": [<notification>, ...]}``."""
        params = _clean({"unread": unread})
        return {
            "notifications": self._request(
                "GET", "/notifications", params=params
            ).json()
        }

    def mark_notification_read(self, notification_id: int) -> dict[str, Any]:
        """Mark one of your notifications read (stamp ``read_at``); idempotent —
        re-marking leaves the timestamp untouched. 404 if it doesn't exist or isn't
        yours. Returns the updated notification."""
        return self._request(
            "PATCH", f"/notifications/{notification_id}"
        ).json()

    # --- saved views (M5 V14 API / KAN-247 adapter) -------------------------

    def list_views(self, board_id: int) -> dict[str, Any]:
        """List a board's saved views (id, name, query), oldest-first. Returns
        ``{"views": [<view>, ...]}``. Each view's ``query`` is the filter+sort
        grammar; pass it (spread) as ``list_cards`` kwargs to reproduce its set."""
        return {
            "views": self._request("GET", f"/boards/{board_id}/views").json()
        }

    def create_view(
        self, board_id: int, name: str, query: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Create a saved view on ``board_id`` — a ``name`` and a ``query`` (the
        structured filter+sort grammar, e.g. ``{"priority": "high", "sort":
        "-priority"}``; omit/``{}`` for an unfiltered view). Returns the created
        view (with its stored ``query``)."""
        payload = {"name": name, "query": query or {}}
        return self._request(
            "POST", f"/boards/{board_id}/views", json=payload
        ).json()

    def get_view(self, board_id: int, view_id: int) -> dict[str, Any]:
        """Fetch one saved view on ``board_id`` by id. 404 if it doesn't exist or
        isn't on that board."""
        return self._request("GET", f"/boards/{board_id}/views/{view_id}").json()

    def delete_view(self, board_id: int, view_id: int) -> dict[str, Any]:
        """Delete a saved view on ``board_id``. 204 No Content — no body to parse."""
        self._request("DELETE", f"/boards/{board_id}/views/{view_id}")
        return {"deleted": view_id}

    # --- batch update + card templates (M5 V19 API / KAN-252 adapter) -------

    def update_cards(self, updates: list[dict[str, Any]]) -> dict[str, Any]:
        """Batch-update several cards **atomically** in one server call — hand it a
        list of ``{"id": <id>, ...fields}`` dicts, each taking the same field edits
        as ``update_card`` (title/description/story_points/assignee/epic_id/priority/
        due_date/label_ids; **not** column/position — those stay on ``move_card``).
        Unlike ``create_cards`` (a client-side loop), this hits ``PATCH /cards/batch``,
        so it is **all-or-nothing**: any missing id 404s and no card changes. Returns
        ``{"updated": [<card>, ...]}`` in request order."""
        updated = self._request("PATCH", "/cards/batch", json=updates).json()
        return {"updated": updated}

    def list_templates(self, board_id: int) -> dict[str, Any]:
        """List a board's card templates (id, name, cards), oldest-first. Returns
        ``{"templates": [<template>, ...]}``."""
        return {
            "templates": self._request(
                "GET", f"/boards/{board_id}/templates"
            ).json()
        }

    def create_template(
        self, board_id: int, name: str, cards: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """Create a card template on ``board_id`` — a ``name`` and a non-empty
        ``cards`` list (each a card payload: ``title`` required; optional
        description/column/story_points/assignee/epic_id/priority/due_date/label_ids).
        Returns the created template."""
        payload = {"name": name, "cards": cards}
        return self._request(
            "POST", f"/boards/{board_id}/templates", json=payload
        ).json()

    def get_template(self, board_id: int, template_id: int) -> dict[str, Any]:
        """Fetch one card template on ``board_id`` by id. 404 if it doesn't exist or
        isn't on that board."""
        return self._request(
            "GET", f"/boards/{board_id}/templates/{template_id}"
        ).json()

    def delete_template(self, board_id: int, template_id: int) -> dict[str, Any]:
        """Delete a card template on ``board_id``. 204 No Content — no body."""
        self._request("DELETE", f"/boards/{board_id}/templates/{template_id}")
        return {"deleted": template_id}

    def apply_template(self, board_id: int, template_id: int) -> dict[str, Any]:
        """Seed a plan in one call: instantiate a template's cards on ``board_id``
        (atomic, one transaction server-side). Returns ``{"created": [<card>, ...]}``
        in template order."""
        created = self._request(
            "POST", f"/boards/{board_id}/templates/{template_id}/apply"
        ).json()
        return {"created": created}

    # --- cycles / iterations (V33 API / KAN-297 adapter) --------------------

    def list_cycles(
        self, board_id: int, *, planning_interval_id: int | None = None
    ) -> dict[str, Any]:
        """List a board's cycles (id, name, starts_on, ends_on), oldest-first.
        Returns ``{"cycles": [<cycle>, ...]}``. Use a cycle's id as the ``cycle_id``
        filter on ``list_cards`` or when assigning a card via ``update_card``.
        Optional ``planning_interval_id`` narrows to the cycles belonging to one
        planning interval (M8 V57, KAN-978)."""
        params = _clean({"planning_interval_id": planning_interval_id})
        return {
            "cycles": self._request(
                "GET", f"/boards/{board_id}/cycles", params=params
            ).json()
        }

    def create_cycle(
        self,
        board_id: int,
        name: str,
        *,
        starts_on: str | None = None,
        ends_on: str | None = None,
        planning_interval_id: int | None = None,
    ) -> dict[str, Any]:
        """Create a cycle (a time-boxed iteration) on ``board_id`` — a ``name``,
        optional ISO-8601 ``starts_on`` / ``ends_on`` bounds, and an optional
        ``planning_interval_id`` (M8 V57, KAN-978) grouping it one level up.
        Returns the created cycle; assign cards to it via
        ``update_card(card_id, cycle_id=...)``."""
        payload = _clean(
            {
                "name": name,
                "starts_on": starts_on,
                "ends_on": ends_on,
                "planning_interval_id": planning_interval_id,
            }
        )
        return self._request(
            "POST", f"/boards/{board_id}/cycles", json=payload
        ).json()

    def get_cycle(self, board_id: int, cycle_id: int) -> dict[str, Any]:
        """Fetch one cycle on ``board_id`` by id. 404 if it doesn't exist or isn't
        on that board."""
        return self._request(
            "GET", f"/boards/{board_id}/cycles/{cycle_id}"
        ).json()

    def update_cycle(
        self,
        board_id: int,
        cycle_id: int,
        *,
        name: str | None = None,
        starts_on: str | None = None,
        ends_on: str | None = None,
        planning_interval_id: int | None = None,
    ) -> dict[str, Any]:
        """Rename a cycle on ``board_id`` and/or correct its bounds (V55, KAN-976),
        and/or (re)assign its planning interval (M8 V57, KAN-978).

        Only the arguments actually passed are sent (``_clean``), so this is a
        partial edit and the cycle keeps every card assigned to it — unlike
        ``delete_cycle``, which detaches them. 404 if the cycle isn't on that board.

        Like every other ``update_*`` here, ``None`` means *omit*, so the API's
        ability to **clear** ``starts_on``/``ends_on``/``planning_interval_id``
        with an explicit ``null`` is not reachable through this method — the same
        limitation ``update_epic`` has for ``target_date``, and deliberately not
        special-cased for one field."""
        payload = _clean(
            {
                "name": name,
                "starts_on": starts_on,
                "ends_on": ends_on,
                "planning_interval_id": planning_interval_id,
            }
        )
        return self._request(
            "PATCH", f"/boards/{board_id}/cycles/{cycle_id}", json=payload
        ).json()

    def delete_cycle(self, board_id: int, cycle_id: int) -> dict[str, Any]:
        """Delete a cycle on ``board_id`` (its cards are detached, not deleted).
        204 No Content — no body to parse."""
        self._request("DELETE", f"/boards/{board_id}/cycles/{cycle_id}")
        return {"deleted": cycle_id}

    def cycle_metrics(self, board_id: int, cycle_id: int) -> dict[str, Any]:
        """Fetch derived burndown / velocity metrics for a cycle (V34): committed
        vs completed (stories + points), velocity (completed points), and a per-day
        burndown over the cycle's ``starts_on``..``ends_on`` window — all computed
        from the cycle's card state + activity feed (no stored metric). 404 if the
        cycle doesn't exist or isn't on ``board_id``. Returns the metrics as-is."""
        return self._request(
            "GET", f"/boards/{board_id}/cycles/{cycle_id}/metrics"
        ).json()

    def generate_cycles(
        self,
        board_id: int,
        *,
        start: str,
        length_days: int,
        count: int,
        name_template: str,
        planning_interval_id: int | None = None,
    ) -> dict[str, Any]:
        """Generate ``count`` back-to-back cycles on ``board_id`` in one call
        (M8 V58, KAN-979) — pure convenience over ``create_cycle``. ``start`` is an
        ISO-8601 date; ``name_template`` interpolates 1-indexed ``{n}``
        (``"Sprint {n}"`` → ``Sprint 1``, ``Sprint 2``, ...). All-or-nothing: a
        generated window overlapping an existing dated cycle on the board is a
        ``422`` naming the collision, and none are created. Returns
        ``{"cycles": [<cycle>, ...]}`` in generation order — the same envelope key
        ``list_cycles`` uses, since these ARE cycles (not the ``"created"`` card
        envelope ``apply_template``/``create_cards`` use)."""
        payload = _clean(
            {
                "start": start,
                "length_days": length_days,
                "count": count,
                "name_template": name_template,
                "planning_interval_id": planning_interval_id,
            }
        )
        created = self._request(
            "POST", f"/boards/{board_id}/cycles/generate", json=payload
        ).json()
        return {"cycles": created}

    def close_cycle(
        self, board_id: int, cycle_id: int, *, rollover_to: int | None
    ) -> dict[str, Any]:
        """Close a cycle explicitly on ``board_id`` (M8 V59, KAN-980): stamps
        ``closed_at`` and freezes the committed/completed snapshot ``cycle_metrics``
        reports afterward, then moves every card still in the cycle and not
        ``done`` to ``rollover_to`` — another **open** cycle on the same board — or
        the backlog when ``rollover_to`` is ``None`` (``422`` if the target is
        closed, cross-board, itself, or doesn't exist).

        Unlike every other ``update_*``/create method here, ``rollover_to`` is
        **required, not optional** — the API distinguishes "moved to the backlog"
        (``null``) from "omitted", so this method sends it unconditionally rather
        than filtering it through ``_clean`` the way an optional field would be.

        ``409`` if the cycle is already closed. Returns
        ``{"cycle_id": <id>, "closed_at": ..., "rolled_over_count": ..., "rollover_to": ...}``
        — ``cycle_id`` is added by this adapter (the API response only reports what
        moved) so a caller/renderer doesn't have to thread the id through separately."""
        body = self._request(
            "POST",
            f"/boards/{board_id}/cycles/{cycle_id}/close",
            json={"rollover_to": rollover_to},
        ).json()
        return {"cycle_id": cycle_id, **body}

    # --- planning intervals (M8 V57 API / KAN-978 adapter) -------------------
    # Structurally identical to the cycle methods above, field for field.

    def list_planning_intervals(self, board_id: int) -> dict[str, Any]:
        """List a board's planning intervals (id, name, starts_on, ends_on),
        oldest-first. Returns ``{"planning_intervals": [<pi>, ...]}``. Use a
        planning interval's id as ``planning_interval_id`` when creating or
        updating a cycle."""
        return {
            "planning_intervals": self._request(
                "GET", f"/boards/{board_id}/planning-intervals"
            ).json()
        }

    def create_planning_interval(
        self,
        board_id: int,
        name: str,
        *,
        starts_on: str | None = None,
        ends_on: str | None = None,
    ) -> dict[str, Any]:
        """Create a planning interval (a grouping one level above the cycle) on
        ``board_id`` — a ``name`` and optional ISO-8601 ``starts_on`` / ``ends_on``
        bounds. Returns the created planning interval; assign cycles to it via
        ``update_cycle(board_id, cycle_id, planning_interval_id=...)``."""
        payload = _clean({"name": name, "starts_on": starts_on, "ends_on": ends_on})
        return self._request(
            "POST", f"/boards/{board_id}/planning-intervals", json=payload
        ).json()

    def get_planning_interval(self, board_id: int, planning_interval_id: int) -> dict[str, Any]:
        """Fetch one planning interval on ``board_id`` by id. 404 if it doesn't
        exist or isn't on that board."""
        return self._request(
            "GET", f"/boards/{board_id}/planning-intervals/{planning_interval_id}"
        ).json()

    def update_planning_interval(
        self,
        board_id: int,
        planning_interval_id: int,
        *,
        name: str | None = None,
        starts_on: str | None = None,
        ends_on: str | None = None,
    ) -> dict[str, Any]:
        """Rename a planning interval on ``board_id`` and/or correct its bounds.

        Only the arguments actually passed are sent (``_clean``), so this is a
        partial edit and the planning interval keeps every cycle assigned to it —
        unlike ``delete_planning_interval``, which detaches them. 404 if it isn't
        on that board."""
        payload = _clean({"name": name, "starts_on": starts_on, "ends_on": ends_on})
        return self._request(
            "PATCH",
            f"/boards/{board_id}/planning-intervals/{planning_interval_id}",
            json=payload,
        ).json()

    def delete_planning_interval(
        self, board_id: int, planning_interval_id: int
    ) -> dict[str, Any]:
        """Delete a planning interval on ``board_id`` (its member cycles are
        detached, not deleted). 204 No Content — no body to parse."""
        self._request(
            "DELETE", f"/boards/{board_id}/planning-intervals/{planning_interval_id}"
        )
        return {"deleted": planning_interval_id}

    def planning_interval_metrics(
        self, board_id: int, planning_interval_id: int
    ) -> dict[str, Any]:
        """Fetch the rolled-up committed/completed/velocity metrics across a
        planning interval's member cycles (M8 V57, KAN-978): a **sum**, not a
        series — no ``burndown`` field, unlike ``cycle_metrics``. 404 if the
        planning interval doesn't exist or isn't on ``board_id``. Returns the
        metrics as-is."""
        return self._request(
            "GET",
            f"/boards/{board_id}/planning-intervals/{planning_interval_id}/metrics",
        ).json()
