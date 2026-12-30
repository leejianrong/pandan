# ADR 0030: board folders are a nullable text column

Status: Accepted (2026-12-31, PAN-299)

## Context

With many projects the sidebar list gets long. Users want to group boards, the way Notion
and Linear group teams and pages. The ask is one level of grouping, shown in the sidebar.

## Decision

`board.folder` is a nullable `varchar(60)`. A folder is a name, not a row: it exists while a
board carries it. The API validates it the way it validates `logo` (trimmed, blank means
none, no control characters), `PATCH /boards/{id}` sets or clears it, and board reads and the
summary return it. CLI: `board update --folder`; MCP: an argument on `update_board` (no new
tool, so ADR 0019's count is untouched).

## Why not a `board_folder` table

A table gives rename-in-one-place, ordering and per-folder settings, none of which anyone has
asked for, and it adds a join, a migration with a backfill and an ownership model (folders are
per user, boards can be shared). The cost of the column is that renaming a folder means
updating each board in it, and two spellings make two folders. Both are cheap to live with at
this scale.

## Consequences

If folders later need nesting, ordering or sharing, they become a table and `board.folder`
backfills it; the API field can stay as a convenience. Folders are per board, so a shared
board shows in the owner's folder name for every member until per-user placement exists.
