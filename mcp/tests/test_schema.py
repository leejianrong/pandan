"""The V49 freeze (ADR 0019): the tool surface is pinned, and the schema
compaction that pays for keeping it is proven cosmetic.

Two jobs, and they are different:

* **The pin** — the surface is frozen at exactly these tools (57, since M9 V69
  amended the original 49 to 54, M8 V57 amended it again to 56, and M8 V59
  amended it once more to 57). This is a *decision* guard, not a correctness
  one: it exists so that adding a tool is a deliberate act with an ADR
  amendment behind it, rather than something that happens by appending a
  decorator.
* **The compaction guards** — ``pandan_mcp.schema`` rewrites the schema clients
  are shown. Every test below that touches it is there to prove the rewrite
  cannot change behaviour, because "it only affects the advertised schema" is an
  assertion about SDK internals and deserves to be pinned rather than
  trusted.

**SDK 2.0.0 (KAN-585).** Every citation below is against the 2.x layout: the
high-level layer moved ``mcp.server.fastmcp`` → ``mcp.server.mcpserver`` and
``FastMCP`` → ``MCPServer``, and the ``Tool`` model's fields went camelCase →
snake_case (``inputSchema`` → ``input_schema``, ``outputSchema`` →
``output_schema``; the *wire* keys are still camelCase, via Pydantic aliases).
Nothing these tests assert changed value: the whole file passed on 2.0.0 with only
those renames, and ``scripts/measure_tool_schema_tokens.py`` printed byte-identical
figures on 1.28.1 and 2.0.0. The one premise that *did* move is documented on
``test_the_advertised_output_schema_is_the_object_the_server_validates_against``.
"""
from __future__ import annotations

import asyncio
import json

from mcp.server.mcpserver.tools.base import Tool

from pandan_mcp.schema import COLLAPSIBLE_SIBLING_KEYS, compact_schema
from pandan_mcp.server import mcp

#: **The freeze, amended.** Bare tool names (the agent sees ``mcp__pandan__<name>``;
#: the ``mcp__pandan__`` prefix comes from the client's ``mcpServers`` key, not
#: from here). ADR 0019 (V49) measured the original 49-tool surface at 8,775
#: ``o200k_base`` tokens resident and kept it *as a frozen fallback* for consumers
#: that cannot run the CLI. **Amended 2026-09-01 (M9 V69, KAN-1058)**: +5 tools
#: (``list_teams``/``create_team``/``get_team``/``update_team``/``delete_team``),
#: mirroring the board CRUD group 1:1 — see the ADR's amendment note for the
#: token delta and why team *membership* management stayed CLI-only. New
#: capability still goes in the CLI by default; this is the deliberate exception.
#: **Amended again 2026-09-02 (M8 V57, KAN-978)**: +2 read-only tools
#: (``list_planning_intervals``/``planning_interval_metrics``) — creating,
#: renaming and deleting a planning interval stayed CLI-only
#: (``pandan pi create/update/delete``), the same disposition ``update_cycle``
#: already has.
#: **Amended again 2026-09-02 (M8 V59, KAN-980)**: +1 tool (``close_cycle``) —
#: the one write op in this batch, unlike ``update_cycle``/planning-interval
#: setup: ending a cycle and rolling over unfinished work is exactly the loop a
#: short, agent-paced cycle needs to run on its own.
#: **Amended again 2026-09-25 (ADR 0023, KAN-1723)**: the 5 tools from the M9 V69
#: amendment above **renamed**, not added — ``list_teams``/``create_team``/
#: ``get_team``/``update_team``/``delete_team`` -> ``list_workspaces``/
#: ``create_workspace``/``get_workspace``/``update_workspace``/``delete_workspace``,
#: the M9 Team tier's end-to-end rename to Workspace. Count unchanged at 57.
#: **Amended again 2026-10-10 (no default board)**: +1 tool (``use_board``) — with
#: ``PANDAN_BOARD_ID`` retired, a stdio session needs one call to name its board
#: instead of repeating ``board_id`` on every tool call. Stdio only; hosted refuses.
#: **Amended again 2026-10-12 (comment edit/delete)**: +2 write tools
#: (``edit_comment``/``delete_comment``), completing ``add_comment``/``list_comments``
#: into a full CRUD set; both are own-comments-only on the API.
#: **Amended again 2026-12-23 (PAN-262)**: +2 read tools (``portfolio``/``needs_you``)
#: — the cross-project view and the cross-board "waiting on you" list an agent
#: orchestrating several projects needs without shelling out.
#: **Amended again 2026-12-24 (PAN-268)**: +1 write tool (``add_verdict``) — the
#: machine-readable reviewer verdict a merge gate reads; a reviewing agent must be able
#: to record it without a shell.
#: **Amended again 2026-12-25 (PAN-253, ADR 0029)**: +2 tools — ``list_columns`` (read) and
#: ``set_columns`` (replace the whole ordered column set, the shape ``definition_of_done``
#: already has), once boards have per-board columns. No per-column create/update/delete tool.
FROZEN_TOOLS = frozenset(
    {
        "list_boards", "create_board", "get_board", "update_board", "delete_board",
        "list_workspaces", "create_workspace", "get_workspace", "update_workspace",
        "delete_workspace",
        "list_cards", "get_card", "create_card", "create_cards", "update_card",
        "update_cards", "move_card", "claim_card", "delete_card",
        "list_epics", "get_epic", "create_epic", "update_epic", "delete_epic",
        "add_dependency", "remove_dependency", "list_dependencies",
        "add_link", "remove_link",
        "add_comment", "list_comments", "edit_comment", "delete_comment",
        "list_labels", "create_label", "delete_label",
        "dispatch", "next", "needs_human", "resolve",
        "metrics", "activity",
        "list_notifications", "mark_read",
        "list_views", "create_view", "delete_view",
        "list_templates", "create_template", "delete_template", "apply_template",
        "list_cycles", "create_cycle", "delete_cycle", "cycle_metrics", "close_cycle",
        "list_planning_intervals", "planning_interval_metrics",
        "warmup", "use_board",
        "portfolio", "needs_you", "add_verdict",
        "list_columns", "set_columns",
    }
)

FROZEN_TOOL_COUNT = 65

_WHY_FROZEN = """
The MCP tool surface is FROZEN at {count} tools by ADR 0019 (V49, amended M9 V69,
M8 V57 and M8 V59) — this failure is by design, not a stale fixture to update.

V49 measured the original 49-tool surface at 8,775 o200k_base tokens of schema that
load into EVERY agent session before it does any work, and deliberately kept the
breadth as the documented fallback for consumers that cannot run the CLI (e.g. the
ghcr image, which ships no CLI binary). The price of keeping it is that it does not
grow SILENTLY: new board capability lands in the `pandan` CLI by default, which
costs a session nothing until it is used. M9 V69 (KAN-1058) amended the freeze to
add exactly 5 team tools, mirroring the board CRUD group; M8 V57 (KAN-978) amended
it again to add exactly 2 read-only planning-interval tools; M8 V59 (KAN-980)
amended it again to add exactly 1 tool, `close_cycle`; the no-default-board change
added exactly 1 tool, `use_board`.

If you are ADDING a tool: that is an ADR amendment, not a test edit. Say why the
CLI cannot serve the need, update docs/adr/0019-mcp-surface-right-sizing.md, and
change FROZEN_TOOLS + FROZEN_TOOL_COUNT in the same PR.

If you are REMOVING a tool: check the CLI actually covers the capability first.
ADR 0005 forbids a silent parity regression, and as of V49 the CLI could NOT reach
update_board or delete_board.
""".strip()


def _tools():
    return asyncio.run(mcp.list_tools())


def _by_name():
    return {tool.name: tool for tool in _tools()}


# --- the pin ---------------------------------------------------------------


def test_the_surface_is_frozen_at_exactly_these_tools():
    live = {tool.name for tool in _tools()}
    added = sorted(live - FROZEN_TOOLS)
    removed = sorted(FROZEN_TOOLS - live)
    assert live == FROZEN_TOOLS, (
        f"{_WHY_FROZEN.format(count=FROZEN_TOOL_COUNT)}\n\n"
        f"Added (not in the frozen set): {added or 'none'}\n"
        f"Removed (missing from the server): {removed or 'none'}"
    )


def test_the_frozen_count_is_pinned_independently_of_the_name_set():
    """Pin the *number* as well as the names. A same-size swap (one tool renamed)
    is caught by the set test; this one catches the frozen set itself being
    edited to accommodate a new tool without anyone noticing the total moved."""
    assert len(FROZEN_TOOLS) == FROZEN_TOOL_COUNT, (
        f"FROZEN_TOOLS has {len(FROZEN_TOOLS)} entries but FROZEN_TOOL_COUNT says "
        f"{FROZEN_TOOL_COUNT}. {_WHY_FROZEN.format(count=FROZEN_TOOL_COUNT)}"
    )
    assert len(_tools()) == FROZEN_TOOL_COUNT, _WHY_FROZEN.format(
        count=FROZEN_TOOL_COUNT
    )


# --- the compaction is provably cosmetic -----------------------------------


def _raw_tool(tool):
    """Rebuild a tool from its own function to recover the schema the SDK would
    have advertised *before* compaction (``Tool.from_function`` regenerates it
    from the signature — see mcp/server/mcpserver/tools/base.py:58)."""
    return Tool.from_function(tool.fn, name=tool.name)


def test_compaction_changes_no_tool_name():
    """The headline safety property: this is a schema rewrite, not a rename."""
    assert {t.name for t in _tools()} == {
        _raw_tool(t).name for t in mcp._tool_manager.list_tools()
    }


def test_compaction_preserves_every_property_name_and_required_set():
    """Argument *identity* is untouched — no argument is added, removed or
    renamed, and nothing becomes newly optional or newly mandatory."""
    for tool in mcp._tool_manager.list_tools():
        raw = _raw_tool(tool).parameters
        live = tool.parameters
        assert set(live.get("properties", {})) == set(raw.get("properties", {})), (
            f"{tool.name}: compaction changed the argument names"
        )
        assert live.get("required", []) == raw.get("required", []), (
            f"{tool.name}: compaction changed which arguments are required"
        )
        for name, prop in live["properties"].items():
            assert prop.get("default", "\0") == raw["properties"][name].get(
                "default", "\0"
            ), f"{tool.name}.{name}: compaction changed the advertised default"


def test_compaction_does_not_touch_the_validator():
    """**The whole safety argument.** The SDK validates an incoming call with
    ``fn_metadata.arg_model`` (``Tool.run`` → ``call_fn_with_arg_validation``,
    mcp/server/mcpserver/tools/base.py:152), and advertises ``Tool.parameters``
    (built separately at base.py:100). Compaction rewrites only the latter — so
    the validator must still carry the very ``title`` keys we stripped from the
    advertised copy. If this ever fails, compaction has reached the call path and
    is no longer cosmetic.

    **Mutation-tested, with an honest caveat.** The *second* assertion carries the
    weight: dropping an argument during compaction turns it red. The first one is
    weaker than it looks — a mutation setting ``arg_model.model_config["title"] =
    None`` left it GREEN, because Pydantic's ``model_json_schema()`` derives the
    title from the class and ignores that config change after the fact. So read
    assertion 1 as cheap insurance against someone rebuilding ``arg_model`` from the
    compacted schema, not as a tight guard.
    """
    for tool in mcp._tool_manager.list_tools():
        validator_schema = tool.fn_metadata.arg_model.model_json_schema(by_alias=True)
        assert "title" in validator_schema, (
            f"{tool.name}: the validating arg_model lost its title — compaction "
            "is mutating the validator, not just the advertised schema"
        )
        assert set(validator_schema.get("properties", {})) == set(
            tool.parameters.get("properties", {})
        ), f"{tool.name}: validator and advertised schema disagree on arguments"


def test_no_generated_titles_remain_anywhere():
    """Walk every advertised schema and assert no ``title`` *annotation* survives.

    Written deliberately as a second, independent traversal rather than by calling
    the production walker — but it has to make the same distinction production
    does: under ``properties``, ``title`` is an argument NAME (``create_card`` has
    one), not an annotation. This test's first draft got that wrong and failed on
    `create_card`, which is exactly the confusion worth pinning.
    """

    def walk_schema(node, path):
        if not isinstance(node, dict):
            return
        assert "title" not in node, f"leftover generated title annotation at {path}"
        for name, sub in node.get("properties", {}).items():
            walk_schema(sub, f"{path}.properties[{name}]")
        for i, sub in enumerate(node.get("anyOf", [])):
            walk_schema(sub, f"{path}.anyOf[{i}]")
        if isinstance(node.get("items"), dict):
            walk_schema(node["items"], f"{path}.items")

    for tool in _tools():
        walk_schema(tool.input_schema, tool.name)


def test_compaction_is_idempotent():
    """A second pass must be a no-op, so an accidental double-application (e.g. a
    re-import) cannot compound into something lossy."""
    for tool in _tools():
        assert compact_schema(tool.input_schema) == tool.input_schema


def test_plain_nullables_are_collapsed():
    """The saving actually happened — `anyOf: [{integer}, {null}]` is now
    `type: [integer, null]`."""
    board_id = _by_name()["list_cards"].input_schema["properties"]["board_id"]
    assert board_id["type"] == ["integer", "null"]
    assert "anyOf" not in board_id


def test_a_nullable_enum_is_never_collapsed():
    """**The correctness trap, pinned.** Collapsing
    ``anyOf: [{enum: [...], type: string}, {type: null}]`` to
    ``{enum: [...], type: [string, null]}`` would REJECT null, because ``enum``
    applies to the whole value and null is not a member — silently narrowing the
    advertised contract. The collapse is allow-listed to inert sibling keys
    precisely so this cannot happen.
    """
    column = _by_name()["update_board"].input_schema["properties"]["default_risk"]
    assert "anyOf" in column, "a nullable enum was collapsed — this narrows it"
    assert {"type": "null"} in column["anyOf"]
    enum_branch = next(o for o in column["anyOf"] if o != {"type": "null"})
    assert enum_branch["enum"] == ["low", "normal", "high"]

    # And directly, so the guard holds even if list_cards' signature changes.
    nullable_enum = {
        "anyOf": [{"enum": ["a", "b"], "type": "string"}, {"type": "null"}],
        "default": None,
    }
    assert compact_schema(nullable_enum) == nullable_enum


def test_an_unrecognised_constraint_blocks_the_collapse():
    """The allow-list is a deny-by-default: a constraint keyword nobody has
    reasoned about must block the collapse rather than be assumed inert."""
    exotic = {"anyOf": [{"type": "string", "pattern": "^x"}, {"type": "null"}]}
    assert compact_schema(exotic) == exotic
    assert "pattern" not in COLLAPSIBLE_SIBLING_KEYS


def test_inert_structural_keys_survive_the_collapse():
    """``items`` must be carried through, not dropped, when a nullable array is
    collapsed — otherwise the element type silently disappears."""
    label_ids = _by_name()["create_card"].input_schema["properties"]["label_ids"]
    assert label_ids["type"] == ["array", "null"]
    assert label_ids["items"] == {"type": "integer"}


def test_an_argument_literally_named_title_survives():
    """**The trap that actually bit.** ``title`` is a JSON Schema annotation *and*
    the name of ``create_card``/``update_card``'s first argument. The first draft of
    ``compact_schema`` dropped every key called ``title`` at any depth, which
    silently deleted the ``title`` **argument** from two tools — a real behaviour
    change disguised as a cosmetic one. Three invariant tests caught it. This pins
    the specific case so the naive implementation can never come back.
    """
    for name in ("create_card", "update_card"):
        properties = _by_name()[name].input_schema["properties"]
        assert "title" in properties, (
            f"{name} lost its `title` argument — compact_schema is treating a "
            "property NAME as a schema annotation"
        )
    assert _by_name()["create_card"].input_schema["required"] == ["title"]


def test_required_arguments_are_untouched_by_compaction():
    """A required, non-nullable argument has no ``anyOf`` to collapse and no
    default; only its annotation should have gone."""
    create_card = _by_name()["create_card"].input_schema
    assert create_card["required"] == ["title"]
    assert create_card["properties"]["title"] == {"type": "string"}


def test_the_compacted_schema_is_still_valid_json():
    for tool in _tools():
        json.dumps(tool.input_schema)


# --- outputSchema: measured, and deliberately NOT compacted (KAN-518) -------
#
# A ``tools/list`` entry carries THREE schema-ish fields, not two: ``name``,
# ``description``, ``inputSchema`` — and ``outputSchema``. V49 compacted and
# published only the first three; the fourth went unmeasured and unmentioned,
# which KAN-518 fixed. The measurement now has its own bracketed row in
# ``scripts/measure_tool_schema_tokens.py`` and its own section in ADR 0019.
#
# The decision that followed the measurement was **do not compact it**, and these
# tests exist to keep that decision from quietly eroding — in either direction.

#: The suffix Pydantic stamps on the generated per-tool output model, built from
#: the *function* name at mcp/server/mcpserver/utilities/func_metadata.py:537
#: (``DictModel.__name__ = f"{func_name}DictOutput"``). Note: the *function* name,
#: not the registered tool name — the tool registered as ``next`` wraps
#: ``next_ready``, so its title reads ``next_readyDictOutput``. Asserting
#: ``f"{tool.name}DictOutput"`` would be wrong, and was the one place the KAN-518
#: card's description did not survive contact with the code.
_GENERATED_OUTPUT_TITLE_SUFFIX = "DictOutput"


def test_every_frozen_tool_carries_a_generated_output_schema():
    """The premise of the KAN-518 measurement, pinned so the row cannot go stale.

    Cross-checked against ``FROZEN_TOOLS`` rather than against itself: a set
    comprehension over the live tools would agree with a later assertion about the
    same set no matter how few tools existed, so the count is anchored to the
    independent freeze constant. (Same non-vacuity discipline as
    ``pandan-cli/tests/test_parity.py``.)
    """
    with_output = {t.name for t in _tools() if t.output_schema is not None}
    assert with_output == FROZEN_TOOLS, (
        "the set of tools carrying an outputSchema drifted from the frozen surface; "
        f"missing an outputSchema: {sorted(FROZEN_TOOLS - with_output) or 'none'}"
    )
    assert len(with_output) == FROZEN_TOOL_COUNT != 0


def test_the_generated_output_schema_is_the_shape_the_measurement_assumes():
    """Every one is the identical three-key object with a generated class name in
    it. If a tool ever returns something richer than ``dict[str, Any]`` this goes
    red, and the ~17-tokens-per-tool figure in ADR 0019 needs re-deriving."""
    titles = []
    for tool in _tools():
        schema = tool.output_schema
        assert set(schema) == {"additionalProperties", "title", "type"}, (
            f"{tool.name}: unexpected outputSchema keys {sorted(schema)}"
        )
        assert schema["type"] == "object"
        assert schema["additionalProperties"] is True
        assert schema["title"].endswith(_GENERATED_OUTPUT_TITLE_SUFFIX), (
            f"{tool.name}: outputSchema title {schema['title']!r} is not a generated one"
        )
        titles.append(schema["title"])
    assert len(titles) == FROZEN_TOOL_COUNT, (
        f"counted {len(titles)} generated output titles, expected {FROZEN_TOOL_COUNT}"
    )
    assert len(set(titles)) == FROZEN_TOOL_COUNT, "two tools share an output model name"


def test_the_advertised_output_schema_is_the_object_the_server_validates_against():
    """**Why KAN-518 declined to compact outputSchema, pinned as a fact.**

    V49's entire safety argument for rewriting ``inputSchema`` was a *separation*:
    ``Tool.parameters`` (advertised) is a distinct dict from
    ``fn_metadata.arg_model`` (validating), and nothing on this server's call path
    jsonschema-validates a call against the advertised copy. Under SDK 1.x that
    held because FastMCP registered its handler with ``validate_input=False``
    (mcp/server/fastmcp/server.py:308), short-circuiting the lowlevel check at
    mcp/server/lowlevel/server.py:534-538. **Under 2.0.0 it holds more simply: that
    lowlevel input check no longer exists.** ``ToolManager.call_tool`` goes through
    ``fn_metadata`` and never reads ``Tool.parameters``. (The one 2.x reader of the
    advertised *input* schema is mcp/server/_streamable_http_modern.py:300-303,
    which maps ``x-mcp-*`` request headers onto arguments — a **streamable-HTTP-only**
    path. This server runs stdio, so it never fires; anyone moving it to HTTP must
    re-check that.)

    **Neither half of that holds for outputSchema.** ``Tool.output_schema`` is a
    ``cached_property`` that returns ``self.fn_metadata.output_schema`` — the same
    object, not a copy (mcp/server/mcpserver/tools/base.py:53-55) — and the
    advertised copy is still live on a call path. That is exactly what the assertion
    below pins, and it is the half that survived the major bump untouched.

    **KAN-585: the OTHER half of KAN-518's premise moved, and this is where that is
    recorded.** Under 1.x the *server* ran ``jsonschema.validate(instance=...,
    schema=tool.outputSchema)`` on every result (mcp/server/lowlevel/server.py:566-573).
    Under 2.0.0 the server validates with the generated Pydantic ``output_model``
    instead (mcp/server/mcpserver/utilities/func_metadata.py:127-143), and the
    *advertised dict* is consumed by the **client**, which compiles it with
    ``jsonschema.validators.validator_for`` and revalidates every structured result
    against it (mcp/client/session.py:1080-1110, ``ClientSession.validate_tool_result``).
    So the teeth moved from the server side to the client side. KAN-518's conclusion
    — do not compact outputSchema — is unchanged and arguably firmer, since the
    client *compiles* the schema (``check_schema``) rather than ignoring a bad one.
    But ADR 0019 § *The fourth field* still says "the lowlevel server validates
    against it", which now describes 1.x only. That sentence needs the PM's edit.

    If this test goes red, the SDK has separated the two objects — at which point the
    KAN-518 decision should be re-read rather than the test relaxed, because its
    central premise would have changed.
    """
    for tool in mcp._tool_manager.list_tools():
        assert tool.output_schema is tool.fn_metadata.output_schema, (
            f"{tool.name}: the advertised and validating output schemas are no "
            "longer the same object — re-read ADR 0019 § The fourth field (KAN-518)"
        )


def test_compaction_leaves_output_schemas_untouched():
    """The KAN-518 decision, as a guard: the V49 compaction is scoped to
    ``inputSchema`` and must stay that way until someone amends ADR 0019.

    The generated ``…DictOutput`` titles are exactly the class of artefact V49
    stripped from ``inputSchema``, so removing them here looks like finishing an
    unfinished job. It is not: worth ~346 compact tokens of a field that may cost
    the model nothing at all, paid for by editing the one schema the server
    validates against on every call (see the test above). If you are deliberately
    reversing that call, amend the ADR and delete this test in the same PR.
    """
    for tool in _tools():
        assert "title" in tool.output_schema, (
            f"{tool.name}: its outputSchema title was stripped. ADR 0019 § The "
            "fourth field (KAN-518) decided NOT to compact outputSchema — reversing "
            "that is an ADR amendment, not a cleanup."
        )
        # ...and the assertion above is not vacuous: the compaction rule *would*
        # strip this title if it were ever pointed at outputSchema. Scoping is the
        # only thing holding it back, which is exactly what makes it a decision
        # guard. If compact_schema stops being title-stripping, this half goes red
        # and the guard above stops meaning anything.
        assert compact_schema(tool.output_schema) != tool.output_schema, (
            f"{tool.name}: compact_schema no longer changes this outputSchema, so "
            "the guard above passes vacuously — the compaction rule itself moved"
        )
