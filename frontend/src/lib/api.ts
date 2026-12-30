// Thin typed fetch wrapper over the versioned API (SHAPING §Frontend components).
// The UI performs no action the API can't (R4.1). Throws on non-2xx.
//
// All calls go through the canonical /api/v1 prefix (P3, milestone-2 V2). The
// backend also serves a temporary /api alias, but the SPA rides the versioned path.
const API = "/api/v1";

// A board_column key (ADR 0029): every board has its own, the default three being
// todo / in_progress / done. What a column *means* is its category.
export type Column = string;
export type ColumnCategory = "todo" | "active" | "done";
export interface BoardColumn {
  key: string;
  name: string;
  category: ColumnCategory;
  position: number;
  color: string | null;
  wip_limit: number | null;
  wip_strict: boolean;
  card_count: number;
}

// Card priority (M5 V11, KAN-244). Must stay in sync with the backend's
// VALID_PRIORITIES / ck_card_priority (models) and PriorityEnum (schemas) — the
// three-places rule. "none" is the default (an unranked card).
export type Priority = "none" | "low" | "medium" | "high" | "urgent";

// Risk tier (PAN-266) and acceptance criteria (PAN-265).
export const RISKS = ["low", "normal", "high"] as const;
export type Risk = (typeof RISKS)[number];
export type CriterionStatus = "untested" | "pass" | "fail";
export interface Criterion {
  id: number;
  text: string;
  status: CriterionStatus;
}
export interface AcceptanceProgress {
  total: number;
  passed: number;
  failed: number;
}

export interface Card {
  id: number;
  ticket_number: string;
  board_id: number;
  // Board-local numbering (M8 V52, KAN-973). `board_seq` is the `14` in `ENG-14`,
  // gapless within its board; `ref` is the rendered form, built server-side from the
  // board's key. `ref` can be null in principle (the server attaches it rather than
  // storing it), so treat it as optional and fall back to `ticket_number`.
  //
  // Nothing renders these yet — V54 owns the display, and the chain's rule is that
  // no ref appears until every resolver understands it (V53).
  board_seq: number;
  ref: string | null;
  title: string;
  description: string | null;
  column: Column;
  position: number;
  story_points: number | null;
  assignee: string | null;
  epic_id: number | null;
  // Card fields (M5 V11, KAN-244): priority, optional due date (ISO string or
  // null), and the board-scoped labels attached to this card.
  priority: Priority;
  risk?: Risk;
  verdict?: Verdict | null;
  dod?: CardDodItem[];
  acceptance?: Criterion[];
  acceptance_progress?: AcceptanceProgress | null;
  due_date: string | null;
  labels: Label[];
  // Needs-human handoff (M5 V13, KAN-246): `needs_human` is true when an agent
  // flagged the card for a human; `attention_note` is the optional ask it left.
  needs_human: boolean;
  attention_note: string | null;
  // PAN-270: when it was flagged, and the structured decision riding the flag.
  needs_human_at?: string | null;
  decision?: Decision | null;
  // Deliberately-parked flag (M8 V56, KAN-977) — distinct from the backlog itself,
  // which is derived (no cycle assigned) rather than stored.
  parked: boolean;
  // The sprint this card belongs to; null = unscheduled (the backlog).
  cycle_id?: number | null;
  // Card-to-card dependencies (KAN-28/KAN-30): ids of cards that block this one
  // (blocked_by) and ids of cards this one blocks (blocks). `blocked` is the
  // derived signal — true when >=1 blocker is not yet done (KAN-29).
  blocked_by: number[];
  blocks: number[];
  blocked: boolean;
  // Work-links (KAN-32/KAN-34): PR / branch / CI URLs, inlined on every card read.
  links: CardLink[];
  created_at: string;
  updated_at: string;
  // When the card last entered done (PAN-237); null while it isn't done.
  done_at?: string | null;
}

// A board-scoped, colored label a card can carry (M5 V11, KAN-244).
export interface Label {
  id: number;
  board_id: number;
  name: string;
  color: string;
  // A second, independent visual dimension (M8 V64, KAN-985, issue #278): any
  // single Unicode grapheme cluster, or null — most labels won't have one.
  emoji: string | null;
  created_at: string;
  // How many cards carry this label. Present ONLY on the board's label list
  // (GET /boards/{id}/labels) — the labels nested under a card read deliberately
  // omit it, so a card payload doesn't carry a redundant count per label.
  // Optional here because both shapes deserialize into this one interface.
  usage_count?: number;
}

// The label colour palette (V62, KAN-983) — "the palette is the picker" (SHAPING
// D11). Each token is defined for BOTH themes as `--label-<token>` in app.css, which
// is the entire point of a token over a hex: M6's design system defines every colour
// twice, and a single user-picked hex is unreadable in one theme about half the time.
//
// DISJOINT from the semantic tokens (--accent/--agent/--danger/--success/--warning)
// and from Card.svelte's priority dots, so a label can never read as a status — and
// that is MEASURED, not eyeballed: seven rather than the shape's "~12" because CIE
// Lab ΔE against every status colour in both themes rejected the rest. See
// backend/app/palette.py for the numbers.
//
// Third of the three places this list lives (Python validates, CSS renders, this
// draws the grid), and the only one of the app's three-places rules that is actually
// PROVEN rather than trusted: backend/tests/unit/test_palette.py parses this file and
// app.css and asserts both agree with LABEL_PALETTE in palette.py.
export const LABEL_PALETTE = [
  "sky",
  "blue",
  "cyan",
  "fuchsia",
  "mulberry",
  "pink",
  "ink",
] as const;

export type LabelPaletteToken = (typeof LABEL_PALETTE)[number];

// The token a new label starts on, matching palette.py's DEFAULT_LABEL_COLOR and the
// CLI's `label create` fallback, so a label made here and one made from the terminal
// start the same colour. (Those two had silently drifted — the CLI used #64748b and
// this file #94a3b8, each with a comment claiming it matched the other.)
export const DEFAULT_LABEL_COLOR: LabelPaletteToken = "ink";

// Resolve a stored `label.color` to something CSS can paint.
//
// A palette token becomes `var(--label-sky)` and so follows the theme. Anything else
// is passed through untouched, which is what lets pre-V62 labels keep rendering with
// no value migration (SHAPING D11): a stored "#0ea5e9" still paints, and even a
// stored "banana" still paints exactly as badly as it did before — the validator
// stops NEW ones, it does not rewrite old ones.
export function labelColor(color: string): string {
  return (LABEL_PALETTE as readonly string[]).includes(color)
    ? `var(--label-${color})`
    : color;
}

// A work-link on a card (KAN-32): a label (e.g. "PR", "branch", "CI") + a url.
export interface CardLink {
  id: number;
  label: string;
  url: string;
  // PAN-267: what it is evidence of ("link" = a plain work-link), and who added it.
  kind?: "link" | "pr" | "ci_run" | "screenshot" | "recording" | "note" | "artifact";
  added_by?: string | null;
  added_by_agent_label?: string | null;
  // A PR link's last known state from auto-sync (PAN-242).
  state?: "open" | "merged" | "closed" | null;
  created_at: string;
}

// A reviewer verdict (PAN-268). Append-only; the card carries the latest.
export type VerdictValue = "pass" | "fail" | "needs_po";
export interface Verdict {
  id: number;
  card_id: number;
  verdict: VerdictValue;
  summary: string | null;
  evidence_ids: number[];
  actor_label: string | null;
  actor_kind: string;
  actor_agent_label: string | null;
  created_at: string;
}

export async function addVerdict(
  cardId: number,
  verdict: VerdictValue,
  summary?: string,
): Promise<Verdict> {
  const res = await fetch(`${API}/cards/${cardId}/verdicts`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ verdict, summary: summary || undefined }),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

// A note/comment on a card (KAN-33): a body authored by a user. Not inlined on
// card reads — fetched on demand via listComments. `author_id` is null once the
// authoring user is deleted (SET NULL).
export interface Comment {
  id: number;
  body: string;
  author_id: string | null;
  // ADR 0027: the agent token's label when an agent wrote it; null for a human.
  author_agent_label?: string | null;
  created_at: string;
  edited_at?: string | null;
}

export interface CardCreate {
  title: string;
  description?: string | null;
  column?: Column;
  story_points?: number | null;
  assignee?: string | null;
  epic_id?: number | null;
  board_id?: number;
  // M5 V11: priority (default "none"), optional due date, and the label ids to
  // attach (each must belong to the card's board).
  priority?: Priority;
  risk?: Risk;
  acceptance?: { text: string; status?: CriterionStatus }[];
  due_date?: string | null;
  label_ids?: number[];
  // Deliberately-parked flag (M8 V56, KAN-977); defaults false server-side.
  parked?: boolean;
}

// Field edits only — no column (moving is done via /move, not PATCH).
// `epic_id` re-links the story to a different epic (or null to clear).
// `label_ids` *replaces* the card's label set ([] clears it; omit to leave it).
export interface CardUpdate {
  title?: string;
  description?: string | null;
  story_points?: number | null;
  assignee?: string | null;
  epic_id?: number | null;
  priority?: Priority;
  risk?: Risk;
  // Replaces the whole checklist; echo an item's id to keep it.
  acceptance?: { id?: number; text: string; status?: CriterionStatus }[];
  due_date?: string | null;
  label_ids?: number[];
  // No "clear to null" meaning for a NOT NULL boolean — omit to leave unchanged.
  parked?: boolean;
}

// Derived per-epic health signal (V32, KAN-296) — computed server-side from the
// epic's target_date vs. remaining child work; null when the epic has no target_date.
export type EpicHealth = "on_track" | "at_risk" | "overdue";

// Derived rollup over an epic's non-deleted child cards (V32, KAN-296).
export interface EpicProgress {
  total: number;
  done: number;
  percent: number; // 0–100
}

// An epic is a grouping a story can belong to (ADR 0009), scoped to a board (V7).
export interface Epic {
  id: number;
  ticket_number: string;
  board_id: number;
  // Board-local numbering on the epic's own per-board sequence (M8 V52, KAN-973):
  // `ref` renders as `ENG-E7`. Same optionality and same not-yet-rendered note as
  // `Card`.
  board_seq: number;
  ref: string | null;
  name: string;
  description: string | null;
  // Lightweight project fields (V31, KAN-295) — optional target/ship date + lead.
  target_date: string | null;
  lead: string | null;
  // Epic colour (M8 V63, KAN-984, issue #278) — a palette token (see LABEL_PALETTE)
  // or hex, or null for the fixed neutral chip look every epic had before this.
  color: string | null;
  // Derived, server-authoritative (V32, KAN-296): progress rollup + health signal.
  progress: EpicProgress;
  health: EpicHealth | null;
  created_at: string;
  updated_at: string;
}

export interface EpicCreate {
  name: string;
  description?: string | null;
  board_id?: number;
  // M8 V63, KAN-984: optional, a palette token or hex — omit for no colour.
  color?: string | null;
}

// A board owns a set of cards + epics (M3 V7). owner_id is a user UUID or null.
// Where a project stands (PAN-257). Mirrors the API's BoardLifecycle.
export const BOARD_LIFECYCLES = [
  "active",
  "maintenance",
  "incubating",
  "paused",
  "archived",
] as const;
export type BoardLifecycle = (typeof BOARD_LIFECYCLES)[number];

// A Definition-of-Done item on the board, and as it stands on one card (PAN-269).
export interface DodItem {
  id: number;
  text: string;
}
export interface CardDodItem extends DodItem {
  checked: boolean;
}

export async function checkDod(cardId: number, itemId: number, checked: boolean): Promise<Card> {
  const res = await fetch(`${API}/cards/${cardId}/dod/${itemId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ checked }),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export interface Board {
  id: number;
  name: string;
  definition_of_done?: DodItem[];
  dod_strict?: boolean;
  lifecycle?: BoardLifecycle;
  // Tile styling (PAN-232): an emoji or image URL, and a palette token.
  logo?: string | null;
  background?: string | null;
  // Sidebar folder (PAN-299): a group name, null when the board is in none.
  folder?: string | null;
  // Links to the project in Cuttlefish and Kaya (PAN-264); null hides the icon.
  cuttlefish_url?: string | null;
  kaya_url?: string | null;
  // The board's short ref prefix — the `ENG` in a board-local `ENG-14` (M8 V51,
  // KAN-972). Unique per OWNER, not globally, so this alone does not identify a
  // board across users; `ticket_number` stays the cross-board address. Nothing
  // renders it yet: V54 owns the display, and the chain's rule is that no ref
  // appears until every resolver understands it.
  key: string;
  owner_id: string | null;
  // The caller's effective role on this board (KAN-15): "owner" if they own it,
  // else their membership role. Drives the switcher's shared-board badge.
  role?: Role | null;
  // The workspace this board is linked to, or null for a personal board (M9 V67,
  // KAN-1056; ADR 0021). At most one workspace — no join table.
  workspace_id: number | null;
  created_at: string;
  updated_at: string;
}

export interface BoardCreate {
  name: string;
  // Optional: omit and the server derives one from the name, suffixing on
  // collision, so a create never fails on naming.
  key?: string;
  lifecycle?: BoardLifecycle;
  // Optional: link the new board to a workspace the caller is a member of (403 if
  // not). Omitted → NULL, a personal board (today's unchanged default).
  workspace_id?: number | null;
  // Which columns the board starts with (PAN-255); omitted → default.
  template?: BoardTemplate;
}

export type BoardTemplate = "default" | "scrum" | "agentic";

export interface BoardUpdate {
  name?: string;
  // Replaces the checklist ([] clears); echo an item's id to keep it (PAN-269).
  definition_of_done?: { id?: number; text: string }[];
  dod_strict?: boolean;
  key?: string;
  lifecycle?: BoardLifecycle;
  // Set or clear (null) the board's workspace link. Omitted → unchanged.
  workspace_id?: number | null;
  // Project links (PAN-264): null clears.
  cuttlefish_url?: string | null;
  kaya_url?: string | null;
  // Sidebar folder (PAN-299): null or blank takes the board out of its folder.
  folder?: string | null;
}

export interface EpicUpdate {
  name?: string;
  description?: string | null;
  // M8 V63, KAN-984: send null to clear (genuinely clearable, unlike label.color).
  color?: string | null;
}

export interface CardMove {
  column: Column;
  position?: number | null;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
    this.name = "ApiError";
  }
}

async function parseError(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") return body.detail;
    if (body?.detail) return JSON.stringify(body.detail);
  } catch {
    /* fall through */
  }
  return `Request failed (${res.status})`;
}

// The structured filter+sort grammar (M5 V14, KAN-247), shared by GET /cards and
// saved views. Every field is optional and matches a GET /cards query param, so a
// saved view's stored `query` replays verbatim. `sort` is a comma-separated list
// of keys, '-' prefix = descending (e.g. "-priority,position").
export interface CardQuery {
  column?: Column;
  epic_id?: number;
  priority?: Priority;
  label?: number;
  due_before?: string;
  overdue?: boolean;
  needs_human?: boolean;
  // The backlog (M8 V56, KAN-977) is derived (backlog=true → no cycle assigned);
  // parked is the independent, stored "deliberately parked" flag. Both combine.
  backlog?: boolean;
  parked?: boolean;
  assignee?: string;
  // Free-text full-text search over title+description (M5 V15, KAN-248). Empty is a
  // no-op server-side; `cardQueryParams` already drops empty strings.
  q?: string;
  sort?: string;
}

// Serialize a CardQuery into query params, skipping unset/empty values.
function cardQueryParams(query?: CardQuery): URLSearchParams {
  const qs = new URLSearchParams();
  if (!query) return qs;
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === "") continue;
    qs.set(key, String(value));
  }
  return qs;
}

export async function listCards(boardId?: number, query?: CardQuery): Promise<Card[]> {
  const qs = cardQueryParams(query);
  if (boardId != null) qs.set("board_id", String(boardId));
  const suffix = qs.toString() ? `?${qs}` : "";
  const res = await fetch(`${API}/cards${suffix}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function createCard(payload: CardCreate): Promise<Card> {
  const res = await fetch(`${API}/cards`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function updateCard(id: number, payload: CardUpdate): Promise<Card> {
  const res = await fetch(`${API}/cards/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function moveCard(id: number, payload: CardMove): Promise<Card> {
  const res = await fetch(`${API}/cards/${id}/move`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function deleteCard(id: number): Promise<void> {
  const res = await fetch(`${API}/cards/${id}`, { method: "DELETE" });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
}

// --- Trash & restore (KAN-20) ----------------------------------------------
// Soft-deleted (KAN-19) cards/epics can be listed, restored (un-tombstoned), or
// purged (permanent hard-delete). `deleted_at` is exposed only on these trash
// listings — the normal Card/Epic reads stay unchanged.

export interface TrashCard extends Card {
  deleted_at: string;
}

export interface TrashEpic extends Epic {
  deleted_at: string;
}

export async function listTrashCards(boardId?: number): Promise<TrashCard[]> {
  const qs = boardId != null ? `?board_id=${boardId}` : "";
  const res = await fetch(`${API}/cards/trash${qs}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function restoreCard(id: number): Promise<Card> {
  const res = await fetch(`${API}/cards/${id}/restore`, { method: "POST" });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function purgeCard(id: number): Promise<void> {
  const res = await fetch(`${API}/cards/${id}/purge`, { method: "DELETE" });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
}

export async function listTrashEpics(boardId?: number): Promise<TrashEpic[]> {
  const qs = boardId != null ? `?board_id=${boardId}` : "";
  const res = await fetch(`${API}/epics/trash${qs}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function restoreEpic(id: number): Promise<Epic> {
  const res = await fetch(`${API}/epics/${id}/restore`, { method: "POST" });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function purgeEpic(id: number): Promise<void> {
  const res = await fetch(`${API}/epics/${id}/purge`, { method: "DELETE" });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
}

// --- Card dependencies (KAN-28 API, surfaced in the UI by KAN-30) -----------
// `addDependency(cardId, blockerId)` records that `cardId` is blocked-by
// `blockerId`; `removeDependency` clears that edge. Both return the (refreshed)
// blocked card. The server enforces same-board / no-self / no-dup / no-cycle
// (422) and owner-gating — surfaced via ApiError like every other call.

export async function addDependency(cardId: number, blockerId: number): Promise<Card> {
  const res = await fetch(`${API}/cards/${cardId}/dependencies`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ blocker_id: blockerId }),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function removeDependency(cardId: number, blockerId: number): Promise<Card> {
  const res = await fetch(`${API}/cards/${cardId}/dependencies/${blockerId}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

// --- Card work-links (KAN-32 API, surfaced in the UI by KAN-34) -------------
// `addLink` attaches a label+url to a card; `removeLink` detaches one by id. Both
// return the (refreshed) card with its `links` array. Owner-gated like every call.

export async function addLink(cardId: number, label: string, url: string): Promise<Card> {
  const res = await fetch(`${API}/cards/${cardId}/links`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ label, url }),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function removeLink(cardId: number, linkId: number): Promise<Card> {
  const res = await fetch(`${API}/cards/${cardId}/links/${linkId}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

// --- Card notes / comments (KAN-33 API, surfaced in the UI by KAN-34) --------
// Comments are a thread, so unlike links they aren't inlined on card reads —
// `listComments` fetches them on demand (oldest-first). `addComment` posts one
// (author is the session user); `deleteComment` removes your own (403 otherwise).

export async function listComments(cardId: number): Promise<Comment[]> {
  const res = await fetch(`${API}/cards/${cardId}/comments`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function addComment(cardId: number, body: string): Promise<Comment> {
  const res = await fetch(`${API}/cards/${cardId}/comments`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ body }),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function deleteComment(cardId: number, commentId: number): Promise<void> {
  const res = await fetch(`${API}/cards/${cardId}/comments/${commentId}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
}

// --- Needs-human handoff (M5 V13, KAN-246) ---------------------------------
// An agent flags a card as needing a human (with an optional note); a human
// clears it. Both return the refreshed card; the resolution channel for the agent
// is the card's comments. Server-authoritative like every mutation (refetch after).

export async function needsHuman(cardId: number, attentionNote?: string | null): Promise<Card> {
  const res = await fetch(`${API}/cards/${cardId}/needs-human`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ attention_note: attentionNote ?? null }),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

// A structured ask riding the needs-human flag (PAN-270), pending or answered.
export interface Decision {
  status: "pending" | "answered";
  question: string;
  options: string[];
  recommendation: string | null;
  deadline: string | null;
  consequence: string | null;
  answer: string | null;
  answer_note: string | null;
  answered_by: string | null;
  answered_at: string | null;
}

// Clear the flag; for a pending decision, `answer` must be one of its options.
export async function resolveCard(
  cardId: number,
  payload: { answer?: string; note?: string } = {},
): Promise<Card> {
  const res = await fetch(`${API}/cards/${cardId}/resolve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

// Mark one acceptance criterion without rewriting the others (PAN-265).
export async function markCriterion(
  cardId: number,
  itemId: number,
  status: CriterionStatus,
): Promise<Card> {
  const res = await fetch(`${API}/cards/${cardId}/acceptance/${itemId}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

// One row of the cross-board "needs you" list (PAN-259).
export interface NeedsYouItem {
  card_id: number;
  ticket_number: string;
  ref: string | null;
  title: string;
  board_id: number;
  board_name: string;
  priority: string;
  attention_note: string | null;
  decision: Decision | null;
  flagged_at: string;
  age_seconds: number;
  overdue: boolean;
}

// One row of the portfolio summary (PAN-258).
export interface BoardSummary {
  id: number;
  name: string;
  key: string;
  lifecycle: BoardLifecycle;
  workspace_id: number | null;
  cuttlefish_url?: string | null;
  kaya_url?: string | null;
  logo?: string | null;
  background?: string | null;
  counts: Record<string, number>;
  blocked: number;
  needs_human: number;
  overdue_decisions: number;
  signals: { code: "stale" | "over_wip" | "blocked_too_long" | "ci_failing"; reason: string }[];
  oldest_in_progress_seconds: number | null;
  last_activity_at: string | null;
  current_cycle: { id: number; name: string; starts_on: string | null; ends_on: string | null } | null;
}

// The portfolio's health thresholds (PAN-261), all in the same units the API takes.
export interface HealthThresholds {
  stale_days: number;
  wip_limit: number;
  blocked_days: number;
  ci_days: number;
}

export async function listBoardsSummary(t?: HealthThresholds): Promise<BoardSummary[]> {
  const qs = t ? `?${new URLSearchParams(Object.entries(t).map(([k, v]) => [k, String(v)]))}` : "";
  const res = await fetch(`${API}/boards/summary${qs}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function listNeedsYou(): Promise<NeedsYouItem[]> {
  const res = await fetch(`${API}/needs-you`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function listEpics(boardId?: number): Promise<Epic[]> {
  const qs = boardId != null ? `?board_id=${boardId}` : "";
  const res = await fetch(`${API}/epics${qs}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function createEpic(payload: EpicCreate): Promise<Epic> {
  const res = await fetch(`${API}/epics`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function updateEpic(id: number, payload: EpicUpdate): Promise<Epic> {
  const res = await fetch(`${API}/epics/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function deleteEpic(id: number): Promise<void> {
  const res = await fetch(`${API}/epics/${id}`, { method: "DELETE" });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
}

// --- Board labels (M5 V11, KAN-244) ----------------------------------------
// Labels are board-scoped, colored tags. List/create are addressed by board;
// delete is addressed by the label's own id. Attach to cards via `label_ids` on
// create/update. Server-authoritative like every mutation (refetch after).

export interface LabelCreate {
  name: string;
  color: string;
  // M8 V64, KAN-985: optional, a single grapheme cluster — omit for no emoji.
  emoji?: string | null;
}

// Field edits for a label (V61, KAN-982). Both optional — only the keys present
// are sent, so recolouring never touches the name. Neither is nullable: a label
// with no name or no colour cannot render, so there is nothing to "clear". `emoji`
// (M8 V64, KAN-985) is the exception — send null to clear it.
export interface LabelUpdate {
  name?: string;
  color?: string;
  emoji?: string | null;
}

export async function listLabels(boardId: number): Promise<Label[]> {
  const res = await fetch(`${API}/boards/${boardId}/labels`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function createLabel(boardId: number, payload: LabelCreate): Promise<Label> {
  const res = await fetch(`${API}/boards/${boardId}/labels`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function updateLabel(id: number, payload: LabelUpdate): Promise<Label> {
  const res = await fetch(`${API}/labels/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function deleteLabel(id: number): Promise<void> {
  const res = await fetch(`${API}/labels/${id}`, { method: "DELETE" });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
}

// --- Saved views (M5 V14, KAN-247) -----------------------------------------
// A named, persisted card query on a board. `query` is the CardQuery grammar;
// applying it (via listCards) reproduces the view's result set. Board-scoped;
// server-authoritative like every mutation (refetch after).

export interface SavedView {
  id: number;
  board_id: number;
  name: string;
  query: CardQuery;
  created_at: string;
}

export interface SavedViewCreate {
  name: string;
  query?: CardQuery;
}

export async function listViews(boardId: number): Promise<SavedView[]> {
  const res = await fetch(`${API}/boards/${boardId}/views`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function createView(
  boardId: number,
  payload: SavedViewCreate,
): Promise<SavedView> {
  const res = await fetch(`${API}/boards/${boardId}/views`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ name: payload.name, query: payload.query ?? {} }),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function deleteView(boardId: number, viewId: number): Promise<void> {
  const res = await fetch(`${API}/boards/${boardId}/views/${viewId}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
}

// --- Boards (Milestone 3 V7, ADR 0012) -------------------------------------

export async function listBoards(): Promise<Board[]> {
  const res = await fetch(`${API}/boards`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function createBoard(payload: BoardCreate): Promise<Board> {
  const res = await fetch(`${API}/boards`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function updateBoard(id: number, payload: BoardUpdate): Promise<Board> {
  const res = await fetch(`${API}/boards/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function deleteBoard(id: number): Promise<void> {
  const res = await fetch(`${API}/boards/${id}`, { method: "DELETE" });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
}

// --- Workspaces (Milestone 9, ADR 0021) ------------------------------------------
// A workspace is the tenant tier above a user: a group of members whose "owner" role
// (a workspace may have several) manages membership, and to whose boards a workspace role
// grants a default viewer/editor/owner access a board's own BoardMember rows can
// still override (V68, KAN-1057). Workspaces are user-scoped, not board-scoped — a
// user sees only the workspaces they belong to (membership IS the visibility rule).

export interface Workspace {
  id: number;
  name: string;
  // The caller's role on this workspace (viewer/editor/owner) — never null on a
  // response reached through the router, since every visible workspace is one the
  // caller is a member of.
  role: Role | null;
  created_at: string;
  updated_at: string;
}

export interface WorkspaceCreate {
  name: string;
}

export interface WorkspaceUpdate {
  name?: string;
}

export async function listWorkspaces(): Promise<Workspace[]> {
  const res = await fetch(`${API}/workspaces`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function createWorkspace(payload: WorkspaceCreate): Promise<Workspace> {
  const res = await fetch(`${API}/workspaces`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function updateWorkspace(id: number, payload: WorkspaceUpdate): Promise<Workspace> {
  const res = await fetch(`${API}/workspaces/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function deleteWorkspace(id: number): Promise<void> {
  const res = await fetch(`${API}/workspaces/${id}`, { method: "DELETE" });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
}

// Workspace membership (mirrors board Member exactly — add/remove/re-role, owner-role
// gated). `workspace_id` lives in the path (mounted under /workspaces/{id}/members).

export interface WorkspaceMember {
  id: number;
  workspace_id: number;
  user_id: string;
  email: string | null;
  role: Role;
  created_at: string;
  updated_at: string;
}

export interface WorkspaceMemberCreate {
  email?: string;
  user_id?: string;
  role?: Role;
}

export interface WorkspaceMemberUpdate {
  role: Role;
}

export async function listWorkspaceMembers(workspaceId: number): Promise<WorkspaceMember[]> {
  const res = await fetch(`${API}/workspaces/${workspaceId}/members`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function addWorkspaceMember(
  workspaceId: number,
  payload: WorkspaceMemberCreate,
): Promise<WorkspaceMember> {
  const res = await fetch(`${API}/workspaces/${workspaceId}/members`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function updateWorkspaceMember(
  workspaceId: number,
  memberId: number,
  payload: WorkspaceMemberUpdate,
): Promise<WorkspaceMember> {
  const res = await fetch(`${API}/workspaces/${workspaceId}/members/${memberId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function removeWorkspaceMember(workspaceId: number, memberId: number): Promise<void> {
  const res = await fetch(`${API}/workspaces/${workspaceId}/members/${memberId}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
}

// --- Agent tokens (Milestone 3 V9, ADR 0014) -------------------------------
// Self-serve personal access tokens: a token acts as its owning user (inherits
// board access). The secret is returned exactly once, on create.

// A token is an observer (read: GET only) or operator (write: full access) —
// M5 V18, KAN-251. Existing tokens default to write.
export type TokenScope = "read" | "write" | "write-no-delete";

// ADR 0027: a person's own credential, or a labelled agent's. Both act as the owner.
export type TokenKind = "personal" | "agent";

export interface Token {
  id: number;
  name: string;
  token_prefix: string;
  scope: TokenScope;
  created_at: string;
  last_used_at: string | null;
  expires_at: string | null;
  kind: TokenKind;
  label: string | null;
  // ADR 0027: columns this token may move or create cards into (null = any), and
  // the ``approve`` scope (personal tokens only).
  move_into: Column[] | null;
  approve: boolean;
  // The connected app's registered name, for a token minted via the OAuth
  // authorization_code/refresh_token grants (ADR 0026, KAN-1736) — null for a
  // self-serve Tokens-UI/device-flow PAT.
  client_name: string | null;
}

// The create response — metadata plus the raw secret (shown once, never again).
export interface TokenCreated extends Token {
  token: string;
}

export interface TokenCreate {
  name: string;
  scope?: TokenScope;
  expires_at?: string | null;
  kind?: TokenKind;
  label?: string;
  move_into?: Column[];
  approve?: boolean;
}

// The server's slug rule for an agent label (schemas.TOKEN_LABEL_PATTERN).
export const TOKEN_LABEL_RE = /^[a-z0-9][a-z0-9-]{0,39}$/;

export async function listTokens(): Promise<Token[]> {
  const res = await fetch(`${API}/tokens`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function createToken(payload: TokenCreate): Promise<TokenCreated> {
  const res = await fetch(`${API}/tokens`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function deleteToken(id: number): Promise<void> {
  const res = await fetch(`${API}/tokens/${id}`, { method: "DELETE" });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
}

// --- Device-flow consent screen (ADR 0024, KAN-1729) -------------------------
// Unversioned, like /auth/github/* above — these are NOT under /api/v1.

export interface DeviceAuthorization {
  user_code: string;
  status: "pending" | "approved" | "denied";
  requested_scope: TokenScope;
  requested_board_ids: number[] | null;
  requested_label?: string | null;
  expires_at: string;
}

export async function getDeviceAuthorization(userCode: string): Promise<DeviceAuthorization> {
  const res = await fetch(`/auth/device/${encodeURIComponent(userCode)}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function approveDeviceAuthorization(
  userCode: string,
  payload: { scope: TokenScope; board_ids: number[] | null },
): Promise<DeviceAuthorization> {
  const res = await fetch(`/auth/device/${encodeURIComponent(userCode)}/approve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function denyDeviceAuthorization(userCode: string): Promise<void> {
  const res = await fetch(`/auth/device/${encodeURIComponent(userCode)}/deny`, {
    method: "POST",
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
}

// --- authorization_code + PKCE consent screen (ADR 0026, KAN-1735) ----------
// The second entry path DeviceApproval.svelte reaches, for a browser-embedded
// OAuth client (Claude.ai et al.) rather than the CLI's device flow above.
// Unversioned, like the device-flow routes — NOT under /api/v1.

export interface AuthorizeParams {
  client_id: string;
  redirect_uri: string;
  code_challenge: string;
  code_challenge_method: string;
  resource: string;
  scope: TokenScope;
  state: string | null;
}

export interface AuthorizeInfo {
  client_name: string | null;
  requested_scope: TokenScope;
  resource: string;
}

export interface AuthorizeRedirect {
  redirect_to: string;
}

function authorizeQuery(params: AuthorizeParams): string {
  const q = new URLSearchParams({
    client_id: params.client_id,
    redirect_uri: params.redirect_uri,
    code_challenge: params.code_challenge,
    code_challenge_method: params.code_challenge_method,
    resource: params.resource,
    scope: params.scope,
  });
  if (params.state !== null) q.set("state", params.state);
  return q.toString();
}

export async function getAuthorizeInfo(params: AuthorizeParams): Promise<AuthorizeInfo> {
  const res = await fetch(`/auth/authorize/info?${authorizeQuery(params)}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function approveAuthorize(
  params: AuthorizeParams,
  payload: { scope: TokenScope; board_ids: number[] | null },
): Promise<AuthorizeRedirect> {
  const res = await fetch(`/auth/authorize/approve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...params, ...payload }),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function denyAuthorize(params: AuthorizeParams): Promise<AuthorizeRedirect> {
  const res = await fetch(`/auth/authorize/deny`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

// --- Board members (KAN-12 API, surfaced in the UI by KAN-14) --------------
// A board can have members (users other than the owner) with a role. The
// management API is owner-gated (403 for non-owners). Members are scoped to a
// board, so every call carries the board id in its path.

export type Role = "viewer" | "editor" | "owner";

export interface Member {
  id: number;
  board_id: number;
  user_id: string;
  // The member's email, populated server-side from the user table.
  email: string | null;
  role: Role;
  created_at: string;
  updated_at: string;
}

// Add a member by email (the UI path) or user_id — exactly one. `role` defaults
// to "viewer" server-side.
export interface MemberCreate {
  email?: string;
  user_id?: string;
  role?: Role;
}

export interface MemberUpdate {
  role: Role;
}

export async function listMembers(boardId: number): Promise<Member[]> {
  const res = await fetch(`${API}/boards/${boardId}/members`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function addMember(boardId: number, payload: MemberCreate): Promise<Member> {
  const res = await fetch(`${API}/boards/${boardId}/members`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function updateMember(
  boardId: number,
  memberId: number,
  payload: MemberUpdate,
): Promise<Member> {
  const res = await fetch(`${API}/boards/${boardId}/members/${memberId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function removeMember(boardId: number, memberId: number): Promise<void> {
  const res = await fetch(`${API}/boards/${boardId}/members/${memberId}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
}

// --- Activity feed (KAN-18, reading KAN-17's write path) --------------------
// One append-only audit record per board-domain mutation. The feed is
// member-scoped (owner + members can read) and newest-first, keyset-paginated
// over the X-Next-Cursor response header exactly like GET /cards.

export type ActivityEntityType = "card" | "epic" | "board";
// Mirrors backend VALID_ACTIVITY_ACTIONS (models.py): the CRUD verbs plus V13's
// attention/resolved handoff events and KAN-239's purged (permanent destruction).
export type ActivityAction =
  | "created"
  | "updated"
  | "deleted"
  | "moved"
  | "restored"
  | "attention"
  | "resolved"
  | "purged";

// How an activity row names its actor: "alex, for you@example.com" for an agent
// token's write (ADR 0027), the plain label otherwise.
export function actorDisplay(a: Pick<Activity, "actor_label" | "actor_agent_label">): string {
  const owner = a.actor_label ?? "unknown";
  return a.actor_agent_label ? `${a.actor_agent_label}, for ${owner}` : owner;
}

export interface Activity {
  id: number;
  board_id: number;
  // The acting user (UUID), or null once that user is deleted (SET NULL).
  actor_user_id: string | null;
  // Denormalised human handle for the actor (email / assignee), survives deletion.
  actor_label: string | null;
  // ADR 0027: "human" | "agent" (null on rows that predate it) and the agent token's
  // label; an agent row reads "<label>, for <actor_label>".
  actor_kind?: "human" | "agent" | null;
  actor_agent_label?: string | null;
  entity_type: ActivityEntityType;
  entity_id: number;
  action: ActivityAction;
  summary: string;
  ts: string;
}

// A page of activity plus the opaque cursor for the next (older) page, or null on
// the last page — the caller echoes it back to page through the feed.
export interface ActivityPage {
  entries: Activity[];
  nextCursor: string | null;
}

const NEXT_CURSOR_HEADER = "X-Next-Cursor";

export async function listActivity(
  boardId: number,
  // M5 V16 (KAN-249): optional `actor` (exact actor_label) + `action` filters,
  // AND-ed server-side, so the dashboard can slice the feed by who did what.
  opts: { limit?: number; cursor?: string; actor?: string; action?: string } = {},
): Promise<ActivityPage> {
  const qs = new URLSearchParams();
  if (opts.limit != null) qs.set("limit", String(opts.limit));
  if (opts.cursor != null) qs.set("cursor", opts.cursor);
  if (opts.actor) qs.set("actor", opts.actor);
  if (opts.action) qs.set("action", opts.action);
  const suffix = qs.toString() ? `?${qs}` : "";
  const res = await fetch(`${API}/boards/${boardId}/activity${suffix}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  const entries: Activity[] = await res.json();
  return { entries, nextCursor: res.headers.get(NEXT_CURSOR_HEADER) };
}

// --- Notifications (V37 API, KAN-301; surfaced in the UI by V39, KAN-303) -----
// A per-user inbox of events a human shouldn't miss. Poll/pull only (ADR 0007) —
// no websockets; the client polls `GET /notifications`. Owner-scoped: a caller
// only ever sees their own rows. `read_at` is null while unread.

// Mirrors the backend VALID_NOTIFICATION_KINDS (models.py) — the four events a
// human shouldn't miss.
export type NotificationKind = "needs_human" | "blocked" | "ci_failed" | "assigned";

export interface Notification {
  id: number;
  // The recipient (UUID) — always the current caller on the owner-scoped list.
  user_id: string;
  board_id: number;
  // The card the event is about, or null once that card is purged (SET NULL).
  card_id: number | null;
  kind: NotificationKind;
  body: string;
  // ISO timestamp once marked read; null while unread.
  read_at: string | null;
  created_at: string;
}

// List the caller's notifications, newest-first. `unread: true` → only the unread
// ones (server-side `?unread=true`); default returns all.
export async function listNotifications(
  opts: { unread?: boolean } = {},
): Promise<Notification[]> {
  const suffix = opts.unread ? "?unread=true" : "";
  const res = await fetch(`${API}/notifications${suffix}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

// Mark one of the caller's notifications read (idempotent server-side). Returns the
// updated row so the caller could reconcile, though the store just refetches.
export async function markNotificationRead(id: number): Promise<Notification> {
  const res = await fetch(`${API}/notifications/${id}`, { method: "PATCH" });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

// --- Board metrics (M5 V17 API, surfaced in the UI by V16, KAN-249/KAN-250) --
// Derived fleet-flow metrics for a board over a period — throughput, cycle time,
// aging WIP, and a per-assignee breakdown. All computed server-side from the
// activity feed + card timestamps (no stored metric). Read-only; owner/member-gated.

export interface CycleTimeMetrics {
  count: number;
  avg_seconds: number | null;
  median_seconds: number | null;
  p90_seconds: number | null;
}

export interface AgingWipItem {
  card_id: number;
  ticket_number: string;
  // The board-local ref (V54, KAN-975); null when the server did not render one.
  ref: string | null;
  assignee: string | null;
  age_seconds: number;
}

export interface AgingWipMetrics {
  count: number;
  avg_seconds: number | null;
  max_seconds: number | null;
  items: AgingWipItem[];
}

export interface AssigneeMetrics {
  assignee: string | null;
  throughput: number;
  wip: number;
}

export interface BoardMetrics {
  board_id: number;
  generated_at: string;
  since: string | null;
  until: string;
  throughput: number;
  cycle_time: CycleTimeMetrics;
  aging_wip: AgingWipMetrics;
  by_assignee: AssigneeMetrics[];
}

export async function getBoardMetrics(
  boardId: number,
  opts: { since?: string; window?: string } = {},
): Promise<BoardMetrics> {
  const qs = new URLSearchParams();
  if (opts.since) qs.set("since", opts.since);
  if (opts.window) qs.set("window", opts.window);
  const suffix = qs.toString() ? `?${qs}` : "";
  const res = await fetch(`${API}/boards/${boardId}/metrics${suffix}`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

// --- Cycles / iterations (V33 API) + cycle burndown/velocity (V34, KAN-298) --
// A cycle is a board-scoped, time-boxed iteration a story can belong to. Its
// metrics (burndown / velocity) are derived server-side from the cycle's card
// state + the activity feed (no stored metric). Read-only; owner/member-gated.

export interface Cycle {
  id: number;
  board_id: number;
  name: string;
  starts_on: string | null;
  ends_on: string | null;
  created_at: string;
  // The planning interval this cycle belongs to, if any (M8 V57, KAN-978) — a
  // grouping one level above the cycle, e.g. a quarter containing several sprints.
  planning_interval_id: number | null;
  // Set when the cycle was explicitly closed (M8 V59); null = open.
  closed_at?: string | null;
}

// A board-scoped grouping one level above the cycle (M8 V57, KAN-978) —
// structurally identical to Cycle, field for field. Read-only here; creating/
// renaming/deleting one is a CLI-only affordance (`pandan pi ...`) for now.
export interface PlanningInterval {
  id: number;
  board_id: number;
  name: string;
  starts_on: string | null;
  ends_on: string | null;
  created_at: string;
}

export interface WorkTotals {
  count: number;
  points: number;
}

export interface BurndownPoint {
  date: string; // ISO calendar day (YYYY-MM-DD, UTC)
  remaining: number;
  completed: number;
  ideal: number;
}

export interface CycleMetrics {
  board_id: number;
  cycle_id: number;
  generated_at: string;
  starts_on: string | null;
  ends_on: string | null;
  committed: WorkTotals;
  completed: WorkTotals;
  velocity: number;
  unit: "points" | "count";
  burndown: BurndownPoint[];
}

export interface CycleGenerateRequest {
  start: string; // calendar day, YYYY-MM-DD
  length_days: number;
  count: number;
  // `{n}` interpolates the 1-indexed position in this run, e.g. "Sprint {n}".
  name_template: string;
}

// Back-to-back [starts_on, ends_on) cycles in one all-or-nothing call (M8 V58).
export async function generateCycles(
  boardId: number,
  payload: CycleGenerateRequest,
): Promise<Cycle[]> {
  const res = await fetch(`${API}/boards/${boardId}/cycles/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

// Explicitly close a cycle (M8 V59): cards not done move to `rolloverTo` (an open
// cycle id) or to the backlog (null). Never automatic.
export async function closeCycleApi(
  boardId: number,
  cycleId: number,
  rolloverTo: number | null,
): Promise<{ closed_at: string; rolled_over_count: number; rollover_to: number | null }> {
  const res = await fetch(`${API}/boards/${boardId}/cycles/${cycleId}/close`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rollover_to: rolloverTo }),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function listCycles(boardId: number): Promise<Cycle[]> {
  const res = await fetch(`${API}/boards/${boardId}/cycles`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function getCycleMetrics(
  boardId: number,
  cycleId: number,
): Promise<CycleMetrics> {
  const res = await fetch(`${API}/boards/${boardId}/cycles/${cycleId}/metrics`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function listPlanningIntervals(boardId: number): Promise<PlanningInterval[]> {
  const res = await fetch(`${API}/boards/${boardId}/planning-intervals`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

// --- Auth (Milestone 3 V6, ADR 0011) ---------------------------------------
// The fastapi-users auth + identity routes live at the origin root (/auth,
// /users), NOT under /api/v1 — they're session plumbing, so no API prefix.

export interface CurrentUser {
  id: string;
  email: string;
  is_active: boolean;
  is_superuser: boolean;
  is_verified: boolean;
}

// The signed-in user, or null when logged out (401). The app-shell auth check.
export async function getCurrentUser(): Promise<CurrentUser | null> {
  const res = await fetch("/users/me");
  if (res.status === 401) return null;
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function logout(): Promise<void> {
  const res = await fetch("/auth/logout", { method: "POST" });
  // 204 on success; 401 means the session was already gone — both are "logged out".
  if (!res.ok && res.status !== 401) throw new ApiError(res.status, await parseError(res));
}

// The GitHub authorize endpoint returns JSON `{ authorization_url }` rather than a
// redirect, so we fetch it and then navigate the browser there (ADR 0011). On the
// return trip the backend sets the session cookie and redirects to `/`.
export async function startGitHubLogin(): Promise<void> {
  const res = await fetch("/auth/github/authorize");
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  const { authorization_url } = await res.json();
  window.location.href = authorization_url;
}


// --- board columns (ADR 0029, PAN-254) --------------------------------------------------

export async function listColumns(boardId: number): Promise<BoardColumn[]> {
  const res = await fetch(`${API}/boards/${boardId}/columns`);
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function createColumn(
  boardId: number,
  payload: { name: string; category: ColumnCategory },
): Promise<BoardColumn> {
  const res = await fetch(`${API}/boards/${boardId}/columns`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export interface BoardColumnPatch {
  name?: string;
  category?: ColumnCategory;
  color?: string | null;
  wip_limit?: number | null;
  wip_strict?: boolean;
  position?: number;
}

export async function updateColumn(
  boardId: number,
  key: string,
  payload: BoardColumnPatch,
): Promise<BoardColumn> {
  const res = await fetch(`${API}/boards/${boardId}/columns/${encodeURIComponent(key)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
  return res.json();
}

export async function deleteColumn(boardId: number, key: string, moveTo?: string): Promise<void> {
  const qs = moveTo ? `?move_to=${encodeURIComponent(moveTo)}` : "";
  const res = await fetch(`${API}/boards/${boardId}/columns/${encodeURIComponent(key)}${qs}`, {
    method: "DELETE",
  });
  if (!res.ok) throw new ApiError(res.status, await parseError(res));
}
