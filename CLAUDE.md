# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project status & the source of truth

The core board and **Milestones 2–6** are all shipped and deployed (live at
[simple-kanban-jian.fly.dev](https://simple-kanban-jian.fly.dev), full backend-pytest +
Playwright-e2e suite, CI/CD to Fly.io): M2 agent-driven task tracking (epics, `/api/v1`, query API,
MCP server), M3 accounts + multi-board ownership + auth, M4 board collaboration/trust/history + GitHub
PR auto-sync + agent-CLI ergonomics, M5 agent↔human handoff + awareness UI + fleet reporting, M6
abuse hardening + projects + cycles + design system + notifications.

**Milestone 7** ("Name & Sharpen the Tools", [docs/milestone-7/](docs/milestone-7/SLICES.md)) is
**closed** but for one deferred slice. Its first slice, **V40 — the `simple-kanban` → `pandan` rebrand**
([ADR 0018](docs/adr/0018-pandan-rebrand.md), which also names the `kaya` notes sibling), has landed:
the product is **pandan**, the CLI is **`pandan`** (the `pdn` alias was withdrawn in KAN-442 — a
`--onefile` release can't deliver a console-script alias; symlink one if you want it), env config is
**`PANDAN_*`**,
and newly minted PATs carry **`pandan_pat_`**. The rebrand changed no API, schema or migration.
[AXI](https://axi.md/) conformance for the CLI is **complete**: V50 (release provenance), V42
(`--fields`), V43 (the error contract), V47 (`--format {human,json,toon}`), V44 (aggregates), V48
(ambient context), V45 (truncation) and V46 (content-first + `help[]`) have all landed. **Ten of
Milestone 7's eleven slices shipped; only V41/KAN-424 is deferred**, behind the k8s migration
(KAN-439).

**Milestone 8** ("Legible at Scale", [docs/milestone-8/](docs/milestone-8/SLICES.md)) is
**planned, not started** — V51–V64 across three epics, shaped from three GitHub issues filed by the
maintainer: **EPIC-122** board-local ticket refs ([#280](https://github.com/leejianrong/pandan/issues/280)),
**EPIC-123** sprints/backlog/planning intervals ([#279](https://github.com/leejianrong/pandan/issues/279)),
**EPIC-124** epic + label colour ([#278](https://github.com/leejianrong/pandan/issues/278)). One theme:
the board assumed one user with one board, and all three problems are that assumption breaking.
**M8 is the first milestone since M6 to change the schema** — M7's no-API/no-schema/no-migration
constraint expired with it — so seven slices carry an additive migration and each lands alone (two of
the seven, V56 and V59, were missing their marker in `docs/milestone-8/SLICES.md` until V56's own
shaping pass caught it — V59's has since been added too). **Twelve slices have shipped**: V61 and V62 (label
management UI + the measured seven-token palette), V55
(`PATCH /cycles/{id}`, the edit a sprint never had), **V56 — Backlog** (`card.parked` 🗄️, a dedicated
Backlog view, and the `backlog`/`parked` filters across API/CLI/MCP), **V57 — Planning intervals**
(`planning_interval` 🗄️, a board-scoped grouping one level above the cycle via the nullable
`cycle.planning_interval_id`; a dedicated rollup endpoint — `GET
.../planning-intervals/{id}/metrics` — sums committed/completed/velocity across member cycles rather
than filtering `cycle_metrics`, because a per-cycle burndown series doesn't compose across a PI
(SHAPING Q4); MCP gets exactly the 2 reads, `list_planning_intervals`/`planning_interval_metrics`,
another ADR 0019 amendment, 54 → 56 — create/update/delete stayed CLI-only as `pandan pi
create/update/delete`, the same disposition `update_cycle` already has), **V58 — Cadence**
(`POST /boards/{id}/cycles/generate`, pure convenience over `create_cycle` — no new state, no
migration; `count` back-to-back `[starts_on, ends_on)` windows from `start` + `length_days`,
`name_template` interpolating 1-indexed `{n}`, inserted all-or-nothing with a `422` naming the first
existing cycle any generated window overlaps; **CLI-only**, declined for MCP since an agent can
already call `create_cycle` N times — no ADR 0019 amendment), **V59 — Explicit close**
(SHAPING D9: rollover is a deliberate verb, never something that fires on a cycle's own `ends_on` date —
`POST /boards/{id}/cycles/{id}/close {rollover_to}` stamps `closed_at` 🗄️ and **freezes**
`frozen_committed`/`frozen_completed` 🗄️ from the same live query `cycle_metrics` runs today, then moves
every card still not `done` to another open cycle or the backlog (`null`, M8 V56); `cycle_metrics`
branches on `closed_at` — closed reads the frozen snapshot with an empty `burndown` rather than
recomputing from a roster rollover has since changed; closing an already-closed cycle is `409`, not a
silent no-op; MCP gets exactly the one write, `close_cycle`, the first ADR 0019 amendment that is a
write rather than a read, 56 → 57 — an agent pacing its own short cycles needs to end one and roll
unfinished work forward without shelling out to the CLI, unlike `update_cycle`/planning-interval setup
which stay CLI-only), **V60 — Observed throughput** (SHAPING D10: the issue thread's proposed second
point scale — "1 agent point = 3–5 human points" — is deliberately not built, because a declared
multiplier is unfalsifiable and re-argued every planning session while a measured one improves on its
own; `compute_metrics` gains `by_assignee_class`, splitting the same done-in-period cards `by_assignee`
already iterates into `agent`/`human`/`unassigned` buckets by the `assignee` string's `agent:` prefix,
reporting `points_per_day` as a **ratio of sums** (Σ points ÷ Σ cycle days, not an average of per-card
ratios, so a handful of large/slow cards can't be outvoted by many small/fast ones) with `n` the count
of eligible cards; eligibility mirrors `cycle_time`'s own two conditions exactly (a recorded
`story_points` and a recorded `in_progress`→`done` cycle time) — no schema change, no new query, and a
class with no eligible cards is omitted rather than zeroed; **no MCP change** — `metrics`'s response
schema just grows a field), **V51 — `board.key`, the head of the four-slice
identity chain** ([ADR 0020](docs/adr/0020-board-keys.md)), **V52 — `card.board_seq` /
`epic.board_seq`, so every card and epic carries a gapless board-local `ref` in its payload**,
**V53 — every resolver now accepts both forms** (the batch read, autosync's branch-name scan, and the
CLI's `_resolve_card_id`/`_resolve_epic_id`, plus the owner-qualified `alice/ENG-14`), and **V54 —
render**: the SPA and the CLI's default row now show the board-local ref everywhere a ticket appears,
falling back to the canonical `ticket_number` when a read hasn't attached one; `--fields ticket` stays
mapped to the canonical form on purpose. A follow-up pass closed V54's one deliberate gap (`ref` on
`aging_wip.items`, so the dashboard's aging bars stop being the last surface showing the canonical
form), put the canonical ticket on every rendered ref's `title` attribute so it stays hoverable and
copyable, moved sorting onto the *displayed* form, and made the CLI fall back to the canonical ticket
when one key names two boards in a single result set. **Part A (identity) is
now fully shipped** — the four-slice chain V51–V54 is complete, so a user never sees a reference
something in the system can't parse. **Part B (V56–V60) is now fully shipped.** Remaining: V63–V64
(Part C's epic/label colour).
Two decisions are settled and load-bearing before anyone starts: **`card.ticket_number` is never
touched** (the board-local `ENG-14` is added *beside* it, and the canonical `KAN-955` becomes the
cross-board addressing mode), and **board keys are unique per owner**, which is exactly why a
board-local ref resolves only within a known board. Read
[docs/milestone-8/SHAPING.md](docs/milestone-8/SHAPING.md) D1–D3 before touching identity.

**Milestone 9** (originally "Teams", [docs/milestone-9/](docs/milestone-9/SLICES.md)) **has fully
shipped** — V65–V70, one epic (EPIC-138), tracing to
[issue #322](https://github.com/leejianrong/pandan/issues/322) and
[ADR 0021](docs/adr/0021-organization-workspace-tier.md). Unlike every prior milestone, the design
question was answered by a standalone ADR *before* this milestone's shaping pass existed, so
`docs/milestone-9/SHAPING.md` mostly points at the ADR rather than re-deriving it. Ran independently of
M8 (different schema surface, no shared code path) rather than waiting for M8 to finish. V65 was schema
(`team`/`team_member` tables, a nullable `board.team_id`, since renamed — see below) and landed alone;
V66–V68 were a strict membership → board-linking → authorization chain; V69 (CLI/MCP) and V70 (the SPA
view) both depended only on V68. V69 (KAN-1058) added `pandan team` CLI verbs (list/get/create/update/
delete + a CLI-only `member add/rm/list/update-role`, mirroring `board_member`'s own long-standing MCP
absence) and grew the MCP surface by 5 tools (49 → 54, an ADR 0019 amendment — see below); V70
(KAN-1059) shipped the Teams SPA view (a Teams screen + a Team picker on board settings).
**The whole tier was then renamed Team → Workspace** (ADR 0023, 2026-09-25, a same-session follow-up
that predates any external client scripting against the "Team" names): schema
(`team`/`team_member` → `workspace`/`workspace_member`, `board.team_id` → `board.workspace_id`,
KAN-1721), the SPA view (`Teams.svelte` etc. → `Workspaces.svelte` etc., folded into the same PR as
KAN-1721 to avoid deploying a backend that 404s the still-"Teams"-named live SPA — KAN-1725), and the
CLI (`pandan team` → `pandan workspace`, KAN-1722) have shipped; the MCP tool rename
(`list_team`/`create_team`/etc. → `list_workspace`/`create_workspace`/etc., a further ADR 0019
amendment) is KAN-1723. `docs/milestone-9/SLICES.md`/`SHAPING.md` keep the original `team`/`Team`
spelling as the historical record of what was actually built and filed under that name (ADR 0018's
"ticket/planning history isn't rewritten for a rename" convention); ADR 0021 itself is the one
exception, retitled/updated in place per ADR 0023's own instruction.

**Milestone 10** ("Hosted remote MCP server", EPIC-282, KAN-1732..1737) turns the stdio-only MCP
server into an also-hosted, OAuth-protected Streamable HTTP endpoint any spec-compliant remote-MCP
client (Claude.ai, ChatGPT, Cursor) can add with a URL, no local install — [ADR
0025](docs/adr/0025-hosted-remote-mcp-server.md). It sits on top of its own prerequisite,
**EPIC-281** ("OAuth 2.1 auth core, device flow & scoped tokens", fully shipped), which built
Pandan's own OAuth 2.1 authorization-server core and the CLI's `pandan auth login` device flow —
[ADR 0024](docs/adr/0024-oauth-device-flow-and-scoped-tokens.md). **All six of M10's cards have
shipped**: the Streamable HTTP transport (KAN-1732, `app/mcp_host.py`), RFC 9728 protected-resource
metadata (KAN-1733, `app/oauth_metadata.py`), RFC 7591 Dynamic Client Registration + CIMD
(KAN-1734, `app/oauth_client.py`), **KAN-1735 — the OAuth 2.1 `authorization_code`+PKCE
grant** ([ADR 0026](docs/adr/0026-oauth-authorization-code-pkce-grant.md), the redirect-based flow
a browser-embedded client needs since device flow has no redirect target): `GET /auth/authorize` +
`GET /auth/authorize/info` + `POST /auth/authorize/approve`/`deny` (`app/routers/
oauth_authorize.py`), extending the shared `POST /auth/device/token` (`app/routers/device_auth.py`)
with `grant_type=authorization_code` (RFC 8707 resource binding, PKCE S256 verification, exact
`redirect_uri` match) and `grant_type=refresh_token` (rotating, single-use). Reuses
`device_authorization` rather than a parallel table (nullable `client_id`/`redirect_uri`/
`code_challenge`/`code_challenge_method`/`resource`/`code_hash` columns, a `ck_device_authorization_kind`
CHECK pinning a row to exactly one flow) and extends `DeviceApproval.svelte` with a second,
`?client_id=&redirect_uri=…` entry path alongside its existing `?user_code=` one, per ADR 0026's own
instruction — and **KAN-1736 — per-(user, connected app) token issuance/listing/revocation**: a
nullable `personal_access_token.oauth_client_id` FK to `oauth_client` (`ON DELETE SET NULL`),
populated by `_mint_access_token` (`app/routers/device_auth.py`, shared by the
`authorization_code`/`refresh_token` grants) from a DB lookup on the resolved `client_id` — `NULL` for
every self-serve Tokens-UI/device-flow PAT (ADR 0026's own disposition) **and** for a CIMD-issued
token, since a CIMD client is identified by URL and fetched live rather than persisted as a row (the
minted PAT's `name` already bakes in the client's name at mint time, so listing degrades gracefully
either way). `GET /api/v1/tokens` already listed every kind uniformly by construction (one table); it
now also exposes `client_name` (via a joined `PersonalAccessToken.oauth_client` relationship) so the
Tokens UI can label an app-issued token by the connected app's registered name instead of requiring
one — `DELETE /tokens/{id}` needed no change, since revocation was already per-row and kind-agnostic.
Not an MCP change: `list_tokens`/`create_token` were never MCP tools. The last card, **KAN-1737**
(docs: hosted MCP + the CLI as the top-billed options, stdio as the self-hosting fallback), shipped in
`1927a50` (2026-09-27).

The MCP surface was right-sized in V49 at **49 tools**: measured at 8,775 `o200k_base` tokens of resident
schema per session, shipped at **7,388** (compact; 10,307 pretty-printed) after
`mcp/pandan_mcp/schema.py` stripped 1,387 tokens of pure Pydantic serializer artefact. The decision is
[ADR 0019](docs/adr/0019-mcp-surface-right-sizing.md) — **keep the breadth, freeze its growth** —
because the resident cost turned out to be the *small* half of the problem: one un-narrowed
`list_cards` against the real board returns ~45k tokens, 5× the whole schema surface, and per task the
CLI was ~11× cheaper. **That gap is now largely closed from the MCP side** (KAN-501): the reads where
the tokens measurably were take `fields` + `full`, worth **−82% across five real reads** for **+552
resident tokens**. **KAN-517** then measured the nine reads KAN-501 left raw and extended exactly three
more — `list_notifications` (an unpaginated inbox: 14,326 tokens over 127 rows), `list_boards` and
`get_epic` — for a further +222. The resident figure was written here as **8,391** and had drifted
twice more even before the count itself moved: on 2026-08-25 `main` measured **8,426** before M8 V51 and
**8,641** after it (the `key` argument on `create_board`/`update_board`, +215). It also read 8,162 once
while `main` measured 8,266. **The count itself then moved for the first time** (M9 V69, KAN-1058):
**49 → 54 tools**, a `team` CRUD group (`list_teams`/`create_team`/`get_team`/`update_team`/
`delete_team`, mirroring `board`'s own 5-tool shape) — an ADR 0019 *amendment*, not an argument addition,
per [the amendment note](docs/adr/0019-mcp-surface-right-sizing.md#amendment-the-m9-team-tools-2026-09-01-kan-1058)
(named `team` there because that predates ADR 0023's 2026-09-25 Team → Workspace rename; KAN-1723
renames these 5 tools to `list_workspace`/etc. as a further ADR 0019 amendment — see the M9 paragraph
above).
Team *membership* management (`add`/`remove`/list a member, change a role) deliberately got **no** MCP
tool — mirroring `board_member`'s own long-standing absence from this surface — and lives CLI-only as
`pandan workspace member add/rm/list/update-role` (renamed from `pandan team member ...` by KAN-1722).
Measured immediately before/after on the same commit
(tighter than comparing against a drifted headline): **8,951 → 9,505** compact (+554, +6.2%),
`outputSchema` alone **836 → 922**. **The count moved again** (M8 V57, KAN-978): **54 → 56 tools**, a
2-tool read pair (`list_planning_intervals`/`planning_interval_metrics`) for the grouping-above-the-cycle
entity V57 introduces — another ADR 0019 *amendment* (create/update/delete stayed CLI-only, the same
disposition `update_cycle` already has), per
[the amendment note](docs/adr/0019-mcp-surface-right-sizing.md#amendment-the-m8-v57-planning-interval-tools-2026-09-02-kan-978).
Measured the same tight way: **9,665 → 10,085** compact (+420, +4.3%), `outputSchema` alone
**922 → 960**. **The count moved a third time** (M8 V59, KAN-980): **56 → 57 tools**, exactly one —
`close_cycle` — the first amendment that is a **write**, not a read: ending a cycle and rolling over
unfinished work is a step in the same create→work→close loop `create_cycle` already sits on the frozen
surface for, per [the amendment note](docs/adr/0019-mcp-surface-right-sizing.md#amendment-the-m8-v59-close_cycle-tool-2026-09-02-kan-980).
Measured the same tight way: **10,085 → 10,417** compact (+585, +5.9%, the priciest single-tool addition
of the three), `outputSchema` alone **960 → 977**. **The count moved a fourth time** (no-default-board,
2026-10-10): **57 → 58 tools**, exactly one — `use_board`, which sets a stdio session's board now that
`PANDAN_BOARD_ID` is retired (hosted refuses it: one process, every caller), per
[the amendment note](docs/adr/0019-mcp-surface-right-sizing.md#amendment-the-use_board-tool-and-the-end-of-the-default-board-2026-10-10).
Measured the same tight way: **10,636 → 10,787** compact (+151, net of the deleted `PANDAN_BOARD_ID`
prose), `outputSchema` alone **977 → 994**. **The count moved a fifth time** (comment edit/delete,
2026-10-12): **58 → 60 tools**, `edit_comment`/`delete_comment` (own-comments-only writes; the API's
`PATCH` was added alongside the pre-existing `DELETE`), per
[the amendment note](docs/adr/0019-mcp-surface-right-sizing.md#amendment-the-comment-editdelete-tools-2026-10-12).
Measured: **10,613 → 10,823** compact (+210), `outputSchema` alone **994 → 1,028**. **The count moved a seventh time** (PAN-268, 2026-12-24): **62 → 63**, `add_verdict` (+332 compact on the same row). **A sixth time** (PAN-262, 2026-12-23): **60 → 62 tools**, the cross-project reads `portfolio`/`needs_you`, per [the amendment note](docs/adr/0019-mcp-surface-right-sizing.md#amendment-the-portfolio-and-needs_you-tools-2026-12-23-pan-262) (+510 compact on the script's own row). **Re-run the script rather than quoting this line** —
seven recorded drifts (three from arguments, four from an actual tool-count change) is enough to treat
any number here as an order of
magnitude and nothing finer. The other six
read-tools stay raw *on measurement*, at 7–474 tokens each: shaping a small payload is the opposite of
the trade ADR 0019 endorsed, and a test pins them that way. That figure counts `{name, description,
input_schema}` per tool; a `tools/list` entry also carries an **`outputSchema`** worth a further
**~900** compact if your client forwards it — measured and bracketed separately in
[ADR 0019](docs/adr/0019-mcp-surface-right-sizing.md) § *The fourth field* (KAN-518), deliberately not
folded into the headline and deliberately **not** compacted, because unlike `inputSchema` the advertised
`outputSchema` is the very object the SDK validates every tool result against.
Both measurements are re-runnable —
`mcp/scripts/measure_tool_schema_tokens.py` for the resident schema,
`mcp/scripts/measure_read_payload_tokens.py` for per-read payloads. **The surface (63 tools as of the
portfolio/needs_you amendment, PAN-262) is pinned by `mcp/tests/test_schema.py` — adding a tool is an ADR amendment, not a fixture edit**
(adding an *argument*, as KAN-501 and V67's `workspace_id` (originally `team_id`) did, is not). **Per-slice status goes stale here
faster than anywhere else in this file; read [docs/milestone-8/SLICES.md](docs/milestone-8/SLICES.md)/
[docs/milestone-9/SLICES.md](docs/milestone-9/SLICES.md) and the board, not this paragraph.**

Three things the rebrand deliberately did **not** rename, so don't "finish" it:
- **The `KAN-` / `EPIC-` ticket prefixes** — immutable per-table Postgres sequences (ADR 0006/0009);
  renaming would split the board's own history. `KAN` is retconned as simply "kanban".
- **The deployed identity.** The app still lives at
  [simple-kanban-jian.fly.dev](https://simple-kanban-jian.fly.dev) under the Fly app
  `simple-kanban-jian`, with the same GitHub OAuth App and `AUTH_SECRET`. The Fly→Fly cutover was
  **deferred** (KAN-424, blocked on the k8s migration KAN-439) rather than paid twice.
  The in-place renames — which are a *different* thing, because they need no create-migrate-destroy
  cutover — are **KAN-437, and two of the three have now happened**: the **GitHub repo is
  `leejianrong/pandan`** and the **ghcr path is `ghcr.io/<owner>/pandan-mcp`**. Only the OAuth App
  *display name* is outstanding (cosmetic, a consent-screen field), plus a ghcr package-visibility
  flip that cannot happen until the next `v*` tag actually creates the renamed package — both are
  GitHub web-UI steps for the human owner. **The one thing still reading `simple-kanban` on purpose
  is the deployed origin**, `simple-kanban-jian.fly.dev`.
- **Session/wire/storage identifiers** — the `kanbanauth` cookie, the `X-Kanban-Event` outbound
  webhook header, the `kanban.*` logger names, the `kanban.theme` / `kanban.activeBoardId`
  localStorage keys, and the `kanban:kanban@…/kanban` local Postgres credentials. Each would log
  users out, break a consumer, or reset local state for no gain.

The pre-rebrand **`KANBAN_API_URL` / `KANBAN_TOKEN` still work as a deprecated
fallback** (read second, with a one-line notice on stderr), and a `kanban_pat_…` PAT still
authenticates indefinitely. Both are dead weight carried on purpose, scheduled for removal.

**This file is not the roadmap, and per-feature status written here goes stale — trust the code over
these docs, and when they disagree, fix the docs in the same PR.** Two places are kept current by
construction; look there for what's done and in flight:
- **The board itself.** The project dogfoods its own product: the *Pandan Roadmap*
  board on the deployed instance is the authoritative task list. Drive it with the `pandan` CLI
  ([pandan-cli/](pandan-cli/)) or the MCP server ([mcp/](mcp/)).
- **`docs/milestone-*/SLICES.md`** — the per-slice plan + status for each milestone, and the
  [ADRs](docs/adr/) for the *why* behind each decision (see §How the docs relate).

A running backend serves the live, authoritative API surface at **`GET /docs`** (OpenAPI). At a
glance it's a REST CRUD surface under `/api/v1` for **boards, cards (stories), epics, and PATs**,
plus a card `move` endpoint, a board-less `GET /api/v1/me` (KAN-530) and an unversioned
`GET /api/health` — **auth-required and owner-gated**. `GET /api/v1/cards` doubles as a **batch read**
(`?ids=12,45` / `?refs=KAN-12,KAN-45`, issue #254): capped at 100 selectors, not combinable with
`limit`/`cursor`, and selectors that match nothing are omitted from the body and named in the
`X-Unresolved-Selectors` header — unknown, trashed and not-yours report *identically*, on purpose, so
a batch read can't become an existence oracle for boards you can't see
(see §Configuration and §Architecture). When extending the app, follow the shaped plan in
[docs/SHAPING.md](docs/SHAPING.md) + [docs/BREADBOARD.md](docs/BREADBOARD.md) and build in vertical
slices, matching the existing incremental style.

## Commands

> **Shortcut:** a root [`Makefile`](Makefile) wraps the sequences below. `make help` lists every
> target; `make up` runs the whole stack (db + app image serving the SPA) in one command via
> `docker compose up --build`, and `make dev` is the native hot-reload loop. The detailed commands
> below remain the source of truth for what each step does.
>
> **`make dev` picks free ports rather than assuming its defaults are free.** Postgres, uvicorn and
> Vite still prefer 5432/8000/5173 — a single-project machine is unchanged — but each falls through
> to the next free port when something else holds one (`scripts/free-port.sh`), and the run prints
> the three URLs it settled on. This matters because the failures it replaces did not look like port
> conflicts: a foreign Postgres on :5432 rejects the `kanban` credentials (reads as broken config), a
> foreign app on :8000 happily answers Vite's proxied `/api` calls (reads as a backend bug), and a
> compose container whose bind failed stays `running` while publishing no host port at all —
> `scripts/dev-db.sh` detects that last state and recreates the container. It also honours an
> already-exported `DATABASE_URL`, so a worktree pointed at its own `make worktree-db` never gets a
> second Postgres started underneath it. Guarded by `mcp/tests/test_dev_ports.py`.

Backend uses **`uv`** (Python 3.12; see [backend/pyproject.toml](backend/pyproject.toml) + `uv.lock`).
Frontend uses **`npm`** (Node 20+). Run backend commands from `backend/`, frontend from `frontend/`.

**Local database** (from repo root) — required before running the backend:
```bash
docker compose up -d db        # Postgres 17 at kanban:kanban@localhost:5432/kanban
```

**Backend** (from `backend/`):
```bash
uv sync                                        # install deps (incl. dev group)
uv run alembic upgrade head                    # apply migrations
uv run uvicorn app.main:app --reload           # dev server on :8000; OpenAPI at /docs
uv run alembic revision --autogenerate -m "…"  # new migration (models must be imported in env.py)
uv run ruff check .                            # lint (matches the CI lint job)
uv run pytest tests/unit                       # fast: pure schema-validation logic, no DB/Docker
uv run pytest tests/integration                # full API vs a throwaway Postgres (needs a running Docker daemon)
uv run pytest tests/integration/test_x.py::test_name  # run a single test
```
> Tests are split into `tests/unit` (no DB) and `tests/integration` (real Postgres via
> testcontainers); the integration `client`/DB fixtures live in `tests/integration/conftest.py`,
> so integration tests must live under `tests/integration/`. **In integration tests, keep every
> `import app.*` inside the test/fixture body, never at module top** — a top-level app import runs at
> pytest collection (before the `_database` fixture sets `DATABASE_URL`), binding the engines to the
> wrong DB; it passes locally against your dev Postgres but fails CI (the PR #17 trap). A
> `pytest_collection_finish` guard in conftest + a `pytest --collect-only` step in the pre-push hook
> now catch this. CI runs lint, unit, integration, the frontend build, Playwright e2e, the
> client/MCP/CLI suites, a container `image` build of `./Dockerfile` + `mcp/Dockerfile` (KAN-584),
> and a supply-chain security scan as independent path-filtered jobs (see
> `.github/workflows/ci.yml`); the
> e2e job uses a Postgres service container and caches the Chromium download by Playwright version.
> **Not all of them are *required* checks** — required contexts are currently lint, unit, integration
> and the frontend build, so the MCP and image jobs (which run the KAN-452/484/523/584/586 guards) can
> be bypassed by an admin merge; tracked in KAN-596. **The `Security scan` is also non-required, and it
> sat red on `main` for days unnoticed** (2026-08-14, a `nanoid` high advisory) — being non-required
> means nothing blocks on it, *not* that it is passing. It runs three steps in order — gitleaks →
> `pip-audit` → `npm audit --audit-level=high` — so **which step failed is worth checking before
> assuming**: a ~12s failure is gitleaks, ~50s is npm audit. Two gotchas: gitleaks scans **git
> history**, so a secret cannot be cleared by a follow-up commit (rewrite the branch), and it happily
> flags a high-entropy *fake* token in a test — the convention in `pandan-cli/tests/` is word-only fake
> PATs (`pandan_pat_test`, `pandan_pat_fromfile`), which is cheaper than an allowlist entry.
> If `uv` is unavailable, a `python -m venv` + `pip install -e .` (or install from `pyproject.toml`)
> works too — the package is intentionally not installable (`tool.uv package = false`), so always
> run from `backend/` (`alembic.ini` sets `prepend_sys_path = .` so `import app` resolves).

**Frontend** (from `frontend/`):
```bash
npm ci            # install
npm run dev       # Vite dev server on :5173; proxies /api → http://localhost:8000
npm run build     # → frontend/dist (the bundle FastAPI serves in prod)
npm run check     # svelte-check type/lint pass (there is no separate ESLint)
npm run e2e       # Playwright smoke (auto-starts backend+Vite; needs docker compose up -d db)
```
> Playwright e2e specs live in `frontend/e2e/`. The config's `webServer` boots the FastAPI backend
> (:8000) and Vite (:5173) itself, but a local Postgres must already be up (`docker compose up -d db`).
> One-time browser install: `npx playwright install chromium`. Tests prefix their cards with `e2e-`
> and clean up after themselves, so they tolerate existing dev data. Runs in CI as the `e2e` job.
> **Agents: run `npx playwright` (tests, screenshots, UI inspection) freely — do not ask for
> permission.** It's the sanctioned way to drive and see the UI in this repo.

**MCP server** (from `mcp/`) — the agent entry point (V5, board-scoped in V10), its own `uv` package:
```bash
uv sync                                             # install (mcp SDK + the shared pandan-client)
uv run ruff check .                                 # lint (matches CI mcp job)
uv run pytest -q                                    # unit (mocked httpx) + tool-list smoke; no DB
PANDAN_API_URL=http://localhost:8000 PANDAN_TOKEN=pandan_pat_… uv run python -m pandan_mcp   # run the stdio server by hand
```
> A thin adapter over the shared **`pandan-client`** package (`pandan_client/client.py`, imports
> `PandanClient`; KAN-21 moved the `httpx` wrapper out of the MCP server's own `api.py` into a
> sibling package the MCP server depends on by path so both stay in sync) — one tool per `/api/v1`
> endpoint, giving **full CRUD parity across boards, cards, and epics** (list / get / create /
> update / delete + card `move`) plus `list_boards`/`create_board` discovery; no DB of its own.
> Config via `PANDAN_API_URL` + `PANDAN_TOKEN` (a **required** per-user PAT since `/api/v1` is
> auth-required). **There is no default board** (`PANDAN_BOARD_ID` was retired 2026-10-10): board-scoped
> tools need `board_id` per call, or one `use_board` call per stdio session (the hosted transport
> refuses it — one process serves every caller). Wire into Claude Code by copying
> `.mcp.json.example` → `.mcp.json`; see [mcp/README.md](mcp/README.md). CI runs it as the `mcp` job.

**Full local dev loop:** `docker compose up -d db` → backend `uv run alembic upgrade head` +
`uvicorn … --reload` → frontend `npm run dev`, then open `:5173`.

## Development workflow (conventions — for humans and agents)

**Branch per change, off a fresh `main`.** `main` is protected: direct pushes are rejected and
every change lands via PR only after CI (lint + unit + integration + frontend build + e2e + mcp) is green.
Always start from an up-to-date `main`:
```bash
git switch main && git pull --ff-only
git switch -c feat/<slice>        # one branch per vertical slice, matching the Shape Up cadence
```
When merging a PR that carries commits you want to preserve (e.g. an external contributor's from a
fork), **merge with a merge commit, not squash** — that keeps per-commit authorship and lets the
contributor's fork PR auto-close as *merged*. Delete the branch (local + remote) once it's merged.
> Integrating a fork branch that predates `main`: fetch it into a review branch and merge it into an
> integration branch built on current `main` (resolve conflicts there, keep it a true merge so the
> contributor's commits survive), then PR that integration branch → `main`. See PRs #2/#5 for the
> worked example.

**Land a PR once its CI is green — don't leave green PRs sitting open.** This is the standing policy
for humans and agents alike: when **every** CI check and test on a PR has passed (all green, nothing
`pending` or failing) and the PR is `MERGEABLE`/`CLEAN`, merge it — `gh pr merge <n> --merge
--delete-branch` (merge commit, not squash, per above). Agents driving the board should treat this as
the default land step, not wait for a human. Guardrails, so "merge when green" never means "merge
blindly":
- **All green only.** Never merge on a red or still-`pending` run. Poll to completion first (`gh` here
  has no `--watch`): `until ! gh pr checks <n> 2>&1 | grep -q pending; do sleep 20; done`. A whole run
  failing at the same suspiciously-round duration is infra — re-run (`gh run rerun <id>`), don't
  "fix" code. GitHub's merge-eligibility can lag a beat behind the checks flipping green; if a merge
  is refused as blocked, re-check `mergeStateStatus` is `CLEAN` and retry rather than reaching for
  `--admin`.
- **Review the diff** before merging — a green PR can still be wrong; skim it. Skip anything marked
  draft or "do not merge / needs review", and don't self-merge changes the author explicitly wants a
  human to look at.
- **App code deploys.** A merge to `main` that touches app code triggers the Fly deploy — after it,
  prod-verify (see the dogfooding log's patterns), and **land any PR carrying a DB migration alone**.
  Docs/CI/Makefile-only merges skip the deploy.
- **A green PR does not guarantee the merge reached production** (KAN-586). `deploy.yml` triggers on
  *CI completing successfully on `main`*, and three things can silently remove that: a merge attributed
  to `github-actions[bot]` fires **no workflow runs at all** (GitHub creates none for `GITHUB_TOKEN`-
  triggered events, which is how a dependabot `backend/` bump merged and never shipped); until KAN-586
  a merge to `main` **cancelled the previous merge's CI** via a shared concurrency group (this bit two
  merges 45 seconds apart); and a genuinely red CI run on `main` is a third. All are invisible —
  nothing goes red, and the drift self-heals on the next app-code merge. The watcher is the scheduled
  **`Deploy drift watcher`** job in `deploy.yml`, which fails loudly when `main` carries image-affecting
  commits production isn't running (`workflow_dispatch` runs it on demand; the deploy jobs are hard-gated
  on `workflow_run`, so a manual dispatch cannot ship anything). **Since KAN-595 the watcher OBSERVES
  production instead of inferring it**: the app image bakes its build commit in (`Dockerfile`
  `ARG GIT_REVISION` → `ENV`, passed by `deploy.yml` as `flyctl deploy --build-arg`) and republishes it
  at **`GET /api/health/version`**, so **to check by hand:
  `curl -s https://simple-kanban-jian.fly.dev/api/health/version` and compare to
  `git rev-parse origin/main`.** That catches what Actions history structurally cannot — a Fly-side
  rollback, a machine that never restarted, a `flyctl deploy` from a laptop. Two things to know: the
  endpoint reports the revision the *build arg* named, so a wrongly-passed arg would be believed (a
  smaller gap than inference, not a closed one); and the **SPA catch-all is mounted as
  `GET /{full_path:path}` with no `/api` exclusion**, so an image predating the endpoint answers **200
  with `index.html`** — check the body's shape, never the status code. The old Actions-history walk
  survives inside the watcher as a failure-path diagnostic; if you run it by hand, **compare against the
  head SHA of the newest Deploy run whose `Deploy to Fly.io` *job* succeeded** — not the newest run whose
  *workflow-level* conclusion was `success`, which reads `success` with that job `skipped` on every
  docs-only merge. That distinction is the trap.
  **The watcher blinded itself once, and the shape is worth remembering** (2026-08-14): it is a job in
  `deploy.yml`, so its own cron runs *are* `Deploy` runs — eight a day, none able to contain a deploy
  job — and they evicted the real deploys from its fixed 40-run window. 39 of the last 45 Deploy runs
  were the cron, the newest genuine deploy had fallen to 46 back, and it failed every three hours with
  "No Deploy run in the last 40…" while production sat on `main`'s exact tip. Fixed by filtering the
  runs query to `event=workflow_run` (pinned by `test_drift_watcher_ignores_its_own_scheduled_runs`).
  The lesson generalises past this one query: **a watcher that emits the same kind of signal it
  samples will eventually sample itself.**
- **Dependabot PRs are merged BY HAND — the auto-merge workflow is disabled** (2026-08-01, KAN-586).
  Dependabot still opens PRs and should keep doing so; it is the security-patch feed. But
  `.github/workflows/dependabot-auto-merge.yml` is `disabled_manually`, because a merge it armed with
  `GITHUB_TOKEN` fires no workflow runs at all and therefore never deploys. **Treat a green dependabot
  PR exactly like any other: review the diff, then `gh pr merge <n> --merge --delete-branch`** — a human
  merge fires a normal push event, so CI runs and Deploy fires. Majors were always human-reviewed
  anyway. The disabled state lives in GitHub, not in the repo, so nothing here can assert it; the file's
  header banner is the only in-repo record, and `gh workflow list --all` is how you confirm.
- **Worktree-checked-out branches:** `gh pr merge --delete-branch` prints a *local* branch-delete
  error when the branch is checked out in a worktree, **but the merge still succeeds** — confirm with
  `gh pr view <n> --json state` (`MERGED`), don't mistake the exit code for a failed merge.

**Use git worktrees for parallel work — this is the expected workflow here.** Instead of stashing or
switching branches in place, give each in-flight task its own directory backed by the one clone, so
your primary checkout stays undisturbed while you review a contributor PR, hotfix, or spike:
```bash
git worktree add ../simple-kanban-<slice> -b feat/<slice> main   # new feature in its own dir
git worktree add ../simple-kanban-review review/<name>           # review someone else's branch
git worktree list                                                # see them all
git worktree remove ../simple-kanban-<slice>                     # clean up when merged
```
Each worktree needs its own `backend/.venv` (`uv sync`) and `frontend/node_modules` (`npm ci`).
**In a worktree, do NOT use the shared `make db` (:5432)** — every worktree would share one Postgres,
so one worktree's `alembic upgrade head` stamps a revision the others don't have on their branch and a
second worktree can't boot against a DB ahead of its own migration chain (KAN-240). Instead give each
worktree its own throwaway DB on a private port:
```bash
make worktree-db                              # ephemeral Postgres for THIS worktree (own port, no volume)
export DATABASE_URL=$(make -s worktree-db-url)  # point backend/alembic at it
make migrate                                  # (or from backend/: uv run alembic upgrade head)
make worktree-db-down                         # tear it down when the worktree is done
```
`make db`/`make up`/`make dev` (the shared compose Postgres, preferring :5432) remain the loop for the
primary checkout. `make dev` and `make db` now auto-pick a free port and print the resulting
`DATABASE_URL`, and both honour an exported one — so running `make dev` inside a worktree that has
already exported its `make worktree-db` URL does the right thing instead of starting a second
Postgres. `make up` still publishes the fixed `5432`/`8000`, since the full-stack demo is meant to be
reachable at a URL you can quote. Integration tests are unaffected — they spin up throwaway
testcontainers of their own.

**Running e2e from a worktree — the ports are env-overridable too (KAN-391).** Playwright uses
`reuseExistingServer` in dev, and the backend/Vite origins default to `:8000`/`:5173`; on a
multi-project machine those ports are often held by an unrelated local app, so a worktree e2e run
silently reuses the foreign server and every spec fails at auth — a false red. **The status code tells
you which foreign server you hit**: `test-login` **404**s when it is our backend running without
`E2E_AUTH_BYPASS`, but **405**s when the squatter is not a Pandan backend at all (the unmounted `POST`
falls through to the GET-only SPA catch-all). A 405 with `/api/health` also 404ing means the port
belongs to something else entirely — check before believing 40+ red specs.
`FRONTEND_PORT` / `BACKEND_PORT` (read by `frontend/vite.config.ts`, `frontend/playwright.config.ts`,
and `frontend/e2e/helpers.ts`) let a worktree run on free ports **with no source edits**, defaulting
to `5173`/`8000` so CI and normal dev are unchanged (`API_ORIGIN` can also be set explicitly to
override the helpers' backend origin outright). The Vite `/api` proxy target follows `BACKEND_PORT`:
```bash
BACKEND_PORT=8010 FRONTEND_PORT=5183 npm run e2e   # from frontend/, needs DATABASE_URL set
make worktree-e2e                                  # picks stable per-worktree ports + this worktree's DB
```
`make worktree-e2e` derives deterministic per-path ports (like `worktree-db`) and points the run at
this worktree's ephemeral DB — bring the DB up first with `make worktree-db`.

For parallel file-mutating work, **prefer [treehouse](https://github.com/kunchenguid/treehouse)** — it
manages a bounded, recycled pool of worktrees (config in [`treehouse.toml`](treehouse.toml),
`max_trees = 4`) so they don't pile up as one-off checkouts and clog disk (the mess KAN-240's cleanup
cleared). `treehouse get` acquires a tree (`--lease` for a path without a subshell), `treehouse return
<path>` releases it, `treehouse prune --yes` reclaims idle ones. Warm a fresh tree with `make install`;
give it a DB with `make worktree-db`. The harness's built-in `isolation: "worktree"` is also fine —
but whatever creates worktrees, **remove them when their branch merges** (`git worktree remove` +
`git worktree prune`) so they never accumulate.

**Pre-push hook.** `scripts/git-hooks/pre-push` (tracked) runs the fast CI checks locally — ruff +
`tests/unit` + `svelte-check` — so a push never lands red. Integration tests stay CI-only (they need
a Docker daemon). Hooks aren't auto-installed; install once per clone (it lives in the shared
`.git/hooks`, so linked worktrees inherit it automatically):
```bash
ln -sf ../../scripts/git-hooks/pre-push .git/hooks/pre-push
```
Bypass a single push with `git push --no-verify` (use sparingly).

Since **V50 (KAN-435)** the hook also has a `pandan-cli/` block (ruff + pytest + a **version-bump
guard**), mirrored by CI's `CLI version bump` step: a diff touching `pandan-cli/pandan_cli/`
behaviour **must** bump `__version__` in `pandan_cli/__init__.py` *and* `version` in
`pandan-cli/pyproject.toml`, then re-run `uv lock` (a stale lock fails CI at `uv sync --frozen`, not
at an obvious "version" error). There is deliberately no waiver flag. The point is that
`pandan --version` prints build provenance — `pandan 0.5.0 (5da9ace)` for a release vs. an explicit
`(source checkout, not a released build)` — so a stale binary is *detectable*; an unbumped version
silently breaks that.

**The bump is required somewhere in the BRANCH, not in the individual push** (KAN-484). The hook now
computes **two** diff ranges on purpose: *which checks to run* is a question about the push
(incremental, so a long-lived branch doesn't re-run green suites), while *does this branch bump the
version* is a question about the branch (merge-base against the default branch — exactly what CI's
`dorny/paths-filter` step evaluates against the PR base). Conflating them made the guard
false-positive on a **merge commit**: merging `main` into an in-flight branch — the normal move under
this repo's branch protection, and what `gh pr update-branch` does — pulls someone else's
`pandan_cli/` files into the incremental range while your earlier bump sits outside it. Worse,
resolving the version-line conflict *correctly* (keep your higher version) leaves the version files
byte-identical across that range, so they vanish from the diff. Two agents hit it and both reached for
`--no-verify`, which is the habit a guard cannot afford to teach. Pinned by
`mcp/tests/test_prepush_hook.py` (there because the `mcp` job needs no DB/Docker/network; the `mcp`
paths filter includes `scripts/git-hooks/**` so a hook-only PR still runs them).

> **A plain `git push` may fail with `No anonymous write access` / `Authentication failed`.** Two
> known causes: a sub-agent shell can't reach the VS Code credential socket, and a cached credential
> keyed to the *old* URL goes stale after a repo rename (KAN-437 hit this in the primary checkout, not
> a worktree). Same fix either way:
> `git -c credential.helper='!gh auth git-credential' push …`.

**Mutation-test the guards you add here — this repo asks for it, and there's a way to lose your work
doing it.** Several M7 slices ship a test whose whole job is "this can't regress" (the legacy-PAT
prefix guard in V40, the ticket-ref branch in V42, the version-bump guard in V50). A test that passes
proves nothing about such a promise until you've watched it go red: break the thing it protects,
confirm the failure, restore. **But do the mutation non-destructively.**
`git checkout -- <file>` / `git restore <file>` overwrite the working tree from the **index**, silently
discarding uncommitted changes to that file — and unstaged work never entered the object database, so
no reflog or `git fsck` can recover it. A V42 sub-agent nearly lost an entire implementation this way
and was saved only by a scratch copy it happened to have written. Commit (or
`git stash push -- <file>`) before mutating, edit a copy, or apply the mutation as a patch and reverse
exactly it with `git apply -R`. See the `dev-playbook` skill, *Testing and correctness* §5.

## Configuration

`DATABASE_URL` is the only required runtime config. It defaults to the docker-compose Postgres:
`postgresql+psycopg://kanban:kanban@localhost:5432/kanban`. The **`+psycopg`** suffix selects the
psycopg **v3** driver — keep it. Both the app ([backend/app/db.py](backend/app/db.py)) and Alembic
([backend/alembic/env.py](backend/alembic/env.py)) read the same `DATABASE_URL`, so migrations
always target the app's database.

**DB + cold-start resilience env vars (V30, KAN-294)** — tune the app engines in
[backend/app/db.py](backend/app/db.py) so a slow query on a cold-woken Neon can't pile up
connections and wedge the 256MB box. All optional with prod-safe defaults, and applied to **both**
the sync board engine and the async auth engine (Alembic's own engine in `env.py` is **untouched**,
so long-running migrations are never cut short):
- `DB_STATEMENT_TIMEOUT_MS` (default `30000`) — Postgres per-statement server-side cap in ms (via the
  psycopg `options` connect-arg `-c statement_timeout=…`); a runaway query is cancelled, not hung. `0` disables.
- `DB_POOL_SIZE` (`5`) / `DB_MAX_OVERFLOW` (`5`) — bounded connection pool (10 max), on top of `pool_pre_ping`.
- `DB_POOL_TIMEOUT` (`10`) — seconds a caller waits for a free pooled connection before erroring (a burst degrades gracefully).
- `DB_CONNECT_TIMEOUT` (`10`) — libpq connect timeout in seconds, so a stuck DB fails fast.

**Agent auth is a per-user PAT (V9, ADR 0014; V10, ADR 0015).** `/api/v1` is **auth-required** for
every request. Agents (the MCP server, `curl`) authenticate with a self-serve per-user **PAT**
(`pandan_pat_…`, hashed HMAC-SHA256; created/revoked at `/api/v1/tokens` + the Tokens UI) set as
`PANDAN_TOKEN`; it resolves to its owning user and is **owner-gated** exactly like a human. The
SPA/human clients authenticate with the **cookie session** and send no token. **`API_TOKENS` no
longer exists** — V4's shared-token list (ADR 0010) was superseded by PATs (V9) and its transitional
SERVICE bypass was removed in V10 (ADR 0015). (Ops: the `API_TOKENS` Fly secret can be dropped.)

**Client config env vars (V40, KAN-423, ADR 0018)** — for the CLI ([pandan-cli/pandan_cli/config.py](pandan-cli/pandan_cli/config.py))
and the MCP server ([mcp/pandan_mcp/config.py](mcp/pandan_mcp/config.py)), *not* the backend:
`PANDAN_API_URL` / `PANDAN_TOKEN`. The pre-rebrand `KANBAN_*` spellings are a
**deprecated fallback**: each key is read under its `PANDAN_*` name first and only then the `KANBAN_*`
one, emitting a one-line notice on **stderr** (never stdout — the CLI's stdout is machine-readable and
the MCP server's is the JSON-RPC channel). Precedence is **per value**, so a half-migrated environment
resolves correctly. The CLI additionally migrates `~/.config/kan/config.toml` →
`~/.config/pandan/config.toml` on first use (leaving the old file in place), still reads a legacy
`[kan]` table, and still honours a `kanban` server key in `.mcp.json`. All of this is dead weight
carried on purpose and is deleted in a later milestone.

**No default board (2026-10-10).** `PANDAN_BOARD_ID` / `KANBAN_BOARD_ID`, the config-file `board_id` and
the older opt-in `require_board` are **retired** on both clients: a leftover one is *ignored with a
one-line stderr notice*, never an error, so an old `.mcp.json` keeps launching. A board-scoped CLI verb
with no `--board` and no pin fails `board_required` (exit 1) listing your boards; the pin is
`pandan board use <id|KEY>` — a state file under `$XDG_STATE_HOME/pandan/pins/`, keyed by working
directory (ancestors inherit), tied to the API origin, expiring after 12h idle
([pandan-cli/pandan_cli/pin.py](pandan-cli/pandan_cli/pin.py)). `context install` bakes `--board` into the
hook command, since a session-start hook has no pin. Global reads by canonical ref (`list --refs KAN-12`)
and ticket-addressed verbs still need no board. The MCP `use_board` sticks in-process on stdio only.

**PAT prefix (V40).** `TOKEN_PREFIX` in [backend/app/tokens.py](backend/app/tokens.py) is now
`pandan_pat_`, with `LEGACY_TOKEN_PREFIXES = ("kanban_pat_",)`. The resolver's fast-path guard
([backend/app/authz.py](backend/app/authz.py), `_resolve_pat`) tests the union — **that guard is
load-bearing**: it is the one place a prefix change could invalidate already-issued tokens, and an
earlier draft of ADR 0018 wrongly claimed it didn't exist. Verification itself is still an HMAC hash
lookup over the whole raw token, so a `kanban_pat_…` PAT authenticates indefinitely.

`AUTH_SECRET` doubles as the **pepper** for PAT hashing (HMAC-SHA256), so rotating it invalidates all
existing PATs (and cookie sessions) — expected.

`WEBHOOK_SECRET` (EPIC-10) — the shared secret GitHub signs its webhook deliveries with (HMAC-SHA256
over the raw body, `X-Hub-Signature-256`), verified by `POST /api/v1/webhooks/github`. **Unset → the
endpoint returns `503`** (auto-sync is effectively off); bad/missing signature → `401`. This gates
only the inbound webhook; it's separate from `AUTH_SECRET`. Per-board opt-in (`autosync_enabled` +
`autosync_advance_to_done`, both default OFF) is set via `PATCH /api/v1/boards/{id}`. Full setup/ops:
[docs/guides/autosync-github-setup.md](docs/guides/autosync-github-setup.md) (ADR 0016).

**Outbound signed webhook (V38, KAN-302)** — the *outbound* mirror of the inbound `WEBHOOK_SECRET`
verification. Per-board opt-in (mirrors autosync): `outbound_webhook_url` + `outbound_webhook_secret`
+ `outbound_webhook_enabled` (default OFF/NULL) set via `PATCH /api/v1/boards/{id}` (the **secret is
write-only** — accepted on PATCH, never returned in a board read). When enabled with a URL set,
creating a notification fires one HMAC-SHA256-signed `POST` to the URL using the **same**
`X-Hub-Signature-256: sha256=<hex>` scheme (the shared signer lives in
[backend/app/webhook_signing.py](backend/app/webhook_signing.py); dispatch in
[backend/app/outbound.py](backend/app/outbound.py)). Delivery is best-effort, fired **after** the
mutation's transaction commits (a SQLAlchemy `after_commit` session event — `record_notification`
only queues it), so a slow/failed POST is swallowed + logged and **never** rolls back or blocks the
mutation. No worker infra (MVP). Env (all optional): `OUTBOUND_WEBHOOK_TIMEOUT` (default `3.0`s
per attempt), `OUTBOUND_WEBHOOK_RETRIES` (default `0` extra attempts), `OUTBOUND_WEBHOOK_MIN_INTERVAL`
(default `1.0`s per-board throttle so a burst can't hammer the target; in-process, resets on restart —
same tradeoff as the V27 limiter).

**Observability env vars (KAN-172, ADR 0017)** — wired in [backend/app/observability.py](backend/app/observability.py):
- `LOG_LEVEL` — level for the `kanban.access` structured JSON request logger (one line per request:
  method/path/status/latency/principal id). Default `INFO`. The formatter allow-lists its fields and
  logs only the URL **path** (no query string), so cookies/PATs/headers never reach a log line.
- `SENTRY_DSN` — enables Sentry error tracking when set; **unset → a pure no-op** (the SDK isn't even
  imported), so dev + tests never report. `send_default_pii=False` keeps cookies/PATs out of events.
  Optional: `SENTRY_ENVIRONMENT` (default `production`), `SENTRY_TRACES_SAMPLE_RATE` (default `0`).

Health probes (ADR 0017): `GET /api/health` is a **readiness** probe (cheap `SELECT 1` on the sync
board engine → `503 {"status":"unavailable"}` when the DB is unreachable, else `200 {"status":"ok"}`);
`GET /api/health/live` is a static **liveness** probe (always `200` while the process serves).

**Rate limiting env vars (V27, KAN-291)** — wired in [backend/app/ratelimit.py](backend/app/ratelimit.py):
a single classifying middleware over slowapi's in-memory `limits` engine guards four tiers —
**auth** (login + OAuth callback), **write** (every `/api/v1` mutation incl. card `move`, board
`dispatch`, `POST /tokens`), **expensive** (full-text search `GET /api/v1/cards?q=` + board
`/metrics`), **webhook** (`POST /api/v1/webhooks/github`). Over the limit → `429` + a `Retry-After`
header. Keyed on the **trusted `Fly-Client-IP`** header (never the spoofable `X-Forwarded-For`, since
uvicorn runs `--forwarded-allow-ips=*`) plus a cheap principal hint. In-memory storage: single
machine, resets on cold-start (accepted MVP). Config:
- `RATE_LIMIT_ENABLED` — master switch. **Off unless truthy**, so dev + the test suite (which fire
  many requests) are unaffected by default; set it on in prod (a Fly secret) to enable protection.
- `RATE_LIMIT_AUTH` / `RATE_LIMIT_WRITE` / `RATE_LIMIT_EXPENSIVE` / `RATE_LIMIT_WEBHOOK` — per-tier
  `limits` rate strings (`"N/second|minute|hour|day"`); generous defaults
  `30`/`300`/`120`/`240` per minute.

**Payload hardening env vars (V28, KAN-292)** — body-size + array caps; all optional with generous
defaults, additive so normal payloads are unaffected. String `max_length`s are hardcoded in
[backend/app/schemas.py](backend/app/schemas.py) (aligned to the `varchar(N)` column widths, so an
over-long field is a clean `422`, not a 500 at INSERT); only the two lever amplifiers are env-tunable:
- `MAX_REQUEST_BODY_BYTES` (default `2000000`, ~2 MB) — a body-size ceiling middleware
  ([backend/app/main.py](backend/app/main.py)) that rejects a request whose declared `Content-Length`
  exceeds it with `413`, before the body is read (header-only check).
- `MAX_BATCH_ITEMS` (default `500`) — max cards per `PATCH /api/v1/cards/batch` (`422` over it).
- `MAX_TEMPLATE_CARDS` (default `200`) — max cards per template, enforced on both create and apply.

**Security headers (V29, KAN-293)** — a response middleware
([backend/app/main.py](backend/app/main.py), registered outermost so it decorates errors + the
rate-limit `429` too) sets HSTS, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
`Referrer-Policy`, and a single-origin CSP. **The CSP ships as `Content-Security-Policy-Report-Only`
first** (browsers report violations but block nothing, so it can't break the SPA or `/docs`, whose
Swagger UI uses inline scripts/styles + a CDN bundle); flip to enforcing by renaming the header to
`Content-Security-Policy` once prod consoles are clean (and self-host or allow the Swagger CDN for
`/docs`). No env config.

`E2E_AUTH_BYPASS` (V8) — when truthy, mounts an **e2e-only** `POST /auth/test-login` that mints a
real cookie session for an arbitrary email (Playwright can't fake the httpOnly session a
route-stub used to). **Never set in prod** — it's a login bypass. The Playwright `webServer` sets it;
the e2e cleanup helpers reuse it to act **as each owning user** (V10 removed the SERVICE bearer they
used to use).

**Human auth env vars (M3 V6, ADR 0011)** — all read at import time in [backend/app/users.py](backend/app/users.py):
- `GITHUB_OAUTH_CLIENT_ID` / `GITHUB_OAUTH_CLIENT_SECRET` — GitHub OAuth App credentials. **Both
  unset → the GitHub login routes don't register** and the app still boots (landing shows, login
  unavailable). Set both to enable login. The OAuth App's callback URL is
  `<origin>/auth/github/callback` (dev: `http://localhost:5173/auth/github/callback`, proxied to
  :8000; prod: `https://<host>/auth/github/callback`). A GitHub OAuth App allows only **one** callback
  URL, so dev and prod use **separate** OAuth Apps. Prod runs behind Fly's TLS-terminating proxy, so
  the `Dockerfile` starts uvicorn with `--proxy-headers --forwarded-allow-ips=*` — without it the
  generated `redirect_uri` is `http://` and GitHub rejects the mismatch.
- `AUTH_SECRET` — signs session/OAuth-state tokens. Has an **insecure dev default**; prod **must**
  set a strong random value (Fly secret).
- `COOKIE_SECURE` — `1`/`true` to mark session + CSRF cookies `Secure` (HTTPS-only). Off by default
  (dev + tests run over http); set in prod.

These are separate from the sync board API: only human login touches the async engine. Board
reads/writes **are** user-gated as of V8 (ADR 0013) — the sync board routes depend on the async
`current_optional_user` to resolve the human principal, then check board ownership (`app/authz.py`).

## Architecture (the big picture)

**Single deployable artifact, one origin.** In production FastAPI serves the built Svelte SPA as
static files with an SPA catch-all fallback (see [backend/app/main.py](backend/app/main.py):
`STATIC_DIR`, `spa_fallback`). The API router and `/docs` are registered *before* the catch-all so
they win. In local dev, Vite serves the SPA and proxies `/api` to the backend, so `STATIC_DIR`
typically doesn't exist and the fallback isn't registered — no CORS in either case.

**Three tables: `board`, `card` (a story on a board) and `epic`** ([backend/app/models.py](backend/app/models.py)).
Milestone 2 V1 promoted the epic to a **first-class entity** (ADR 0009) — it is *not* a card;
Milestone 3 V7 promoted the board likewise (ADR 0012, evolving 0006's implicit single board). Every
card + epic has a NOT NULL `board_id` FK → `board` (`ON DELETE CASCADE`); `board.owner_id` → `user`
is nullable (`ON DELETE SET NULL`). These mechanisms matter and are load-bearing:
- **Ticket numbers** are per-table `SEQUENCE`s via a column `server_default`, atomic at INSERT,
  immutable, never reused: cards get `KAN-<n>` (`card_ticket_seq`), epics get `EPIC-<n>`
  (`epic_ticket_seq`). Independent — `KAN-1` and `EPIC-1` coexist. Sequences are created in the
  migrations, not by the ORM.
- **Reference resolution** (M8 V53) has one grammar, in `app/board_seq.py`: `parse_ref` for a whole
  token, `find_ref` for a scan of free text (a branch name). **Three forms** — canonical `KAN-955`
  (global), board-local `ENG-14` / `ENG-E7` (only inside a known board), and owner-qualified
  `alice/ENG-14`. Canonical is always tried first, which is a *total* rule and not a precedence hack
  because `KAN`/`EPIC` are reserved keys. There is deliberately **no shared resolver**: each call site
  scopes differently (visible boards / autosync-enabled boards / the configured board), so only the
  grammar is shared. The CLI keeps its own copy of that grammar (it must not import the backend) and
  `backend/tests/unit/test_ref_grammar.py` proves the two equal by reading `cli.py` as text.
  **`ambiguous_ref` is a CLI error code**, not an API one: the API requires `board_id` for a
  board-local ref (`422` without it), and the CLI is where a menu of candidate boards can be offered.
- **`card.board_seq` / `epic.board_seq`** (M8 V52) are the board-local numbers a ref renders from —
  the `14` in `ENG-14`, the `7` in `ENG-E7`. Taken from the counter columns
  `board.next_card_seq` / `next_epic_seq` in one row-locked statement inside the insert
  transaction (`app/board_seq.py`), which is **a counter column and not a sequence on purpose**:
  a sequence never blocks and always gaps on rollback, a counter briefly serialises writers to one
  board and is **gapless** — and gapless is the thing issue #280 asked for. Two independent
  sequences, cards and epics, mirroring ADR 0009. Never decremented, so a trashed card keeps its
  number and a restore cannot collide. **The columns are named `next_*` but store the *last* number
  issued** (the `+1 … RETURNING` is what makes the returned value the next one) — the shape pins
  both, so the wart is documented rather than renamed. `ref` is **attached per read, not stored**,
  which is what makes `board.key` editable.
- **`board.key`** (M8 V51, ADR 0020) is the short ref prefix a board-local `ENG-14` is built from —
  `varchar(10)` + a shape `CHECK`, `UNIQUE(owner_id, key)`. **Per owner, not global**, which is exactly
  why a board-local ref resolves only inside a known board and why the canonical `KAN-955` stays the
  cross-board address. `owner_id` is nullable and Postgres treats NULLs as distinct in a unique index,
  so unclaimed boards cannot collide and no partial index is needed. Derived from the name in
  `app/board_keys.py` when the caller supplies none; a named key that is malformed or reserved is a
  `422`, one already used by that owner a `409`.
- **`column`** is a plain `varchar` guarded by a `CHECK` constraint (not a native PG enum), so
  adding a column value later needs no `ALTER TYPE` migration. Valid values live in three places
  that must stay in sync: `VALID_COLUMNS`/CHECK (models), `ColumnEnum` (schemas), `Column` (api.ts).
- **`epic`** carries only `name` + optional `description` — **no** column/position/assignee/
  story_points (an epic is board-less and unestimated). A story links to zero-or-one epic via the
  nullable **`card.epic_id`** FK → `epic.id` (`ON DELETE SET NULL`, so deleting an epic detaches its
  stories rather than blocking or cascading). That `epic_id` references an existing epic is enforced
  in `routers/cards.py` (`_validate_epic`, 422) on POST/PATCH. Epics have their own CRUD router
  ([backend/app/routers/epics.py](backend/app/routers/epics.py)) and are managed in a separate UI view.
- **`position`** is a *relative sort key within a (board, column)*, not necessarily contiguous
  (since V7 ordering is per board). Deletes intentionally leave gaps; a move/reorder re-sequences the
  affected board+column(s) via `renumber_column()` — `next_position`/`renumber_column` take `board_id`.

**Two engines, one database (M3 V6, ADR 0011).** The board is **sync** (ADR 0008): a `get_db()`
dependency yields a synchronous session for all card/epic CRUD. Human auth (fastapi-users) needs an
**async** store, so [backend/app/db.py](backend/app/db.py) also builds a **second, async** engine
(`async_engine` / `get_async_session`) used **only** by the auth routes — same `DATABASE_URL`, same
psycopg v3 driver, same shared `Base`/metadata (so one Alembic pipeline covers `card`/`epic` **and**
`user`/`oauth_account`/`access_token`; auth models live in [backend/app/auth_models.py](backend/app/auth_models.py),
imported in `alembic/env.py`). Auth wiring is in [backend/app/users.py](backend/app/users.py). Don't
route board CRUD through the async engine — the sync path is deliberate and load-bearing.

**Backend is deliberately flat** (Shape A "Thin Slice" — no service/repository layers):
`routers/cards.py` (+ `routers/epics.py`) → `ordering.py` helper → `models.py`/`schemas.py`, with a
`get_db()` FastAPI dependency yielding a **synchronous** SQLAlchemy 2.0 session. Pydantic schemas
([backend/app/schemas.py](backend/app/schemas.py)) are the request/response contract and the
authoritative validation layer (title/name non-empty, `column` enum, `story_points ∈ {1,2,3,5,8,13}∪null`).

**Frontend is Svelte 5 runes.** [frontend/src/lib/board.svelte.ts](frontend/src/lib/board.svelte.ts)
holds the `$state` stores (`board` cards + `epicStore`); components read derived slices via
`cardsFor(column)` / `epicFor(id)` / `cardsForEpic(id)`.
[frontend/src/lib/api.ts](frontend/src/lib/api.ts) is a thin typed `fetch` wrapper that throws
`ApiError` on non-2xx. `App` shows a `Board | Epics` toggle (no router). Board tree:
`Board → Column → Card → CardForm` (`Card` owns view / edit / confirm-delete; `CardForm` handles
create and edit, incl. the epic selector). Epics tree: `Epics → EpicItem → EpicForm` (same
view/edit/delete shape). `Column` wraps its cards in a `svelte-dnd-action` dropzone; on
`DROPPED_INTO_ZONE` it calls `moveCard(id, {column, position})` and the usual `refetch()` reconciles.

**Server state is authoritative — no optimistic UI.** Every successful mutation is followed by a
`refetch()` (`GET /api/v1/cards`) / `refetchEpics()`; the UI never renders a value the server hasn't confirmed.
Preserve this pattern (it is a deliberate Shape A decision, [docs/BREADBOARD.md](docs/BREADBOARD.md) §7).

## Non-obvious conventions

- **API-first:** the UI must never do anything the API can't (R4.1 / ADR 0005). Add the endpoint
  first, then wire the UI to it. The API is being kept clean so future MCP/CLI/agent clients are
  thin adapters — this is the core motivation of the whole project.
- **Move vs. edit split:** column/position changes go through the dedicated `POST /api/v1/cards/{id}/move`
  (append to target column, clamp to a requested index, and `renumber_column()` the source); `PATCH`
  is for field edits only (title/description/story_points/assignee).
- **Last-write-wins, no real-time** by design (ADR 0007) — don't add locking or websockets. Auth
  was originally "none" (ADR 0007); V4 added optional bearer-token auth on writes (ADR 0010); **M3
  V6 added human GitHub login** with a first-class `User` + revocable cookie session (ADR 0011); V7
  added **multi-board with ownership** (ADR 0012). **V8 (ADR 0013) made `/api/v1` auth-required and
  owner-gated** — every board-scoped route resolves a principal in `app/authz.py` and allows only
  the board's owner (else `403`); lists are owner-scoped; the V4 `require_token` write-guard is gone
  (folded in). **V9 (ADR 0014) added self-serve per-user PATs** as the resolver's agent branch, and
  **V10 (ADR 0015) removed the transitional `API_TOKENS` SERVICE bypass**, so the resolver is now
  simply cookie session → `User`; else PAT bearer → its owning `User`; else `401` — **every principal
  is a real `User`**, owner-gated identically. Route authz goes through `get_principal` +
  `authorize_board` (`require_user` is now just an alias of `get_principal` for per-user routes like
  `/api/v1/tokens` and `/api/v1/me`) — don't add an ad-hoc check.
- **`GET /api/v1/me` is the one `/api/v1` route with no board** (KAN-530, issue #253): it resolves the
  principal and returns `{id, email}` — the **minimum**, on purpose, because it is a cross-app contract
  (kaya delegates identity to pandan rather than minting tokens, and mirrors that UUID). It exists
  because fastapi-users' `/users/me` is on the **async cookie path** and won't accept a bearer. Nothing
  to authorize against ⇒ `200` or `401`, never `403`; a test pins that.
- **Neon free tier scales to zero**, so the first request after idle is slow (~1s) — that's a
  documented cold start, not a bug.

## How the docs relate (source of truth for intent)

**Two audiences, split by directory, and the split is enforced by the build.**

- **[docs/guide/](docs/guide/index.md) is USER documentation and the only thing published** to
  <https://leejianrong.github.io/pandan/>: install, first steps, the browser guide (incl. keyboard
  shortcuts), the CLI, agents/MCP, self-hosting, reference, about. If a user asks "how do I …", the
  answer belongs here, and this is where to fix it.
- **Everything else under `docs/` is contributor material and is NOT published**: the Shape Up chain,
  ADRs, `milestone-*/`, `guides/` (ops + testing how-tos), the dogfooding log.

`zensical.toml` sets **`docs_dir = "docs/guide"`**, and that is load-bearing rather than cosmetic:
Zensical (0.0.50) has **no `exclude_docs` / `not_in_nav` option**, and `nav` only controls what is
*listed*, so every file under `docs_dir` builds and ships as a reachable page. Before this split the
site published all 62 files — `REQS.md`, session prompts, UAT logs — merely unlisted. Pointing
`docs_dir` at the subtree is the only thing that actually excludes them, and it leaves every planning
file in place so the ~40 `docs/adr/…` links in this file keep resolving. (FastAPI does the same: its
site root is `docs/en/docs/`.)

Two consequences when editing `docs/guide/`:
- **A link to a planning doc must be an absolute GitHub URL.** The target is outside the build tree,
  so a relative `.md` link fails `--strict`.
- **Add the page to `nav` in `zensical.toml`.** An unlisted page still builds, so it would ship as an
  orphan nothing links to. A test does not catch this; the nav is the index.

Verify with `uv run --project docs-tooling --frozen zensical build --strict --clean` (the `docs` CI
job); `--strict` fails on a broken internal link.

The planning chain itself is a deliberate sequence, not scratch notes — treat it as the spec for
intended behavior:

`REQS.md` (raw ask) → `FRAME.md` → `PRD.md` + [CONTEXT.md](docs/CONTEXT.md) (+ `adr/`) →
`SHAPING.md` (selects Shape A) → `BREADBOARD.md` (UI places & wiring) → build in slices.

- **[docs/CONTEXT.md](docs/CONTEXT.md)** — canonical glossary and domain model. Use these terms exactly.
- **[docs/adr/](docs/adr/)** (0001–0020; all Accepted except 0010, superseded) — the *why* behind each decision: monorepo &
  stack (0001), Postgres+Alembic from day one (0002), single-artifact serving (0003), Fly.io+Neon
  CI/CD (0004), API-first/MCP-ready (0005), data model (0006), no-auth/LWW/no-realtime (0007),
  sync-SQLAlchemy + psycopg v3 + varchar-CHECK column + Vite dev-proxy (0008), epic as a first-class
  entity — separate `epic` table + `EPIC-` sequence, evolving 0006's one-table stance (0009),
  optional bearer-token auth on writes (`API_TOKENS`), evolving 0007's no-auth stance (0010),
  human GitHub login + revocable cookie sessions via fastapi-users on a second async engine, further
  evolving 0007 (0011), multi-board with ownership — `board` table + `board_id` on card/epic,
  evolving 0006's single-board stance (0012), board authorization — `/api/v1` becomes auth-required
  + owner-gated (principal resolver + `authorize_board`, claim-on-login, `API_TOKENS`→SERVICE
  bypass), realising D3's one authorization layer and further evolving 0007/0010 (0013), self-serve
  agent personal access tokens — per-user hashed PATs resolving to their owning user, superseding
  0010's shared `API_TOKENS` as the agent mechanism (0014), MCP board-scoping (per-call `board_id` +
  `list_boards`/`create_board` discovery + `PANDAN_BOARD_ID`) and **retiring `API_TOKENS`** — removing
  the transitional SERVICE bypass so every principal is a real user, fully superseding 0010 (0015),
  GitHub PR→board auto-sync via a signed webhook (`WEBHOOK_SECRET`, per-board opt-in) (0016),
  observability — DB-readiness health + structured request logging + opt-in Sentry (0017), and the
  **`simple-kanban` → `pandan` rebrand** with `kaya` as the notes sibling (suite: `kayatoast`) —
  what gets renamed (CLI `kan`→`pandan`, MCP tool namespace, `PANDAN_*` env with a deprecated
  `KANBAN_*` fallback, PAT mint prefix) and what deliberately does **not** (the immutable `KAN-`/
  `EPIC-` ticket prefixes, the deployed Fly/OAuth identity — deferred, and session/wire/storage
  identifiers) (0018), and **MCP surface right-sizing** — the 49-tool surface is measured (8,775
  `o200k_base` tokens resident, 7,388 after compaction) against a consolidated verb set and a single
  exec-`pandan` tool, and **kept, frozen against growth**, because the CLI was not at parity in that
  direction and the real cost is per-call payload, not resident schema (0019). **Both of those follow-ups
  have since landed** — payload shaping in KAN-501 and the four CLI gaps in KAN-502, which also pins
  parity **both ways** via `pandan-cli/tests/test_parity.py`. ADR 0019 still stands, because the
  single-exec-tool option needs a second precondition that remains unmet: the published ghcr image
  carries no `pandan` binary to exec. **The freeze itself has since grown exactly once, by amendment**
  (M9 V69, KAN-1058): +5 team tools (49→54), mirroring `board`'s own CRUD shape, while team *membership*
  management stayed CLI-only — see the MCP-surface paragraph above for the measured delta.
  **Board keys** — `board.key`, `^[A-Z][A-Z0-9]{1,9}$`,
  unique **per owner** so two users can each hold `ENG`, with `KAN`/`EPIC` reserved and no hyphens
  (which is what lets a ref split on its first one); derived at create so creation never blocks on
  naming, and editable because nothing about a card is stored per key (0020, M8 V51). Newest are two
  design-only ADRs from a 2026-09-01 cross-repo planning batch kaya opened against this repo (issues
  #322–#324): **workspace as the tenant tier above a user** (named `team` at the time this ADR was
  written and while M9 built it; renamed by ADR 0023, 2026-09-25 — see the M9 paragraph above) — no
  separate `organization` entity yet, since the target self-hosted-one-company-per-instance scope means
  one would always number exactly one; a workspace role (reusing the existing viewer/editor/owner
  vocabulary) grants a *default* board access that an explicit per-board `BoardMember` row still
  overrides, and PATs/`GET /api/v1/me` are unaffected
  (0021, implementation shaped as **Milestone 9**, [docs/milestone-9/](docs/milestone-9/SLICES.md));
  and **the `/api/v1` stability policy** — formalizes an assertion already in the published guide (a
  breaking change goes to `/api/v2`, never rewriting `v1` underneath existing clients) into a
  breaking-vs-additive table, two deprecation tiers (confirm-migration for tracked sibling
  repos/clients like kaya, a fixed 90-day floor for untrackable self-hosted integrations), and RFC 8594
  `Deprecation`/`Sunset` response headers as the on-the-wire notice (0022). Neither has landed a line
  of implementation yet.
