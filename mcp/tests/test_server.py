"""Smoke tests for the MCP server wiring + board-scoping (V10)."""
from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from pandan_client import PandanClient

# The expected tool-name set is the V49 freeze, and it lives in exactly one place:
# ``tests/test_schema.py``. Bare tool names are the Python function names, which the
# rebrand does NOT touch — the agent-visible identifier is ``mcp__<server>__<tool>``
# and the ``<server>`` part comes from the client's ``mcpServers`` key in
# ``.mcp.json`` (V40 changed it ``kanban`` → ``pandan``), which is not visible from
# inside the server.
from test_schema import FROZEN_TOOLS as EXPECTED_TOOLS

from pandan_mcp import server
from pandan_mcp.server import mcp


def _tools():
    return asyncio.run(mcp.list_tools())


def test_server_advertises_exactly_the_expected_tools():
    assert {tool.name for tool in _tools()} == EXPECTED_TOOLS


def test_every_tool_has_a_description_and_schema():
    for tool in _tools():
        assert tool.description, f"{tool.name} is missing a description"
        assert tool.input_schema, f"{tool.name} is missing an input schema"


def test_create_card_schema_marks_title_required():
    create_card = next(t for t in _tools() if t.name == "create_card")
    assert create_card.input_schema["required"] == ["title"]


# --- board-scoping default resolution (V10) --------------------------------


def _stub_client(monkeypatch, default_board_id):
    """Point the server's lazily-built client at a MockTransport and set the
    PANDAN_BOARD_ID default, capturing the outgoing request."""
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["params"] = dict(request.url.params)
        seen["content"] = request.content
        return httpx.Response(201, json={"id": 1})

    client = PandanClient("http://test", transport=httpx.MockTransport(handler))
    monkeypatch.setattr(server, "_client", client)
    monkeypatch.setattr(server, "_session_board_id", default_board_id)
    return seen


def test_create_card_falls_back_to_default_board(monkeypatch):
    seen = _stub_client(monkeypatch, default_board_id=7)
    server.create_card("T")
    assert json.loads(seen["content"]) == {"board_id": 7, "title": "T"}


def test_per_call_board_id_overrides_the_default(monkeypatch):
    seen = _stub_client(monkeypatch, default_board_id=7)
    server.create_card("T", board_id=3)
    assert json.loads(seen["content"]) == {"board_id": 3, "title": "T"}


def test_no_board_id_and_no_session_board_is_refused(monkeypatch):
    """There is no default board: a call that names none must fail *before* any request
    rather than span every board (read) or land on the earliest one (create)."""
    seen = _stub_client(monkeypatch, default_board_id=None)
    for call in (
        lambda: server.list_cards(),
        lambda: server.list_epics(),
        lambda: server.create_card("T"),
        lambda: server.create_epic("E"),
        lambda: server.create_cards([{"title": "T"}]),
        lambda: server.list_labels(),
    ):
        with pytest.raises(ValueError, match="no default board"):
            call()
    assert seen == {}  # nothing was sent


def test_a_batch_read_by_canonical_ref_needs_no_board(monkeypatch):
    seen = _stub_client(monkeypatch, default_board_id=None)
    server.list_cards(refs="KAN-12")
    assert seen["params"] == {"refs": "KAN-12"}


def test_create_cards_fills_the_session_board_and_keeps_an_explicit_one(monkeypatch):
    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(201, json={"id": 1})

    monkeypatch.setattr(
        server, "_client", PandanClient("http://test", transport=httpx.MockTransport(handler))
    )
    monkeypatch.setattr(server, "_session_board_id", 7)
    server.create_cards([{"title": "a"}, {"title": "b", "board_id": 3}])
    assert [c["board_id"] for c in sent] == [7, 3]


# --- use_board: the stdio session's board (and why hosted refuses) -----------


def test_use_board_sets_the_session_board_after_verifying_it(monkeypatch):
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/boards/4")
        return httpx.Response(200, json={"id": 4, "key": "ENG", "name": "Eng"})

    monkeypatch.setattr(
        server, "_client", PandanClient("http://test", transport=httpx.MockTransport(handler))
    )
    monkeypatch.setattr(server, "_session_board_id", None)
    assert server.use_board(4)["key"] == "ENG"
    assert server._require_board(None) == 4
    assert server._require_board(9) == 9  # an explicit board_id still wins


def test_use_board_sets_nothing_for_a_board_you_cannot_see(monkeypatch):
    monkeypatch.setattr(
        server,
        "_client",
        PandanClient(
            "http://test",
            transport=httpx.MockTransport(lambda r: httpx.Response(403, json={"detail": "no"})),
        ),
    )
    monkeypatch.setattr(server, "_session_board_id", None)
    with pytest.raises(Exception):  # noqa: B017 - the client's own API error
        server.use_board(4)
    assert server._session_board_id is None


def test_the_hosted_transport_neither_sets_nor_honours_a_session_board(monkeypatch):
    """One hosted process serves every caller, so a module-level pick would leak one
    user's board into another's calls."""
    from pandan_mcp.request_auth import clear_request_token, set_request_token

    monkeypatch.setattr(server, "_session_board_id", 99)  # as if a stdio pick existed
    set_request_token("pandan_pat_hosted_caller")
    try:
        with pytest.raises(ValueError, match="hosted"):
            server.use_board(4)
        with pytest.raises(ValueError, match="no default board"):
            server._require_board(None)
        assert server._require_board(5) == 5
    finally:
        clear_request_token()
    assert server._session_board_id == 99  # untouched


# --- per-request client override for the hosted transport (KAN-1732) -------
#
# `_client_instance()` has two callers to satisfy from one function body: the
# stdio transport (`main()`), which wants the process-wide singleton it built
# from `PANDAN_TOKEN` once, and the hosted Streamable HTTP transport
# (`backend/app/mcp_host.py`), which must build a *fresh* client from
# whichever caller's own bearer `pandan_mcp.request_auth.set_request_token`
# stashed for this one request. These tests are the one place that contract
# is pinned from the MCP-server side (the request/response round trip through
# the actual bearer-auth middleware is covered in
# `backend/tests/integration/test_mcp_host.py`).


def test_client_instance_uses_the_per_request_override_when_present(monkeypatch):
    from pandan_mcp.config import Config
    from pandan_mcp.request_auth import clear_request_token, set_request_token

    # A pre-existing stdio singleton must NOT be reused once a hosted override
    # is present — reusing it would leak the stdio user's own token into a
    # completely different hosted caller's request.
    singleton = PandanClient("http://singleton-must-not-be-used")
    monkeypatch.setattr(server, "_client", singleton)
    monkeypatch.setattr(
        server, "load_config", lambda: Config(api_url="http://hosted", token=None)
    )

    set_request_token("pandan_pat_hosted_caller")
    try:
        client = server._client_instance()
    finally:
        clear_request_token()

    assert client is not singleton
    assert str(client._client.base_url) == "http://hosted/api/v1/"
    assert client._client.headers["Authorization"] == "Bearer pandan_pat_hosted_caller"


def test_client_instance_falls_back_to_the_stdio_singleton_with_no_override(monkeypatch):
    from pandan_mcp.request_auth import get_request_token

    singleton = PandanClient("http://singleton")
    monkeypatch.setattr(server, "_client", singleton)

    assert get_request_token() is None  # sanity: no leakage from a prior test
    assert server._client_instance() is singleton


# --- API errors reach the model (PAN-229) -----------------------------------
# The SDK shows the model only `Error executing tool <name>` for any exception that
# is not a ToolError, so a 404/403/422 used to be indistinguishable. These go through
# `mcp.call_tool` (the real SDK path), not the bare tool function, because the
# masking happens in the SDK and a direct call would pass either way.


def _call_tool_error(monkeypatch, status, detail, tool, args):
    import asyncio

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json={"detail": detail})

    client = server._McpClient("http://test", transport=httpx.MockTransport(handler))
    monkeypatch.setattr(server, "_client", client)
    monkeypatch.setattr(server, "_session_board_id", None)
    with pytest.raises(Exception) as excinfo:
        asyncio.run(server.mcp.call_tool(tool, args))
    return excinfo.value


@pytest.mark.parametrize(
    "status,detail,tool,args",
    [
        (404, "Comment not found", "edit_comment", {"card_id": 5, "comment_id": 9, "body": "x"}),
        (403, "you can only delete your own comments", "delete_comment",
         {"card_id": 5, "comment_id": 9}),
        (422, "body: Value error, body must not be empty", "add_comment",
         {"card_id": 5, "body": " "}),
    ],
)
def test_api_errors_carry_status_and_detail(monkeypatch, status, detail, tool, args):
    from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError

    err = _call_tool_error(monkeypatch, status, detail, tool, args)
    assert isinstance(err, ToolError) and not isinstance(err, UnexpectedToolError)
    assert str(err).startswith(f"Error executing tool {tool}: ")
    assert str(status) in str(err)
    assert detail in str(err)


@pytest.mark.parametrize(
    "tool,args,expect",
    [
        # PAN-230: `list_cards(limit=5)` with no board used to read as a bare
        # "Error executing tool list_cards" — the SDK withheld the plain ValueError.
        ("list_cards", {"limit": 5}, "board_id is required"),
        ("list_cards", {"limit": 5}, "list_boards"),
        ("list_cards", {"board_id": 5, "fields": ["nope"]}, "unknown field 'nope'"),
        ("use_board", {"board_id": 5}, "not available on the hosted transport"),
    ],
)
def test_caller_mistakes_are_shown_to_the_model(monkeypatch, tool, args, expect):
    import asyncio

    from mcp.server.mcpserver.exceptions import ToolError, UnexpectedToolError

    from pandan_mcp.request_auth import clear_request_token, set_request_token

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"cards": [{"id": 1, "title": "t"}]})

    client = server._McpClient("http://test", transport=httpx.MockTransport(handler))
    monkeypatch.setattr(server, "_client", client)
    monkeypatch.setattr(server, "_session_board_id", None)
    if tool == "use_board":
        set_request_token("pandan_pat_hosted")
    try:
        with pytest.raises(ToolError) as excinfo:
            asyncio.run(server.mcp.call_tool(tool, args))
    finally:
        clear_request_token()
    assert not isinstance(excinfo.value, UnexpectedToolError)
    assert expect in str(excinfo.value)


def test_non_api_crashes_stay_generic(monkeypatch):
    """Only *API* errors are anticipated; anything else is still withheld."""
    import asyncio

    def handler(request: httpx.Request) -> httpx.Response:
        raise RuntimeError("secret internal detail")

    client = server._McpClient("http://test", transport=httpx.MockTransport(handler))
    monkeypatch.setattr(server, "_client", client)
    with pytest.raises(Exception) as excinfo:
        asyncio.run(server.mcp.call_tool("delete_comment", {"card_id": 5, "comment_id": 9}))
    assert "secret internal detail" not in str(excinfo.value)


def test_both_client_paths_use_the_error_surfacing_client(monkeypatch):
    from pandan_mcp.config import Config
    from pandan_mcp.request_auth import clear_request_token, set_request_token

    monkeypatch.setattr(server, "_client", None)
    monkeypatch.setattr(
        server, "load_config", lambda: Config(api_url="http://x", token="pandan_pat_test")
    )
    assert isinstance(server._client_instance(), server._McpClient)  # stdio singleton
    set_request_token("pandan_pat_hosted")
    try:
        assert isinstance(server._client_instance(), server._McpClient)  # hosted
    finally:
        clear_request_token()


# --- dependency tools (KAN-31) ---------------------------------------------


def _capture_client(monkeypatch, response):
    """Point the server's client at a MockTransport returning ``response`` and
    capture the outgoing method/path/content."""
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["content"] = request.content
        return response

    client = PandanClient("http://test", transport=httpx.MockTransport(handler))
    monkeypatch.setattr(server, "_client", client)
    monkeypatch.setattr(server, "_session_board_id", None)
    return seen


def test_add_dependency_posts_blocker_id(monkeypatch):
    seen = _capture_client(
        monkeypatch, httpx.Response(201, json={"id": 5, "blocked_by": [2], "blocks": []})
    )
    out = server.add_dependency(5, 2)
    assert seen["method"] == "POST"
    assert seen["path"] == "/api/v1/cards/5/dependencies"
    assert json.loads(seen["content"]) == {"blocker_id": 2}
    assert out == {"id": 5, "blocked_by": [2], "blocks": []}


def test_remove_dependency_deletes_edge_path(monkeypatch):
    seen = _capture_client(
        monkeypatch, httpx.Response(200, json={"id": 5, "blocked_by": [], "blocks": []})
    )
    out = server.remove_dependency(5, 2)
    assert seen["method"] == "DELETE"
    assert seen["path"] == "/api/v1/cards/5/dependencies/2"
    assert out == {"id": 5, "blocked_by": [], "blocks": []}


def test_list_dependencies_shapes_card_arrays(monkeypatch):
    seen = _capture_client(
        monkeypatch,
        httpx.Response(200, json={"id": 5, "title": "T", "blocked_by": [2, 3], "blocks": [9]}),
    )
    out = server.list_dependencies(5)
    # Reads the card itself — no dedicated endpoint.
    assert seen["method"] == "GET"
    assert seen["path"] == "/api/v1/cards/5"
    assert out == {"card_id": 5, "blocked_by": [2, 3], "blocks": [9]}


# --- work-link + comment tools (KAN-34) ------------------------------------


def test_add_link_posts_label_and_url(monkeypatch):
    seen = _capture_client(
        monkeypatch,
        httpx.Response(201, json={"id": 5, "links": [{"id": 1, "label": "PR", "url": "u"}]}),
    )
    out = server.add_link(5, url="https://example/pr/1", label="PR")
    assert seen["method"] == "POST"
    assert seen["path"] == "/api/v1/cards/5/links"
    assert json.loads(seen["content"]) == {"label": "PR", "url": "https://example/pr/1"}
    assert out == {"id": 5, "links": [{"id": 1, "label": "PR", "url": "u"}]}


def test_remove_link_deletes_link_path(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(200, json={"id": 5, "links": []}))
    out = server.remove_link(5, 2)
    assert seen["method"] == "DELETE"
    assert seen["path"] == "/api/v1/cards/5/links/2"
    assert out == {"id": 5, "links": []}


def test_edit_comment_patches_body(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(200, json={"id": 3, "body": "new"}))
    out = server.edit_comment(5, 3, "new")
    assert seen["method"] == "PATCH"
    assert seen["path"] == "/api/v1/cards/5/comments/3"
    assert json.loads(seen["content"]) == {"body": "new"}
    assert out == {"id": 3, "body": "new"}


def test_delete_comment_returns_deleted_id(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(204))
    out = server.delete_comment(5, 3)
    assert seen["method"] == "DELETE"
    assert seen["path"] == "/api/v1/cards/5/comments/3"
    assert out == {"deleted": 3}


def test_add_comment_posts_body(monkeypatch):
    seen = _capture_client(
        monkeypatch, httpx.Response(201, json={"id": 3, "body": "hi", "author_id": None})
    )
    out = server.add_comment(5, "hi")
    assert seen["method"] == "POST"
    assert seen["path"] == "/api/v1/cards/5/comments"
    assert json.loads(seen["content"]) == {"body": "hi"}
    assert out == {"id": 3, "body": "hi", "author_id": None}


def test_list_comments_reads_and_wraps(monkeypatch):
    seen = _capture_client(
        monkeypatch, httpx.Response(200, json=[{"id": 3, "body": "hi"}])
    )
    out = server.list_comments(5)
    assert seen["method"] == "GET"
    assert seen["path"] == "/api/v1/cards/5/comments"
    assert out == {"comments": [{"id": 3, "body": "hi"}]}


# --- dispatch + next tools (M5 V12, KAN-245) -------------------------------


def test_dispatch_posts_to_board_dispatch(monkeypatch):
    seen = _capture_client(
        monkeypatch, httpx.Response(200, json={"id": 5, "column": "in_progress"})
    )
    out = server.dispatch(board_id=3, assignee="agent-7")
    assert seen["method"] == "POST"
    assert seen["path"] == "/api/v1/boards/3/dispatch"
    assert json.loads(seen["content"]) == {"assignee": "agent-7"}
    assert out == {"card": {"id": 5, "column": "in_progress"}}


def test_next_peeks_board_next(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(200, json={"id": 9, "column": "todo"}))
    out = server.next_ready(board_id=3, priority="high")
    assert seen["method"] == "GET"
    assert seen["path"] == "/api/v1/boards/3/next"
    assert out == {"card": {"id": 9, "column": "todo"}}


def test_dispatch_requires_a_board(monkeypatch):
    _capture_client(monkeypatch, httpx.Response(204))
    import pytest

    with pytest.raises(ValueError):
        server.dispatch()


# --- saved-view + sort tools (M5 V14, KAN-247) -----------------------------


def test_list_cards_passes_sort_and_assignee(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["params"] = dict(request.url.params)
        return httpx.Response(200, json=[])

    client = PandanClient("http://test", transport=httpx.MockTransport(handler))
    monkeypatch.setattr(server, "_client", client)
    monkeypatch.setattr(server, "_session_board_id", None)
    server.list_cards(board_id=3, sort="-priority", assignee="agent-7")
    assert seen["params"] == {"board_id": "3", "sort": "-priority", "assignee": "agent-7"}


def test_create_view_posts_name_and_query(monkeypatch):
    seen = _capture_client(
        monkeypatch,
        httpx.Response(201, json={"id": 1, "name": "mine", "query": {"assignee": "a"}}),
    )
    out = server.create_view("mine", {"assignee": "a"}, board_id=3)
    assert seen["method"] == "POST"
    assert seen["path"] == "/api/v1/boards/3/views"
    assert json.loads(seen["content"]) == {"name": "mine", "query": {"assignee": "a"}}
    assert out == {"id": 1, "name": "mine", "query": {"assignee": "a"}}


def test_create_view_defaults_query_to_empty(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(201, json={"id": 1}))
    server.create_view("all", board_id=3)
    assert json.loads(seen["content"]) == {"name": "all", "query": {}}


def test_list_views_reads_board_views(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(200, json=[{"id": 1}]))
    out = server.list_views(board_id=3)
    assert seen["method"] == "GET"
    assert seen["path"] == "/api/v1/boards/3/views"
    assert out == {"views": [{"id": 1}]}


def test_delete_view_deletes_path(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(204))
    out = server.delete_view(5, board_id=3)
    assert seen["method"] == "DELETE"
    assert seen["path"] == "/api/v1/boards/3/views/5"
    assert out == {"deleted": 5}


def test_view_tools_require_a_board(monkeypatch):
    _capture_client(monkeypatch, httpx.Response(200, json=[]))
    import pytest

    with pytest.raises(ValueError):
        server.list_views()
    with pytest.raises(ValueError):
        server.create_view("x")


# --- activity feed tool (M5 V16, KAN-261) ----------------------------------


def _capture_get(monkeypatch, response):
    """Point the server's client at a MockTransport returning ``response`` and
    capture the outgoing method/path/query-params."""
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["params"] = dict(request.url.params)
        return response

    client = PandanClient("http://test", transport=httpx.MockTransport(handler))
    monkeypatch.setattr(server, "_client", client)
    monkeypatch.setattr(server, "_session_board_id", None)
    return seen


def test_list_notifications_reads_inbox(monkeypatch):
    seen = _capture_get(
        monkeypatch, httpx.Response(200, json=[{"id": 1, "kind": "needs_human"}])
    )
    out = server.list_notifications()
    assert seen["method"] == "GET"
    assert seen["path"] == "/api/v1/notifications"
    assert seen["params"] == {}  # not board-scoped; unread defaults off → no param
    assert out == {"notifications": [{"id": 1, "kind": "needs_human"}]}


def test_list_notifications_passes_unread_filter(monkeypatch):
    seen = _capture_get(monkeypatch, httpx.Response(200, json=[]))
    server.list_notifications(unread=True)
    assert seen["params"] == {"unread": "true"}


def test_mark_read_patches_notification_by_id(monkeypatch):
    seen = _capture_get(
        monkeypatch, httpx.Response(200, json={"id": 5, "read_at": "2026-01-01T00:00:00Z"})
    )
    out = server.mark_read(5)
    assert seen["method"] == "PATCH"
    assert seen["path"] == "/api/v1/notifications/5"
    assert out["read_at"] == "2026-01-01T00:00:00Z"


def test_activity_reads_board_feed(monkeypatch):
    seen = _capture_get(monkeypatch, httpx.Response(200, json=[{"id": 1, "action": "created"}]))
    out = server.activity(board_id=3)
    assert seen["method"] == "GET"
    assert seen["path"] == "/api/v1/boards/3/activity"
    assert out == {"activity": [{"id": 1, "action": "created"}]}


def test_activity_passes_actor_and_action_filters(monkeypatch):
    seen = _capture_get(monkeypatch, httpx.Response(200, json=[]))
    server.activity(board_id=3, actor="agent-7", action="moved", limit=5)
    assert seen["params"] == {
        "actor": "agent-7",
        "action": "moved",
        "limit": "5",
    }


def test_activity_requires_a_board(monkeypatch):
    _capture_get(monkeypatch, httpx.Response(200, json=[]))
    import pytest

    with pytest.raises(ValueError):
        server.activity()


# --- batch update + templates tools (M5 V19, KAN-252) ----------------------


def test_update_cards_patches_batch(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(200, json=[{"id": 1}, {"id": 2}]))
    out = server.update_cards([{"id": 1, "assignee": "a"}, {"id": 2, "priority": "high"}])
    assert seen["method"] == "PATCH"
    assert seen["path"] == "/api/v1/cards/batch"
    assert json.loads(seen["content"]) == [
        {"id": 1, "assignee": "a"},
        {"id": 2, "priority": "high"},
    ]
    assert out == {"updated": [{"id": 1}, {"id": 2}]}


def test_create_template_posts_name_and_cards(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(201, json={"id": 7}))
    server.create_template("sprint", [{"title": "A"}], board_id=3)
    assert seen["method"] == "POST"
    assert seen["path"] == "/api/v1/boards/3/templates"
    assert json.loads(seen["content"]) == {"name": "sprint", "cards": [{"title": "A"}]}


def test_list_templates_reads_board_templates(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(200, json=[{"id": 7}]))
    out = server.list_templates(board_id=3)
    assert seen["method"] == "GET"
    assert seen["path"] == "/api/v1/boards/3/templates"
    assert out == {"templates": [{"id": 7}]}


def test_apply_template_posts_to_apply(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(201, json=[{"id": 10}]))
    out = server.apply_template(7, board_id=3)
    assert seen["method"] == "POST"
    assert seen["path"] == "/api/v1/boards/3/templates/7/apply"
    assert out == {"created": [{"id": 10}]}


def test_delete_template_deletes_path(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(204))
    out = server.delete_template(7, board_id=3)
    assert seen["method"] == "DELETE"
    assert seen["path"] == "/api/v1/boards/3/templates/7"
    assert out == {"deleted": 7}


def test_template_tools_require_a_board(monkeypatch):
    _capture_client(monkeypatch, httpx.Response(200, json=[]))
    import pytest

    with pytest.raises(ValueError):
        server.list_templates()
    with pytest.raises(ValueError):
        server.apply_template(7)


# --- cycle tools (V33, KAN-297) --------------------------------------------


def test_list_cycles_reads_board_cycles(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(200, json=[{"id": 4}]))
    out = server.list_cycles(board_id=3)
    assert seen["method"] == "GET"
    assert seen["path"] == "/api/v1/boards/3/cycles"
    assert out == {"cycles": [{"id": 4}]}


def test_create_cycle_posts_name_and_bounds(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(201, json={"id": 4}))
    server.create_cycle("sprint-1", starts_on="2026-01-01T00:00:00Z", board_id=3)
    assert seen["method"] == "POST"
    assert seen["path"] == "/api/v1/boards/3/cycles"
    assert json.loads(seen["content"]) == {
        "name": "sprint-1",
        "starts_on": "2026-01-01T00:00:00Z",
    }


def test_delete_cycle_deletes_path(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(204))
    out = server.delete_cycle(4, board_id=3)
    assert seen["method"] == "DELETE"
    assert seen["path"] == "/api/v1/boards/3/cycles/4"
    assert out == {"deleted": 4}


def test_cycle_metrics_reads_metrics_path(monkeypatch):
    seen = _capture_client(
        monkeypatch, httpx.Response(200, json={"velocity": 8, "unit": "points"})
    )
    out = server.cycle_metrics(4, board_id=3)
    assert seen["method"] == "GET"
    assert seen["path"] == "/api/v1/boards/3/cycles/4/metrics"
    assert out == {"velocity": 8, "unit": "points"}


def test_cycle_tools_require_a_board(monkeypatch):
    _capture_client(monkeypatch, httpx.Response(200, json=[]))
    import pytest

    with pytest.raises(ValueError):
        server.list_cycles()
    with pytest.raises(ValueError):
        server.create_cycle("x")
    with pytest.raises(ValueError):
        server.cycle_metrics(4)


def test_list_cards_passes_cycle_id(monkeypatch):
    seen = _capture_get(monkeypatch, httpx.Response(200, json=[]))
    server.list_cards(board_id=3, cycle_id=4)
    assert seen["params"] == {"board_id": "3", "cycle_id": "4"}


def test_create_card_passes_cycle_id(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(201, json={"id": 1}))
    server.create_card("T", board_id=3, cycle_id=4)
    assert json.loads(seen["content"]) == {"board_id": 3, "title": "T", "cycle_id": 4}


# --- backlog / parked (M8 V56, KAN-977) -------------------------------------
# Arguments on the existing list_cards/create_card/update_card tools, not a new
# tool — free against ADR 0019's tool-count freeze, same disposition as cycle_id.


def test_list_cards_passes_backlog_and_parked(monkeypatch):
    seen = _capture_get(monkeypatch, httpx.Response(200, json=[]))
    server.list_cards(board_id=3, backlog=True, parked=False)
    assert seen["params"] == {"board_id": "3", "backlog": "true", "parked": "false"}


def test_create_card_passes_parked(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(201, json={"id": 1}))
    server.create_card("T", board_id=1, parked=True)
    assert json.loads(seen["content"]) == {"board_id": 1, "title": "T", "parked": True}


def test_update_card_passes_parked(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(200, json={"id": 1}))
    server.update_card(1, parked=False)
    assert json.loads(seen["content"]) == {"parked": False}


# --- update_board: the autosync pair (KAN-529) + the board key (V51) --------
# `autosync_enabled` / `autosync_advance_to_done` are two of the `BoardUpdate` fields
# and were reachable from NEITHER adapter, so opting a board into EPIC-10 / ADR 0016
# auto-sync meant a raw `curl`. `key` (V51, KAN-972) is the newest. All were added as
# tool ARGUMENTS, which ADR 0019's freeze permits — it freezes the tool *count*,
# pinned by `tests/test_schema.py`, which arguments do not move.

_BOARD_READ = {"id": 5, "name": "Roadmap", "autosync_enabled": True}


def test_update_board_still_requires_only_board_id():
    """Identity invariant first: the new arguments are optional, so no existing caller
    becomes invalid. Asserted before any behaviour, because a widened `required` set is
    a silent breaking change to every agent already calling this tool."""
    update_board = next(t for t in _tools() if t.name == "update_board")
    assert update_board.input_schema["required"] == ["board_id"]


def test_update_board_advertises_every_boardupdate_field():
    """Every existing argument must survive verbatim — a rename would break callers as
    surely as a removal — and each new one must appear alongside them.

    The set is pinned **by name, never by a count**, which this test has now been
    right about three times: KAN-529 took it to six, V51 (KAN-972) added ``key``
    for seven, and V67 (KAN-1056) added ``team_id`` (renamed ``workspace_id`` by
    ADR 0023, KAN-1723) for eight. Every time the assertion was what noticed, which
    is why the name of this test no longer contains a number."""
    update_board = next(t for t in _tools() if t.name == "update_board")
    assert set(update_board.input_schema["properties"]) == {
        "board_id",
        "name",
        "key",
        "lifecycle",
        "default_risk",
        "definition_of_done",
        "dod_strict",
        "autosync_enabled",
        "autosync_advance_to_done",
        "outbound_webhook_url",
        "outbound_webhook_secret",
        "outbound_webhook_enabled",
        "workspace_id",
        "logo",
        "background",
        "cuttlefish_url",
        "kaya_url",
        "folder",
    }


def test_update_board_sends_only_the_autosync_flags_passed(monkeypatch):
    """The property that matters: an omitted flag must not reach the wire at all, or an
    unrelated rename would silently flip a board's auto-sync opt-in. `_clean` drops
    `None` only — this goes through the real `PandanClient`, so it tests the client's
    whitelist too (it enumerates fields; it does not forward `**kwargs`)."""
    seen = _capture_client(monkeypatch, httpx.Response(200, json=_BOARD_READ))
    server.update_board(5, autosync_enabled=True)
    assert seen["method"] == "PATCH"
    assert seen["path"] == "/api/v1/boards/5"
    assert json.loads(seen["content"]) == {"autosync_enabled": True}


def test_update_board_sends_an_explicit_false(monkeypatch):
    """`False` is a value, not an omission — opting back out must be expressible.
    `_clean` filters on `is not None` precisely so this survives."""
    seen = _capture_client(monkeypatch, httpx.Response(200, json=_BOARD_READ))
    server.update_board(5, autosync_enabled=False, autosync_advance_to_done=False)
    assert json.loads(seen["content"]) == {
        "autosync_enabled": False,
        "autosync_advance_to_done": False,
    }


def test_update_board_rename_carries_no_autosync_opinion(monkeypatch):
    """The KAN-502 rename case, re-asserted now that two more fields exist."""
    seen = _capture_client(monkeypatch, httpx.Response(200, json=_BOARD_READ))
    server.update_board(5, name="Pandan Roadmap")
    assert json.loads(seen["content"]) == {"name": "Pandan Roadmap"}


def test_create_board_sends_workspace_id_when_given(monkeypatch):
    """V67's team_id argument (renamed workspace_id by ADR 0023, KAN-1723), wired
    through to the wire (V69)."""
    seen = _capture_client(monkeypatch, httpx.Response(201, json=_BOARD_READ))
    server.create_board("Roadmap", workspace_id=9)
    assert json.loads(seen["content"]) == {"name": "Roadmap", "workspace_id": 9}


def test_create_board_omits_workspace_id_when_not_given(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(201, json=_BOARD_READ))
    server.create_board("Roadmap")
    assert json.loads(seen["content"]) == {"name": "Roadmap"}


def test_update_board_sends_workspace_id_when_given(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(200, json=_BOARD_READ))
    server.update_board(5, workspace_id=9)
    assert json.loads(seen["content"]) == {"workspace_id": 9}


# --- workspaces (M9 V69, KAN-1058; ADR 0021, ADR 0019 amendment; renamed from
# "teams" by ADR 0023, KAN-1723) ---------------------------------------------


def test_list_workspaces_reads_workspaces(monkeypatch):
    seen = _capture_client(
        monkeypatch, httpx.Response(200, json=[{"id": 1, "name": "Platform"}])
    )
    server.list_workspaces()
    assert seen["method"] == "GET"
    assert seen["path"] == "/api/v1/workspaces"


def test_create_workspace_posts_name(monkeypatch):
    seen = _capture_client(
        monkeypatch, httpx.Response(201, json={"id": 1, "name": "Platform"})
    )
    server.create_workspace("Platform")
    assert seen["method"] == "POST"
    assert seen["path"] == "/api/v1/workspaces"
    assert json.loads(seen["content"]) == {"name": "Platform"}


def test_get_workspace_hits_the_id_path(monkeypatch):
    seen = _capture_client(
        monkeypatch, httpx.Response(200, json={"id": 4, "name": "Platform"})
    )
    server.get_workspace(4)
    assert seen["method"] == "GET"
    assert seen["path"] == "/api/v1/workspaces/4"


def test_update_workspace_patches_name(monkeypatch):
    seen = _capture_client(
        monkeypatch, httpx.Response(200, json={"id": 4, "name": "Renamed"})
    )
    server.update_workspace(4, name="Renamed")
    assert seen["method"] == "PATCH"
    assert seen["path"] == "/api/v1/workspaces/4"
    assert json.loads(seen["content"]) == {"name": "Renamed"}


def test_delete_workspace_sends_delete(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(204))
    result = server.delete_workspace(4)
    assert seen["method"] == "DELETE"
    assert seen["path"] == "/api/v1/workspaces/4"
    assert result == {"deleted": 4}


def test_list_workspaces_schema_takes_fields(monkeypatch):
    """list_workspaces is shaped like list_boards (KAN-501's `fields` pattern), not
    a raw passthrough — a discovery call should be narrowable the same way."""
    list_workspaces = next(t for t in _tools() if t.name == "list_workspaces")
    assert "fields" in list_workspaces.input_schema["properties"]


def test_portfolio_and_needs_you_take_fields_and_portfolio_takes_the_thresholds():
    """PAN-262: shaped reads from the start (KAN-501's pattern), and the lifecycle
    filter and four thresholds are arguments of one tool, not more tools."""
    tools = {t.name: t for t in _tools()}
    assert "fields" in tools["needs_you"].input_schema["properties"]
    assert {
        "fields", "lifecycle", "stale_days", "wip_limit", "blocked_days", "ci_days"
    } == set(tools["portfolio"].input_schema["properties"])
    for name in ("portfolio", "needs_you"):
        assert tools[name].input_schema.get("required", []) == []


def test_card_tools_carry_risk_and_acceptance_as_arguments_not_new_tools():
    """PAN-265/266: arguments on the existing card tools (ADR 0019 permits that)."""
    tools = {t.name: t for t in _tools()}
    for name in ("create_card", "update_card"):
        props = tools[name].input_schema["properties"]
        assert "risk" in props and "acceptance" in props
        assert tools[name].input_schema["required"] == (
            ["title"] if name == "create_card" else ["card_id"]
        )
    assert "risk" in tools["list_cards"].input_schema["properties"]


def test_add_link_kind_files_evidence_and_add_verdict_posts_to_the_card(monkeypatch):
    seen = _capture_client(monkeypatch, httpx.Response(201, json={"id": 5, "links": []}))
    server.add_link(5, url="https://ci/1", kind="ci_run")
    assert json.loads(seen["content"]) == {"url": "https://ci/1", "kind": "ci_run"}
    seen = _capture_client(monkeypatch, httpx.Response(201, json={"id": 1}))
    server.add_verdict(5, "needs_po", summary="scope call", evidence_ids=[2])
    assert seen["path"] == "/api/v1/cards/5/verdicts"
    assert json.loads(seen["content"]) == {
        "verdict": "needs_po", "summary": "scope call", "evidence_ids": [2],
    }
