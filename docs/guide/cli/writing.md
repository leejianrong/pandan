<!--
title: "Writing to the board"
description: Create and edit cards, run the agent claim flow, and manage epics, labels, cycles, templates, dependencies, links and comments.
-->

# Writing to the board

Every write goes through the same API the web UI uses, so nothing you do here is second-class. The
server is authoritative: a write returns the stored row, and that is what you should trust rather than
what you sent.

## Cards

### Create

The title is positional. Everything else is a flag.

```bash
pandan create "Add a cursor flag to list"
pandan create "Add a cursor flag to list" \
  --description "list prints next_cursor but cannot consume it" \
  --column todo \
  --points 2 \
  --priority high \
  --assignee claude \
  --epic ENG-E4 \
  --due 2026-09-01
```

Story points are constrained to `1`, `2`, `3`, `5`, `8`, `13`, or unset. Anything else is rejected with
a `422` before it reaches the database.

Labels attach by id, and the flag repeats:

```bash
pandan create "Fix the warmup message" --label 3 --label 7
```

### Edit

```bash
pandan update ENG-9 --priority high
pandan update ENG-9 --title "A clearer title" --points 3
pandan update ENG-9 --assignee claude --due 2026-09-15
```

`--label` on `update` **replaces** the card's labels rather than adding to them, so pass the full set
you want.

!!! warning "`update` cannot move a card"

    Column and position changes go through `move`, not `update`. This split is deliberate: moving a
    card has to renumber the positions in both the source and target columns, which is a different
    operation from editing a field.

### Move

```bash
pandan move ENG-9 in_progress
pandan move ENG-9 done
pandan move ENG-9 todo --position 0     # to the top of the column
```

Without `--position` the card is appended to the end of the target column. With one, it is clamped
into that index and the surrounding cards renumber.

The three columns are `todo`, `in_progress` and `done`.

### Delete

```bash
pandan delete ENG-9
```

Deleted cards go to the board's trash rather than vanishing, and can be restored from the web UI.

## The agent flow

Four verbs exist because an agent picking up work needs to do it without racing another agent.

### Take the next card

```bash
pandan next                       # what should I work on?
pandan next --claim               # take it, atomically
pandan next --claim --assignee claude
pandan next --priority high --label 3
```

`next` picks the highest-priority ready card, skipping anything blocked by an unfinished dependency.
With `--claim` it moves the card to `in_progress` and assigns it in one call, so two agents running
`next --claim` at the same time cannot both get the same card.

### Claim a specific card

```bash
pandan claim ENG-9 --assignee claude
```

`--assignee` is required here. There is no default, on purpose: a claim with no owner is not a claim.

### Hand it back to a human

```bash
pandan needs-human ENG-9 --note "Needs a decision on whether to break the flag contract"
pandan resolve ENG-9
```

`needs-human` flags the card and records the note. The card shows up in `pandan list --needs-human`
and is highlighted in the web UI. `resolve` clears the flag once a human has dealt with it.

This is the honest exit for an agent that has hit a judgement call. It is better than guessing, and
better than silently stopping.

### Ask a question with choices

A free-text note makes the person read context before answering. When the question has choices, make
it a decision:

```bash
pandan needs-human ENG-9 --question "Break the flag contract?" \
  --option keep --option break --recommend keep \
  --deadline 2026-12-31T00:00:00Z --consequence "the release waits on this"
pandan resolve ENG-9 --answer keep --note "Keep it; revisit in Q2"
```

Two to six options, and the recommendation must be one of them. The card then shows the question,
the options with the recommended one marked, the deadline and what waiting costs; `pandan get` prints
the same, and the card modal has one button per option. Answering clears the flag, stores the answer,
who gave it and when on the card, and posts `--note` as a comment. A card with a pending decision
refuses a bare `resolve`.

Only a person answers. An **agent token** can raise the question but gets a `403` with code
`answer_requires_human` if it tries to answer, so an agent cannot clear its own question. The MCP
`needs_human` tool takes the same object as `decision`, and `resolve` takes `answer` and `note`.

## Bulk writes

```bash
pandan batch-create '[{"title":"First"},{"title":"Second","points":3}]'
pandan batch-update '[{"id":591,"priority":"high"},{"id":595,"assignee":"claude"}]'
```

Both take a JSON array, and `-` reads it from stdin:

```bash
jq -n '[{title:"From a pipeline"}]' | pandan batch-create -
```

!!! danger "They behave differently on failure"

    `batch-create` is **fail-fast and not atomic**. If item 4 of 6 is invalid, the first three are
    already created. `batch-update` **is** atomic: either every patch applies or none does.

    Check `batch-create` results before retrying, or you will create duplicates.

Defaults cap a batch at 500 items.

## Epics

An epic groups stories. It has no column, no position and no points, because an epic is not a card.

```bash
pandan epic list
pandan epic get ENG-E4
pandan epic create "Onboarding flow" \
  --description "New-user first-run experience" \
  --lead claude \
  --target-date 2026-10-01
pandan epic update ENG-E4 --name "Onboarding"
pandan epic delete ENG-E4
```

Hang a story off an epic at creation or later:

```bash
pandan create "Landing page" --epic ENG-E4
pandan update ENG-14 --epic ENG-E4
```

Deleting an epic detaches its stories rather than deleting them.

## Boards

```bash
pandan board list
pandan board get 5
pandan board create "Q4 planning"
pandan board create "Engineering" --key ENG
pandan board update 5 --name "Pandan Roadmap"
pandan board update 5 --key PDN
pandan board update 5 --lifecycle paused
pandan board update 5 --default-risk high
pandan board list --lifecycle active --lifecycle maintenance
pandan board delete 5
```

A board's **lifecycle** says where the project stands: `active` (the default), `maintenance`,
`incubating`, `paused` or `archived`. It changes nothing about how the board works; it is there so a
portfolio of many projects can be filtered and ranked by what is actually in play. `board list
--lifecycle` takes the flag more than once.

A board's tile can carry a **logo** (one emoji, or an http(s) image URL; no uploads) and a
**background** (one of the palette colour tokens, such as `sky`):
`pandan board update 5 --logo 🧪 --background sky`. Pass `""` to clear either. A bad value is
rejected with the list of valid tokens.

A board can be filed in a **folder**, which is how the web sidebar groups projects:
`pandan board update 5 --folder Work`. Folders are just names (up to 60 characters, one level);
a folder exists while a board is in it, and `--folder ""` takes a board out.

Link a project to its Cuttlefish project and Kaya workspace with `--cuttlefish-url` and
`--kaya-url` (http(s) URLs, `""` clears). The board header and the portfolio row show an icon
for each link that is set, and hide the rest.

Every board has a **key** — a short prefix like `ENG`, two to ten characters, an uppercase letter
followed by uppercase letters and digits. Omit `--key` and one is derived from the name, so a create
never fails on naming. Keys are unique among *your* boards, not globally: another user can hold `ENG`
too. `KAN` and `EPIC` are reserved, and a key you already use is a `409`.

!!! danger "Deleting a board deletes its cards"

    Cards and epics cascade with the board. There is no undo.

## Labels, views and cycles

**Labels** are per board, with an optional colour:

```bash
pandan label list
pandan label create "bug" --color mulberry   # a palette token
pandan label update 7 --name "defect"        # rename; colour untouched
pandan label update 7 --color sky            # recolour; name untouched
pandan label delete 7
```

A colour is either a **palette token** — `sky`, `blue`, `cyan`, `fuchsia`, `mulberry`, `pink`, `ink` —
or a hex like `#0ea5e9`. Anything else is a `422`, and the error lists the tokens. Prefer a token:
each one is defined separately for the light and the dark theme, so it stays readable in both, which
a single hex cannot do. Omit `--color` and you get `ink`.

**Views** are saved queries. Anything you can pass to `list` you can save:

```bash
pandan view create "My urgent work" --assignee claude --priority urgent --sort -due_date
pandan view list
pandan view delete 2
```

**Cycles** are iterations or sprints:

```bash
pandan cycle create "Sprint 12" --starts-on 2026-08-11 --ends-on 2026-08-25
pandan cycle list
pandan cycle update 3 --name "Sprint 12 (extended)" --ends-on 2026-09-05
pandan create "Ship the docs" --cycle 3
```

`cycle update` is a partial edit: pass only what changes, and the cycle keeps its cards. Deleting a
cycle detaches them.

## Templates

A template is a named set of cards you can stamp out repeatedly, which is useful for a checklist that
recurs.

```bash
pandan template create "Release checklist" \
  --cards '[{"title":"Bump the version"},{"title":"Tag the release"},{"title":"Verify prod"}]'
pandan template list
pandan template apply 3      # creates all of its cards on the board
pandan template delete 3
```

Templates are capped at 200 cards by default, enforced when you create one and again when you apply
it.

## Dependencies, links and comments

**Dependencies** record that one card is blocked by another. `next` respects them.

```bash
pandan dep add ENG-9 --blocked-by ENG-7
pandan dep list ENG-9                     # both blocked_by and blocks
pandan dep rm ENG-9 --blocked-by ENG-7
```

**Links** attach a URL to a card, which is how an agent records the pull request it opened:

```bash
pandan link add ENG-9 --label "PR #266" --url https://github.com/leejianrong/pandan/pull/266
pandan link rm ENG-9 4
```

**Comments** are notes on a card:

```bash
pandan comment add ENG-9 --body "Confirmed: activity takes --cursor, list does not."
pandan comment list ENG-9
```

`comment list` prints each note's id first. Use it to fix or remove one of **your own** notes (someone
else's is a `403`); deleting is permanent and needs `--yes`:

```bash
pandan comment edit ENG-9 12 --body "Confirmed: activity takes --cursor; list does not."
pandan comment delete ENG-9 12 --yes
```

## Recap

A complete agent cycle, start to finish:

```bash
pandan next --claim --assignee claude                      # take work
pandan comment add ENG-14 --body "Starting on this"
pandan link add ENG-14 --label "PR #267" --url https://…  # record the PR
pandan needs-human ENG-14 --note "Needs a call on X"      # if stuck
pandan resolve ENG-14                                     # human answered
pandan move ENG-14 done                                   # finish
```

Next: [output formats](output-formats.md) to control how much comes back, or
[errors and exit codes](errors-and-exit-codes.md) to handle failure in a script.


## Risk and acceptance criteria

A card has a **risk tier** (`low`, `normal` or `high`) that says how much checking it needs, and an
ordered **acceptance checklist** whose items are each `untested`, `pass` or `fail`.

```bash
pandan create "Rotate the signing key" --risk high \
  --criterion "old key still verifies for 24h" --criterion "runbook updated"
pandan update KAN-12 --risk low
pandan update KAN-12 --add-criterion "rollback tested"     # appends, keeps existing marks
pandan update KAN-12 --clear-criteria
pandan criterion KAN-12 1 pass                              # mark criterion 1
pandan list --risk high
```

`pandan get` shows the checklist, numbered; the number is what `pandan criterion` takes. A new card on a
board starts at that board's **default risk** (`pandan board update 5 --default-risk high`); an explicit
`--risk` wins. `--criterion` is for `create`; on `update`, `--add-criterion` appends rather than
replaces, so a reviewer's marks survive.

Through the API, `PATCH /cards/{id}` with `acceptance` **replaces** the whole list (echo an item's `id`
to keep it), and `POST /cards/{id}/acceptance/{item_id}` marks one item without touching the rest. MCP
agents use `update_card`'s `acceptance` argument the same way.


## Evidence and reviewer verdicts

"Done" should come with proof. File a link as **evidence** by giving it a kind — `pr`, `ci_run`,
`screenshot`, `recording`, `note` or `artifact` (use `artifact` for a Kaya note or a Cuttlefish run). Who
added it is recorded, including an agent token's label.

```bash
pandan link add KAN-12 --kind ci_run --url https://ci.example/runs/881
pandan link add KAN-12 --kind artifact --url https://kaya.example/notes/42
pandan verdict KAN-12 pass --summary "all criteria met" --evidence 4 --evidence 5
pandan verdict KAN-12 needs_po --summary "scope call: ship without the export?"
```

A verdict is `pass`, `fail` or `needs_po` (a call only the product owner can make). Verdicts are
**append-only**: a new one never edits an old one, the newest is the card's current verdict (shown by
`pandan get`), and the history is `GET /api/v1/cards/{id}/verdicts`. `--evidence` takes link ids that are
already on the card; anything else is a `422`.

## Definition of Done

A board can carry a **Definition of Done**: a checklist every card on it shows, checked off per card.

```bash
pandan board update ENG --dod "tests pass" --dod "docs updated" --dod-strict
pandan update ENG-14 --check-dod 1 --check-dod 2     # numbers as `pandan get` lists them
pandan board update ENG --no-dod-strict              # keep the list, stop enforcing it
```

`--dod` appends (existing items keep their ids, so cards' checks survive); `--clear-dod` empties it. With
`--dod-strict`, moving a card into `done` is refused with a `422` (`dod_unchecked`, listing what is
missing) until every item is checked — in the CLI, the web app, the API and MCP alike. GitHub
auto-sync respects it too: a merged PR leaves a card whose checklist is incomplete where it is.
In the web app, edit the list under the board's rename menu; tick items in the card's modal.
Over MCP, `update_board` takes `definition_of_done` / `dod_strict` and `update_card` takes `dod_checked`.

## Columns

Every board has its own columns. Each has a **key** (what a card stores, never changes), a **name**
(what you see, free to rename) and a **category**: `todo`, `active` or `done`. Metrics, blockers, the
Definition of Done and dispatch read the category, so a board can call its columns anything.

```bash
pandan column list
pandan column create Review --category active --wip-limit 3
pandan column update review --name "In review" --wip-strict
pandan column move review --to 1
pandan column delete review --move-to in_progress --yes
pandan move KAN-12 review
```

A board keeps 2 to 12 columns, with at least one `todo` and one `done`. Deleting archives the column;
if it holds cards, `--move-to` says where they go. A column over its WIP limit warns on a move, or
refuses it when `--wip-strict` is set.

A new board starts from a **template**: `pandan board create "Ops" --template agentic`.
`default` is Todo, In Progress, Done. `scrum` is Backlog, Todo, In Progress, In Review, Done.
`agentic` is Backlog, Refining, Ready, In Progress, Verification, Done. Blocked and needs-human are
flags on a card, not columns. A card created without a column goes to the board's first `todo`
column.
