---
name: pandan
description: >-
  Read and write the Pandan board from an agent or the command line using the `pandan` CLI —
  the primary interface — with the `mcp__pandan__*` MCP tools as the fallback. Use whenever the task
  is to look at, create, update, move, or organise cards/epics/boards on Pandan (the board at
  simple-kanban-jian.fly.dev or a self-hosted instance): "add a card", "what's on the board", "move
  ENG-12 to done", "list my epics", "find card ENG-14", "which board am I on", "write up these stories", "break this into an epic", "track this work on kanban". For orchestrating a whole backlog as
  a scrum-master, see the pandan-pm skill; this skill is the tool reference it builds on.
---

# Driving Pandan with the `pandan` CLI

Pandan is API-first: every board action is a plain `/api/v1` REST call, and there are two thin
clients over it. The **`pandan` CLI is the primary way to drive the board** — it's a single binary, easy
to shell out to, scriptable, and works in CI. The **MCP server (`mcp__pandan__*` tools) is the
fallback**, for when the CLI isn't installed or errors. Cards, boards, epics, labels, saved views,
card templates, dependencies, work-links, comments, dispatch/claim, needs-human handoff, metrics and
the activity feed are all reachable from either.

> CLI/MCP parity is asserted mechanically in both directions by `pandan-cli/tests/test_parity.py`
> (ADR 0019); the only CLI verbs with no MCP twin are local ones (`login`, `config`, `context`, bare
> `overview`, `board use/current`). Cite the test, not "full parity".

Prefer `pandan`. Drop to MCP only when you have to, and say why when you do.

## Setup

`pandan` needs two config values (the server and your token), and resolves each one independently from the
first source that supplies it, in this precedence order:

1. **Environment** — `PANDAN_API_URL` / `PANDAN_TOKEN`.
2. **User config file** — `~/.config/pandan/config.toml` (`$XDG_CONFIG_HOME`-aware), written once by
   `pandan login` / `pandan config set` at mode `0600`. **This is how you authenticate one time and never
   pass the token again** (see below). A pre-rebrand `~/.config/kan/config.toml` is migrated across on
   first use and left in place (V40, KAN-423; `pandan_cli/config.py:100-107`).
3. **`.mcp.json`** — the nearest one walking up from the CWD, read from `.mcpServers.pandan.env.*`.

The two values:

- `PANDAN_API_URL` — the board origin, e.g. `https://simple-kanban-jian.fly.dev` (or a self-host URL).
- `PANDAN_TOKEN` — a PAT (`pandan_pat_…`). Minted at the board's **Tokens** tab after logging in.
  It acts as you and reaches boards you own **or are a member of**. `warmup` is the one command that
  needs no token.

### Pick a board — there is no default board

A board-scoped verb (`list`, `create`, `next`, `metrics`, `epic list`, `label list`, …) with **no `--board`
and no pin fails** with `error	board_required	…` listing your boards (`id KEY 'name'`). That is on
purpose: a default is how an agent files a card on the wrong board. Say which board you mean, once:

```bash
pandan board list                  # id, key, name of every board you can reach
pandan board use ENG               # pin it: an id or a board KEY (case-insensitive)
pandan list                        # …now every board-scoped verb uses it
pandan list --board 7              # --board always overrides the pin
pandan board current               # which board is pinned here?   pandan board use --clear
```

The pin lives in a small state file (`$XDG_STATE_HOME/pandan/pins/`), **per working directory** (a `cd` into
a subdirectory keeps it), for the server it was made against, and **lapses after 12 hours idle** — so a
fresh session re-picks rather than inheriting a stale board. `PANDAN_BOARD_ID`, the config-file `board_id`
and `require_board` are retired: a leftover one is ignored with a one-line stderr notice. Card verbs that
take a ticket (`get`, `move`, `update`, …) need no board; `pandan list --refs KAN-12` is a global batch read.

Because of the precedence chain, **in a Claude Code project you usually don't have to set anything**:
`pandan` finds the PAT in the repo's `.mcp.json` on its own (source 3). For a standalone machine or CI,
authenticate once with `pandan login` (source 2) — after that every `pandan` call just works.

### The token is a secret — never let it enter your context

**Treat the PAT as a credential you handle blind.** Do **not** `cat`/`grep`/`echo` the token, print
it, or paste the literal `pandan_pat_…` value into any command you write — anything you emit lands in
the model context (and the transcript). The value must only ever move *machine-to-machine*.

In a Claude Code project the token already lives in **`.mcp.json`** at the repo root, under
`.mcpServers.pandan.env.PANDAN_TOKEN` (alongside `PANDAN_API_URL`). Load it into
the shell **by reference** with command substitution, so the value is resolved by the shell at runtime
and never appears in what you write or in the output. The Bash tool starts a fresh shell each call and
does **not** persist env vars, so prefix every `pandan` call with the load:

```bash
# Both, straight from .mcp.json — the literal token never surfaces:
export PANDAN_TOKEN=$(jq -r '.mcpServers.pandan.env.PANDAN_TOKEN' .mcp.json)
export PANDAN_API_URL=$(jq -r '.mcpServers.pandan.env.PANDAN_API_URL' .mcp.json)
pandan board list
```

Collapse it into a reusable one-liner you paste at the front of each command (find `.mcp.json` by
walking up from the CWD if it isn't in the working directory):

```bash
eval "$(jq -r '.mcpServers.pandan.env | to_entries[] | "export \(.key)=\(.value|@sh)"' .mcp.json)" && pandan board list
```

If there is no `.mcp.json` (non–Claude Code shell, CI, self-host), expect the two vars to already be
in the environment — still don't echo `PANDAN_TOKEN`. If the token genuinely isn't reachable any way,
stop and ask the user rather than requesting they paste it into the chat. (The **MCP fallback** never
has this problem: the MCP server process inherits the token from `.mcp.json` directly, so
`mcp__pandan__*` tool calls never expose it — see below.)

Install the CLI (either works; the binary needs no Python):

```bash
# Prebuilt binary from the latest release (Linux glibc >= 2.28 / macOS arm64):
curl -L -o pandan https://github.com/leejianrong/pandan/releases/latest/download/pandan-linux-x86_64
chmod +x pandan && mv pandan ~/.local/bin/        # ~/.local/bin is on PATH, no sudo

# or, if you have Python + uv:
uv tool install "git+https://github.com/leejianrong/pandan.git#subdirectory=pandan-cli"
```

`pandan` is the only command name; make a symlink if you want a short one.

Confirm it works: `pandan --version`, `pandan warmup` (should print `ok`), then `pandan me` — one row
of `<user_id>	<email>` when the token is good, and exit **3** when it isn't (no board is involved, so
`4` is not reachable and a failure can only mean the credential). Then `pandan board list` for the
board ids.

`--version` prints **build provenance**, not just a number (V50, KAN-435) — `pandan 0.7.0 (bd28cf0)`
for a release build, or an explicit `pandan 0.7.0 (source checkout, not a released build)` when run
from a checkout. If you are chasing behaviour that doesn't match the docs, **check this first**: a
stale binary on `$PATH` has caused two false bug reports on this project. Audit from source with
`uv run python -m pandan_cli …` from `pandan-cli/`, never a binary on `$PATH`.

### Authenticate once (so the token never has to be entered again)

On a standalone machine or in CI (anywhere there's no `.mcp.json` to inherit from), authenticate a
single time and `pandan` persists it to `~/.config/pandan/config.toml` (mode `0600`, owner-only). Every
later `pandan` call — from any directory — then resolves the token from that file automatically. **Do
this without ever emitting the token**: `pandan login` reads the PAT from stdin (or a hidden prompt),
never from a command-line argument, so the literal `pandan_pat_…` never lands in argv, shell history,
or your context. Pipe it in from wherever it already lives, by reference:

```bash
# From a Claude Code .mcp.json (token resolved by jq at runtime, never printed):
jq -r '.mcpServers.pandan.env.PANDAN_TOKEN' .mcp.json \
  | pandan login --token-stdin \
      --api-url https://simple-kanban-jian.fly.dev   # persists both to ~/.config/pandan/config.toml (0600)
```

If you're setting up by hand and the PAT is in some other secret store, pipe *that* into
`pandan login --token-stdin` the same way. `pandan config show` prints the effective config with the token
**redacted** (safe to run), showing which source each value came from. `pandan config set` /
`pandan config path` round out the config commands. (These live in the released binary from **v0.2.3**
onward.) After this, drop the per-call env exports entirely — `pandan list`, `pandan create`, etc. just work.

> Requires a login-capable binary (v0.2.3+). If `pandan login` errors with `invalid choice: 'login'`,
> the installed binary predates the feature — re-download the latest release.

## Cold start: warm up first

The hosted board runs on a free tier that scales to zero, so the first request after a few minutes
idle is slow and can even fail outright (timeout / TLS reset), which looks exactly like the server
being down. Run `pandan warmup` before a batch of calls — it pings the health endpoint, needs no token,
rides out the wake, and exits `0` once the API is up. In a script:

```bash
until pandan warmup; do sleep 2; done
```

## Refer to cards by their board-local ref

Every card and epic carries a **board-local `ref`** — `ENG-14` for a card, `ENG-E7` for an epic, built
from the board's key. **Use it, in your messages, commit/branch names, comments and notes, and as the
argument to every verb** (`pandan move ENG-14 done`). It is what the human rows and `--json` `.ref`
show, and it is the name the board's users see in the web UI.

The canonical `KAN-955` (`ticket_number`) still exists and still resolves, but it is a cross-board
address, not a name: reach for it only when a board-local ref is ambiguous (the CLI's
`ambiguous_ref` error says so and lists the boards) or when no `ref` was returned. Don't copy
`ticket_number` out of `--json` into prose. `--fields ticket` stays canonical on purpose.

To **find** a card by its ref, just pass it: `pandan get ENG-14`, or `pandan list --q ENG-14` (also
`KAN-955` and `alice/ENG-14`; exact match, ranked above full-text hits). A board-local ref resolves
inside the pinned board or `--board`; with none it is looked up across boards you can see and may
report `ambiguous_ref`.

## Writing epics and stories

A card is read by someone with none of your context — often another agent, cold. Write it so they
can start without asking. The failure to avoid is the **wall of text**: one paragraph mixing why,
what, history, status and half-remembered constraints.

**Story** — one vertical slice a single agent can finish in one sitting and demo. Points 1–5; an 8
or 13 is a signal to split it, or to make it an epic. If you can't say how you'd check it's done,
it isn't a story yet.

- **Title**: outcome in the imperative, specific, ≤ ~70 chars — `Search cards by board-local ref`, not
  `Search improvements`. No status tags (`DONE`, `DEFERRED`, `(human)`), no ticket numbers, no
  milestone prefixes. Status lives in the column, assignee and `needs-human`, never in the title.
- **Description** (Markdown, ≤ ~150 words; longer means split it or link a doc). This shape, in this
  order, dropping a section only when it would be empty:

  ```markdown
  **Why** — one or two sentences: who needs this and what hurts today. Link the issue/ADR by URL.

  **Do** — what should be true after, not a step-by-step. Name a file or endpoint only when the
  choice isn't obvious.

  **Done when**
  - [ ] 2–5 observable, checkable outcomes (a command's output, a status code, a screen state)
  - [ ] Tests/docs updated where the change needs them

  **Not in scope** — what a reader might assume is included but isn't.
  ```
- **Dependencies are structure, not prose**: `pandan dep add ENG-14 --blocked-by ENG-9`. Reference other
  cards by board-local ref. Never write "blocked by X" or "see KAN-424" as the only record.
- **Progress, findings and history go in comments** (`pandan comment add ENG-14 --body "…"`), not the description. The
  description states intent and stays true after the card ships; don't edit it into a changelog.
- **One card, one outcome.** "And also…" means a second card. Checklists of unrelated chores belong
  as separate cards; a checklist inside **Done when** is for verifying one outcome.
- Need a human decision or console work? `pandan needs-human ENG-14 --note "…"` or assign it — don't
  encode it in the title.

**Epic** — an outcome with a boundary, usually 3–10 stories. Name it as the outcome
(`Board collaboration`, `Hosted MCP server`), not an activity (`Backend work`) or a date bucket.
Description, three short parts: **Goal** (the outcome, one sentence), **Done when** (how you'd know
the *epic* is finished, observable), **Not in scope**. File the epic first, then its stories with
`--epic ENG-E3` so every story traces to a goal. A grab-bag of unrelated cards is a label or a
backlog, not an epic.

**Before** (typical wall of text):

> `Search stuff` — Users can't find cards. Should probably support the ticket numbers like KAN-12 and
> the new board ones, see the thing from last week, also check the palette, might need backend
> changes, ask about partial matches, DONE for the UI part already.

**After**:

> `Search cards by board-local ref` (3 pts, epic `Legible at scale`)
> **Why** — typing `ENG-14` in the search box returns nothing, so people fall back to scrolling.
> **Do** — treat a query that is exactly a card ref (`ENG-14`, `KAN-12`, `alice/ENG-14`) as an exact
> match ranked above full-text hits.
> **Done when**
> - [ ] `pandan list --q ENG-14` returns that card first
> - [ ] The web search box does the same
> - [ ] A ref on a board you can't see returns nothing
> **Not in scope** — partial refs (`ENG-1` does not match `ENG-12`).

Creating a plan in bulk: write the epic, then `pandan batch-create - < stories.json` with each
object's `title`, `description` (the template above), `story_points` and `epic_id`. Re-read one card
back with `pandan get` before filing forty. It is not atomic: if one card is rejected, the earlier ones
stay created, so re-run only the remainder.

### Structured card fields (risk, criteria, evidence, verdict, Definition of Done)

Beyond title/description a card carries fields a reviewer or a merge gate can read. All appear in
`pandan get` and in `--json`.

| Field | Write | Notes |
|---|---|---|
| `risk` (`low`/`normal`/`high`) | `create/update --risk`; board default `board update --default-risk` | filter `list --risk` |
| `acceptance` criteria | `create --criterion TEXT` (repeat), `update --add-criterion`/`--clear-criteria`, `criterion CARD N pass\|fail\|untested` | `N` is the 1-based number `get` prints |
| evidence | `link add CARD --kind pr\|ci_run\|screenshot\|recording\|note\|artifact --url URL` | label optional with `--kind`; a Kaya note or Cuttlefish run is `artifact`; who added it is recorded |
| reviewer verdict | `verdict CARD pass\|fail\|needs_po [--summary T] [--evidence LINK_ID]` | append-only; the newest shows on the card, history is `GET /cards/{id}/verdicts` |
| Definition of Done | board: `board update --dod TEXT` (repeat), `--clear-dod`, `--dod-strict`/`--no-dod-strict`; card: `update --check-dod N`/`--uncheck-dod N` | strict makes `move CARD done` fail `dod_unchecked` until every item is checked |

Portfolio and attention: `pandan portfolio` (all boards, health signals, `--lifecycle`) and
`pandan needs-you` (decisions waiting on you, deadline-first). `board create/update --lifecycle
active|maintenance|incubating|paused|archived`. MCP twins: `add_link(kind=)`, `add_verdict`,
`update_card(risk, acceptance, dod_checked)`, `update_board(default_risk, definition_of_done,
dod_strict)`, `portfolio`, `needs_you`.
Tile style: `board create/update --logo <emoji|https URL> --background <palette token>` (`""` clears);
MCP `create_board`/`update_board` take `logo`, `background`.
Sidebar folders: `board update --folder <name>` (`""` takes it out); MCP `update_board(folder=)`.
Columns are per board: `pandan column list|create|update|move|delete` (create needs `--category
todo|active|done`; delete needs `--move-to KEY --yes` when it holds cards). A card's `column` is a column
key, so `pandan move KAN-7 <key>` and `create --column <key>` take any live key of that board. MCP twins:
`list_columns`, `set_columns` (replaces the whole ordered set). `board create --template
default|scrum|agentic` picks the starting columns (MCP `create_board(template=)`).
Project links: `board create/update --cuttlefish-url <url> --kaya-url <url>` (`""` clears); MCP args too.

## Command surface

Cards are the top-level verbs; `board`, `epic`, `label`, `view`, `template`, `dep`, `link`, and
`comment` are nested groups. Columns are `todo`, `in_progress`, `done`. Story points are one of
{1,2,3,5,8,13}. Priority is one of `none`/`low`/`medium`/`high`/`urgent`. Every command takes `--json`
for machine-readable output you can pipe into `jq`; the human line for a card is
`ref  column  title  pts=N` (`pts=-` when unestimated).

**`--json` output is enveloped for list verbs, bare for single reads — don't guess the shape**
(KAN-434, verified 2026-07-31). `--json` is a verbatim passthrough of the shared client's return
value, and the *client* adds the envelope (a raw `GET /api/v1/cards` is a bare array), so the key
differs per verb:

| Verb | Top-level `--json` shape |
|---|---|
| `list` | `{"cards": [...]}` **+ `next_cursor`** when the page is full |
| `activity` | `{"activity": [...]}` + `next_cursor` |
| `board list` / `epic list` / `label list` / `view list` / `template list` / `comment list` / `cycle list` / `notify list` | `{"boards"}` / `{"epics"}` / `{"labels"}` / `{"views"}` / `{"templates"}` / `{"comments"}` / `{"cycles"}` / `{"notifications"}` |
| `next`, `next --claim` | `{"card": {...}}` — `{"card": null}` when nothing is ready |
| `batch-update` / `batch-create` / `template apply` | `{"updated": [...]}` / `{"created": [...]}` / `{"created": [...]}` |
| `dep add`/`rm`/`list` | `{"card_id", "blocked_by", "blocks"}` |
| `link add`/`rm` | `{"card_id", "links"}` |
| any `delete` | `{"deleted": <id>}` |
| `warmup` | `{"status", "health"}` |
| `get`, `create`, `update`, `move`, `claim`, `needs-human`, `resolve`, `comment add`, `notify read`, and every `<group> get/create/update` (incl. `board get`/`board update`, `epic get`) | **bare entity object** — no envelope |
| `metrics`, `cycle metrics`, `config show` | **bare object** — no envelope |

```bash
pandan list --json | jq -r '.cards[] | "\(.ref)\t\(.title)"'            # NOT .[]
pandan next --json | jq -r '.card.ref // "none ready"'
pandan get ENG-7 --json | jq -r .title                                   # single reads are BARE
```

The envelope is load-bearing (`next_cursor` rides there, and a `summary` field is coming) — treat it
as the contract, not an accident.

**`--fields a,b,c` widens the human row on any list verb** (V42/KAN-425) — cheaper than `--json` when
you want two or three extra columns rather than the whole record:

```bash
pandan list --column todo --fields ref,title,priority   # tab-separated, `-` for null
```

The vocabulary is that row's own `--json` keys plus the aliases `ticket` and `pts`/`points`; an unknown
name is a clean error naming it. Omitting `--fields` leaves the default
`ref  column  title  pts=N` row byte-identical, and `--fields` **does not** affect `--json` (that's
already the full record). Not available on single-entity verbs like `get` — there it's a usage error,
not a silent no-op. Don't confuse it with `--sort`, whose help line lists **`Sort keys:`**.

Cards:

- `pandan list [--board N] [--column C] [--epic ID] [--priority P] [--label ID] [--assignee A] [--due-before ISO] [--overdue] [--needs-human] [--q TEXT] [--sort SPEC] [--limit N] [--json]`
  — query/filter cards. `--q` is full-text search over title+description, plus an exact match when it is a ref (`ENG-14`); `--sort` takes
  comma-separated keys, `-` prefix = descending (e.g. `--sort -priority,position`). Large results
  paginate; the output includes a next-cursor to continue.
- `pandan get <card_id> [--json]`
- `pandan create "<title>" [--board N] [--description D] [--column C] [--points N] [--assignee A] [--epic ID] [--priority P] [--due ISO] [--label ID ...] [--json]`
- `pandan update <card_id> [--title T] [--description D] [--points N] [--assignee A] [--epic ID] [--priority P] [--due ISO] [--label ID ...] [--json]`
  — field edits only. It does **not** change the column; use `move` for that. `--label` replaces the
  card's labels with the given ids.
- `pandan move <card_id> <column> [--position N]` — the dedicated column/position change.
- `pandan delete <card_id> --yes` — `--yes` is required as a guard.
- `pandan batch-update '<JSON array of {id, ...fields}>'` (or `-` for stdin) — atomically PATCH several
  cards in one call (all-or-nothing).
- `pandan batch-create '<JSON array of card objects>' [--board N]` (or `-` for stdin, so
  `pandan batch-create - < cards.json` files a whole plan) — create several cards in one invocation.
  **Fail-fast, NOT atomic**, unlike `batch-update`: there is no batch-create endpoint, so this loops one
  POST per card and the cards created *before* a rejection stay created. On failure re-run with the
  remainder, not the whole array. Object fields use the API's own names (`title` required, then
  `description`/`column`/`story_points`/`assignee`/`epic_id`/`cycle_id`/`priority`/`due_date`/
  `label_ids`/`board_id`); `--board` (or the `board use` pin) fills in `board_id` for objects that omit
  it; an object with no `board_id` and no board selected is refused, so a batch can't silently land on your
  earliest board.
- `pandan claim <card_id> --assignee A [--json]` — claim a **chosen** card in one call: move it to
  `in_progress` **and** set its assignee. Use this when you already know which card you want;
  `next --claim` is the one that picks the card for you. `--assignee` is required (this path has no
  server-side "the caller" default — only `next --claim`'s dispatch endpoint has one).

Agent operating verbs (the write side of the human↔agent surface):

- `pandan next [--board N] [--claim] [--assignee A] [--label ID] [--priority P] [--json]` — show the next
  ready card (highest priority, unblocked, in `todo`); `--claim` atomically dispatches it (sets
  assignee + moves to `in_progress`), which is fleet-safe across concurrent agents.
- `pandan needs-human <card_id> [--note N]` — flag a card for a human decision. `pandan resolve <card_id>`
  — clear the flag. (Filter with `pandan list --needs-human`.)

Dependencies, work-links, comments (nested groups):

- `pandan dep add <card_id> --blocked-by <other_id>` · `pandan dep rm <card_id> --blocked-by <other_id>` ·
  `pandan dep list <card_id>`
- `pandan link add <card_id> --url <url> --label <label>` · `pandan link rm <card_id> --link-id <id>`
- `pandan comment add <card_id> --body "…"` · `pandan comment list <card_id>` ·
  `pandan comment edit <card_id> <comment_id> --body "…"` · `pandan comment delete <card_id> <comment_id> --yes`
  (comment ids are the first column of `comment list`; you can only edit/delete your own; MCP: `edit_comment` / `delete_comment`)

Boards, epics, labels, saved views, templates:

- `pandan board list [--json]` · `pandan board get <board_id> [--json]` · `pandan board create "<name>" [--json]`
- `pandan board use <id|KEY>` · `pandan board use --clear` · `pandan board current` — pin the session's board (above)
- `pandan board update <board_id> [--name N] [--outbound-webhook-url URL]
  [--outbound-webhook-secret S | --outbound-webhook-secret-stdin]
  [--outbound-webhook-enabled | --outbound-webhook-disabled] [--json]` — **this is how you rename a
  board** (it used to need a raw `curl`), and how you configure the V38 signed outbound webhook. Only
  the flags you pass are sent. The secret is **write-only**: the API accepts it and never returns it, so
  no read can show you what is set. Pass it over `--outbound-webhook-secret-stdin`
  (`printf '%s' "$SECRET" | pandan board update 5 --outbound-webhook-secret-stdin`) — an argv value is
  visible in `ps` and lands in your shell history. `--outbound-webhook-enabled`/`-disabled` is a
  tri-state: omit both to leave the setting alone.
- `pandan board delete <board_id> --yes [--json]` — its cards and epics cascade away. `--yes` required.
- `pandan epic list [--board N] [--json]` · `pandan epic get <epic_id> [--json]` · `pandan epic create "<name>" [--board N] [--description D] [--json]`
- `pandan epic update <epic_id> [--name N] [--description D] [--json]` · `pandan epic delete <epic_id> --yes [--json]`
- `pandan label list [--board N] [--json]` · `pandan label create "<name>" [--color C] [--board N] [--json]` · `pandan label delete <label_id> --yes [--json]`
- `pandan view list|create|delete …` — saved named filter/sort views.
- `pandan template list|create|delete|apply …` — card templates; `apply` seeds a template's cards onto a board in one call.

Reporting (read-only, derived):

- `pandan metrics [--board N] [--since ISO] [--window SPAN] [--json]` — throughput / cycle time / aging WIP / per-assignee.
- `pandan activity [--board N] [--actor LABEL] [--action VERB] [--limit N] [--cursor C] [--json]` — the board's activity feed, newest-first.

Ops:

- `pandan warmup [--json]` — wake the server; no token needed.
- `pandan --version` / `pandan -v` — print the version **and build provenance**, then exit. A released
  binary reports `pandan 0.7.0 (bd28cf0)` (the commit it was built from); a source run says
  `(source checkout, not a released build)`. **If a `pandan` behaves unexpectedly, check this first** —
  a stale binary that predates a fix used to be indistinguishable from current source, which caused
  two false bug reports (KAN-435).
- `pandan login` / `pandan config set|show|path` — one-time auth + config file (see Setup).

### Errors and exit codes (the machine contract, V43/KAN-426)

Exit codes: `0` success, `1` generic/runtime error, `2` usage (argparse rejected argv), `3`
unauthorised (401), `4` forbidden (403), `5` not found (404), `6` conflict (409). So a script tells
"bad token" from "not your board" from "gone" from "already like that" without parsing text. The rule
behind 1-vs-2: **argparse rejected argv → 2; the CLI rejected a runtime value → 1.** Rows are ADDED,
never renumbered — `6` arrived in KAN-831 to match kaya's identical table, where a 409 is a
*retryable* stale-precondition refusal. pandan's own 409s are terminal, so pandan gains the sameness
rather than retry semantics.

**Errors go to stdout, structured** — not stderr as prose:

```
$ pandan get KAN-999999
error	not_found	no card found with ticket KAN-999999	KAN-999999      # exit 5
```

Tab-separated `error <code> <message> <arg>`, or under `--json` an
`{"error": {code, message, arg, status, exit_code}}` object with all five keys always present. Branch
on the stable `code` (`not_found`, `unauthorized`, `forbidden`, `conflict`, `config`, `unknown_field`,
`confirmation_required`, `invalid_ref`, `transport`, …), never on message text. Human `usage:` text
still goes to stderr.

**A card that doesn't exist reports the same code however you addressed it** — `pandan get 999999` and
`pandan get KAN-999999` both exit `5`. Before v0.7.0 the ticket-ref form exited `1`, so the code
depended on the identifier form rather than the failure.

## Example workflows

Orient, pin a board, then pick up a card and start on it:

```bash
pandan warmup
pandan board list                         # which boards can I reach?
pandan board use ENG                      # once per session; --board N overrides per call
pandan list --column todo                 # what's available
pandan get ENG-42                         # read the card fully
pandan move ENG-42 in_progress            # start it
pandan update ENG-42 --assignee "agent:me"
```

Add a chunk of work under an epic:

```bash
EPIC=$(pandan epic create "Onboarding flow" --json | jq -r .ref)
pandan create "Landing page" --epic "$EPIC" --points 3
pandan create "GitHub login button" --epic "$EPIC" --points 2
```

Finish and close out: `pandan move ENG-42 done`.

## When to fall back to MCP

Use the `mcp__pandan__*` tools instead of `pandan` when the CLI isn't installed / not on PATH, or a
`pandan` command errors for an environment reason (not a 4xx from the API). **Every MCP
tool has a CLI verb and every board-touching CLI verb has an MCP tool** — asserted by
`pandan-cli/tests/test_parity.py`, not by this sentence (see the note at the top of this file, and
ADR 0019 for why the surface is frozen rather than trimmed):

- **Cards:** `list_cards`, `get_card`, `create_card`, `create_cards` / `update_cards` (batch),
  `update_card`, `move_card`, `claim_card`, `delete_card`.
- **Dispatch & handoff:** `dispatch`, `next`, `needs_human`, `resolve`.
- **Dependencies / links / comments:** `add_dependency` / `remove_dependency` / `list_dependencies`,
  `add_link` / `remove_link`, `add_comment` / `edit_comment` / `delete_comment` / `list_comments`. (Card reads include
  `blocked_by`/`blocks`/`blocked` and `links` either way.)
- **Boards / epics / labels / views / templates:** `list_boards` / `create_board` / `get_board` /
  `update_board` / `delete_board`, and the parallel `*_epic`, `*_label`, `*_view`, and `*_template`
  (incl. `apply_template`) families.
- **Reporting & ops:** `metrics`, `activity`, `warmup`.
- **Board selection:** MCP has no default board either. Pass `board_id` on each board-scoped call, or
  call `use_board` once to set it for the stdio session (an explicit `board_id` still wins). On the
  hosted MCP endpoint `use_board` is refused — always pass `board_id`.

The MCP server loads at session start, so a newly added MCP *tool* isn't callable until Claude Code is
restarted; a new API *field*, though, shows up immediately since the tools pass JSON straight through.

## Access model (so errors make sense)

`/api/v1` is auth-required and access-gated by **ownership or membership**: a PAT resolves to its
owning user, and that user can see and change boards they **own** plus boards **shared with them** as
a member. Boards can be shared with other users at one of three roles — **viewer** (read-only),
**editor** (read + write cards/epics), or **owner** (full control incl. board settings + membership);
the board's creator always has full access. A PAT inherits its user's memberships, so an agent reaches
exactly the boards its user does. Errors that follow: a `401` means the token is bad or unset; a `403`
means you have no access to that board (or your role is too low for the write you attempted — e.g. a
viewer trying to create a card); a `404` means it doesn't exist. More detail is in the repo's
onboarding guide:
<https://github.com/leejianrong/pandan/blob/main/docs/guides/agent-onboarding.md>.

## Reporting bugs / opening issues

Pandan is developed at **<https://github.com/leejianrong/pandan>**. If you hit a bug, a
missing command, or a CLI↔MCP parity gap while driving the board, open an issue there with
`gh issue create --repo leejianrong/pandan` (the `gh` CLI is authenticated as the repo owner).
Keep it short and reproducible: include `pandan --version`, the exact command and its error, and the
workaround you used if any. Mention you were using the `pandan` skill.

**No known parity gaps.** The four this file used to list — including a raw-`curl` workaround for
renaming a board — closed in `pandan 0.19.0` (KAN-502). If your `pandan` is older than that, check
`pandan --version` before concluding a verb doesn't exist:

```bash
pandan board update <id> --name "New name"   # was: curl -X PATCH …/api/v1/boards/<id>
```
