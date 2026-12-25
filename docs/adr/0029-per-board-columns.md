# ADR 0029 — Per-board columns with categories

- **Status:** Accepted (2026-12-25), implemented by PAN-250 to PAN-256
- **Deciders:** Jian (the direction, in `agentic-workflow.md`: "user-defined columns and boards, a sensible
  maximum"); the details below were settled by the implementing agent and are open to override in review.
- **Related:** ADR 0006/0008 (the fixed `column` varchar + CHECK), ADR 0019 (MCP surface frozen),
  ADR 0028 (approval rules name target columns).

## Context

A card's `column` is one of `todo`, `in_progress`, `done`, enforced by a CHECK constraint, a
`ColumnEnum` in the schemas, `VALID_COLUMNS` in the models and a `Column` type in the SPA. Beyond
validation, the names are load-bearing in logic: the metrics (throughput, cycle time, aging WIP,
burndown, cumulative flow) read transitions by name, a blocker is "open" while its column is not `done`,
`dispatch` and GitHub auto-sync move cards to `in_progress` and `done`, the portfolio summary keys its
counts by the three names, and the card-detail DoD gate fires on a move into `done`.

The agentic workflow needs states such as Refining, Ready and Verification. Blocked and Needs-PO are
already flags (`blocked`, `needs_human`) and should stay flags. The rest are real stages.

## Decision

1. **A `board_column` table**, one row per column per board: `id`, `board_id` (FK, cascade),
   `key`, `name`, `category`, `position`, `color` (palette token, nullable), `wip_limit` (nullable int),
   `wip_strict` (bool, default false), `archived_at` (nullable).
2. **`category` is `todo`, `active` or `done`.** Every behaviour that today reads a column *name* reads
   the column's *category* instead: "in progress" means category `active`, "finished" means `done`,
   "not started" means `todo`. Names and keys carry no meaning to the logic.
3. **`card.column` keeps storing a string, and that string is the column's immutable `key`.** The three
   default columns get keys `todo`, `in_progress`, `done`, so every existing card row, every transition
   in the activity history and every stored approval rule stays valid with no data rewrite. Renaming a
   column changes `name` only. A key is never reused on its board (like a ticket number). There is no FK
   from `card.column`, because history rows must outlive a deleted column.
4. **The CHECK constraint on `card.column` is dropped.** Validity moves to the application: a card's
   column must be a live column of the card's own board (`422` otherwise, which also makes a cross-board
   column impossible).
5. **Limits.** 2 to 12 live columns per board. At least one `todo` and one `done` column must exist;
   names are unique per board among live columns (case-insensitive). The `active` category may be empty
   or repeated. A new card starts in the first `todo` column by position.
6. **Deleting a column is an archive.** `archived_at` is set, the column disappears from the board and
   from pickers, and its key stays resolvable so old transitions still map to a category. A delete of a
   non-empty column requires `move_to` (the key of another live column); every card moves there in one
   transaction and each move is recorded as a transition. It is an administrative move, so WIP
   limits, the DoD gate and approval rules do not run (decided while building PAN-251: a delete
   must not be refused halfway by a per-card rule). The response states how many moved. Deleting the last `todo` or last `done` column is a `422`.
7. **WIP limits.** A column may carry `wip_limit`. Exceeding it is reported in the move response
   (`wip: {column, limit, count}` and a header) and blocks the move with `409` only when `wip_strict` is
   set. Counts exclude trashed cards.
8. **Where "start" and "finish" go.** Behaviour that moves a card by intent picks by category:
   dispatch and auto-sync "PR opened" move to the first `active` column by position (falling back to the
   first `todo` if the board has none), auto-sync "merged" and the DoD gate use the first `done` column.
   A board with several `done` columns gets the gate on all of them.
9. **Templates, not a free-for-all.** Board creation takes `template`: `default` (the three columns,
   unchanged), `scrum` (Backlog, Todo, In Progress, In Review, Done) and `agentic` (Backlog, Refining,
   Ready, In Progress, Verification, Done). Blocked and Needs-PO stay flags in all three. Omitting
   `template` gives `default`, so nothing changes for any existing caller.
10. **Backlog (`card.parked`, M8 V56) is untouched here.** The Phase 0 review suggests folding it into
    the column model; that is a separate decision once columns have shipped.

## Surfaces

- **API:** `GET/POST /boards/{id}/columns`, `PATCH/DELETE /boards/{id}/columns/{key}`, and
  `PUT /boards/{id}/columns` to replace the whole ordered set (reorder, bulk edit) in one call.
  `GET /boards/{id}` and the cards read gain nothing new; the `column` value on a card is the key.
- **CLI:** `pandan column list|create|update|move|delete`. `pandan move` accepts any live column key or
  name.
- **MCP:** the tool count is frozen at 63. The column slice (PAN-253) will file an ADR 0019 amendment and
  add the **fewest** tools it can: one read, `list_columns`, and one write, `set_columns`, which takes
  the whole ordered list and replaces it (the same shape `definition_of_done` already has on
  `update_board`). Per-column create/update/delete tools are not added. `move_card`'s `column` argument
  just widens from three literals to a string.
- **SPA:** a column editor in board settings (add, rename, recolour, reorder by drag, category,
  WIP limit, delete with a target), and board, backlog, table, portfolio and dashboard views that render
  from the board's columns instead of the three literals.

## Migration and metrics impact

- **Migration (PAN-250, lands alone):** create `board_column`; insert the default three for every
  existing board; drop `ck_card_column`. Reversible: `downgrade` drops the table and restores the CHECK
  only if no card holds a non-default key, and otherwise refuses with a message. Existing boards behave
  identically because their keys equal the old literals.
- **Hard-coded names to convert:** `app/metrics.py` (about 48 references), `routers/cards.py` (blockers
  are open while not in a `done` column, the DoD gate, the move rules), `routers/boards.py` (the summary
  counts keyed by column, `dispatch`), `autosync.py`, `ordering.py`, `seed.py`, `schemas.py`
  (`ColumnEnum` becomes a validated string), and in clients `pandan_client`, the CLI, the MCP server
  and `schema.py`, plus the SPA (`api.ts`, `board.svelte.ts`, `dashboard.svelte.ts`, `portfolio.ts`,
  `BoardTable`, `Portfolio`).
- **Metrics (PAN-256):** each transition resolves `from_column` and `to_column` to a category through the
  board's columns (including archived ones). Throughput counts entries into `done`; cycle time runs from
  first entry into `active` to the entry into `done`; aging WIP is every card in an `active` column;
  burndown and cumulative flow stack by category, with per-column detail where the chart already shows
  columns. The default board must produce numbers identical to today's, pinned by a test that runs both
  the old and the new query on the same fixture. A custom board is checked against a hand count.
- **Portfolio summary:** `counts` stays a map of `todo` / `in_progress` / `done`, now summed by
  category (`in_progress` is the `active` category), so a cross-board view never has to know any
  board's keys and the default board's numbers do not move.
- **Dispatch (PAN-256):** picks the next ready card from the **last** `todo`-category column by
  position (Ready on an agentic board) and claims it into the **first** `active` column; a board with
  no `active` column cannot dispatch (`422`).
- **Approval rules (ADR 0028):** they store column keys, so they survive a rename. Archiving a column
  named by a rule is refused until the rule is changed.

## Slices

PAN-250 table and migration; PAN-251 column API; PAN-252 move validation and WIP; PAN-253 CLI and MCP
(with the ADR 0019 amendment); PAN-254 SPA editor; PAN-255 templates; PAN-256 category-based metrics.
Each lands as its own PR, and PAN-250 lands alone. The listed order has one trap: PAN-251 makes custom
columns creatable while the metrics still read the three default names, so a custom board's numbers would
be wrong in between. Therefore **PAN-256 is built right after PAN-252, before PAN-253 to PAN-255**, so the
CLI, MCP and SPA never expose columns whose metrics are unreliable. The cards keep their numbers.

## Consequences

- One more table to join in hot reads; a board has at most 12 columns, so it is cached per request.
- Keys are permanent and slightly ugly for a renamed column (a column renamed "Review" may still have
  the key `in_progress`). That is the price of never rewriting history, and the SPA and CLI show names.
- A cross-board metric must go through categories; it can no longer group by column name.
