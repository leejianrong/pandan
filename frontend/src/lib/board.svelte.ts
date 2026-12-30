// Board state as Svelte 5 runes (SHAPING §Board state).
// After every mutation we refetch GET /api/cards; the server state is
// authoritative — no optimistic UI (BREADBOARD §7).

import { scopeCards, type SprintSelection } from "./sprintScope";
import {
  addDependency,
  addLink,
  createBoard,
  createCard,
  createEpic,
  createLabel,
  createView,
  deleteBoard,
  deleteCard,
  deleteEpic,
  deleteLabel,
  deleteView,
  listBoards,
  listCards,
  generateCycles,
  listCycles,
  closeCycleApi,
  listEpics,
  listLabels,
  updateLabel,
  listViews,
  moveCard as apiMoveCard,
  resolveCard as apiResolveCard,
  removeDependency,
  removeLink,
  updateBoard,
  type BoardLifecycle,
  type BoardTemplate,
  updateCard,
  markCriterion,
  checkDod,
  addVerdict,
  type VerdictValue,
  type CriterionStatus,
  updateEpic,
  type Board,
  type Card,
  type CardCreate,
  type CardMove,
  type CardQuery,
  type Cycle,
  type CycleGenerateRequest,
  type CardUpdate,
  type Column,
  type BoardColumn,
  type ColumnCategory,
  listColumns,
  type Epic,
  type EpicCreate,
  type EpicUpdate,
  type Label,
  type SavedView,
} from "./api";

// The active board's columns (ADR 0029). Until they load, the default three, so a board
// never renders empty while the request is in flight.
const DEFAULT_COLUMN_LIST: BoardColumn[] = [
  { key: "todo", name: "Todo", category: "todo", position: 0, color: null, wip_limit: null, wip_strict: false, card_count: 0 },
  { key: "in_progress", name: "In Progress", category: "active", position: 1, color: null, wip_limit: null, wip_strict: false, card_count: 0 },
  { key: "done", name: "Done", category: "done", position: 2, color: null, wip_limit: null, wip_strict: false, card_count: 0 },
];

export const columnStore = $state<{ columns: BoardColumn[]; error: string | null }>({
  columns: DEFAULT_COLUMN_LIST,
  error: null,
});

export async function refetchColumns(): Promise<void> {
  columnStore.error = null;
  if (boardStore.activeBoardId == null) {
    columnStore.columns = DEFAULT_COLUMN_LIST;
    return;
  }
  try {
    columnStore.columns = await listColumns(boardStore.activeBoardId);
  } catch (e) {
    columnStore.error = e instanceof Error ? e.message : "Failed to load columns";
  }
}

// The board's columns as board/pickers want them: {key, label}, in order.
export function columnList(): { key: Column; label: string }[] {
  return columnStore.columns.map((c) => ({ key: c.key, label: c.name }));
}

// What a column key means (todo / active / done). Falls back to the key itself for the
// default three, so a card read before the columns arrive still classifies.
export function categoryOf(key: Column): ColumnCategory {
  const hit = columnStore.columns.find((c) => c.key === key);
  if (hit) return hit.category;
  return key === "done" ? "done" : key === "in_progress" ? "active" : "todo";
}

// The column a quick-add lands in: the board's first todo-category column.
export function firstTodoKey(): Column {
  return columnStore.columns.find((c) => c.category === "todo")?.key ?? "todo";
}

// Boards (M3 V7). The active board scopes the card/epic views + creates. Its id is
// persisted per-browser so a reload keeps you on the same board.
export const boardStore = $state<{
  boards: Board[];
  activeBoardId: number | null;
  loading: boolean;
  error: string | null;
}>({ boards: [], activeBoardId: null, loading: false, error: null });

const ACTIVE_BOARD_KEY = "kanban.activeBoardId";

function persistActiveBoard(id: number | null): void {
  if (typeof localStorage === "undefined") return;
  if (id == null) localStorage.removeItem(ACTIVE_BOARD_KEY);
  else localStorage.setItem(ACTIVE_BOARD_KEY, String(id));
}

function readPersistedActiveBoard(): number | null {
  if (typeof localStorage === "undefined") return null;
  const raw = localStorage.getItem(ACTIVE_BOARD_KEY);
  return raw ? Number(raw) : null;
}

// A request from the sidebar for one of the board dialogs (BoardDialogs.svelte takes it).
export const boardUi = $state<{ request: null | "create" | "rename" | "delete" | "columns" }>({
  request: null,
});

export function activeBoard(): Board | null {
  return boardStore.boards.find((b) => b.id === boardStore.activeBoardId) ?? null;
}

// Load the board list and resolve which one is active: keep the current selection
// if it still exists, else the persisted one, else the first board. Does NOT load
// cards/epics — callers pair this with refetch()/refetchEpics() (or setActiveBoard).
export async function refetchBoards(): Promise<void> {
  boardStore.loading = true;
  boardStore.error = null;
  try {
    const boards = await listBoards();
    boardStore.boards = boards;
    const ids = new Set(boards.map((b) => b.id));
    let active = boardStore.activeBoardId;
    if (active == null || !ids.has(active)) active = readPersistedActiveBoard();
    if (active == null || !ids.has(active)) active = boards[0]?.id ?? null;
    boardStore.activeBoardId = active;
    persistActiveBoard(active);
  } catch (e) {
    boardStore.error = e instanceof Error ? e.message : "Failed to load boards";
  } finally {
    boardStore.loading = false;
  }
}

// Switch the active board and load its cards + epics + labels + saved views.
// Saved views belong to a board, so switching clears the active view/query first
// (else the old board's filter would carry over to the new board's cards).
// Recently opened boards, newest first, for Home's "Recently visited" row (PAN-294).
const RECENT_KEY = "pandan.recentBoards";
export function recentBoardIds(): number[] {
  try {
    const raw = JSON.parse(localStorage.getItem(RECENT_KEY) ?? "[]");
    return Array.isArray(raw) ? raw.filter((n) => Number.isInteger(n)) : [];
  } catch {
    return [];
  }
}
function rememberBoard(id: number): void {
  if (typeof localStorage === "undefined") return;
  const next = [id, ...recentBoardIds().filter((n) => n !== id)].slice(0, 8);
  localStorage.setItem(RECENT_KEY, JSON.stringify(next));
}

export async function setActiveBoard(id: number): Promise<void> {
  boardStore.activeBoardId = id;
  persistActiveBoard(id);
  rememberBoard(id);
  clearActiveView();
  await Promise.all([
    refetch(),
    refetchEpics(),
    refetchLabels(),
    refetchColumns(),
    refetchViews(),
    refetchBacklog(),
    refetchCycles(),
  ]);
}

export async function addBoard(
  name: string,
  workspaceId?: number | null,
  lifecycle?: BoardLifecycle,
  template?: BoardTemplate,
): Promise<void> {
  const created = await createBoard({
    name,
    workspace_id: workspaceId ?? undefined,
    lifecycle,
    template,
  });
  await refetchBoards();
  await setActiveBoard(created.id); // creating a board switches to it
}

export async function editBoard(
  id: number,
  name: string,
  workspaceId?: number | null,
  lifecycle?: BoardLifecycle,
  dod?: { items: { id?: number; text: string }[]; strict: boolean },
  links?: { cuttlefish: string; kaya: string },
  folder?: string,
): Promise<void> {
  await updateBoard(id, {
    name,
    workspace_id: workspaceId,
    lifecycle,
    ...(dod ? { definition_of_done: dod.items, dod_strict: dod.strict } : {}),
    ...(links
      ? { cuttlefish_url: links.cuttlefish.trim() || null, kaya_url: links.kaya.trim() || null }
      : {}),
    ...(folder !== undefined ? { folder: folder.trim() || null } : {}),
  });
  await refetchBoards();
}

export async function removeBoard(id: number): Promise<void> {
  await deleteBoard(id);
  // If the active board was deleted, drop the selection so refetchBoards picks a
  // new one (its cards/epics were cascade-deleted server-side).
  if (boardStore.activeBoardId === id) boardStore.activeBoardId = null;
  await refetchBoards();
  await Promise.all([refetch(), refetchEpics(), refetchLabels(), refetchColumns()]);
}

// A single reactive object; we mutate its properties (never reassign the export).
export const board = $state<{
  cards: Card[];
  loading: boolean;
  error: string | null;
}>({
  cards: [],
  loading: false,
  error: null,
});

// Sprint scoping (PAN-235/236). Sprints are optional per board: no cycles => no
// scoping, only the 14-day Done hide. The selection is remembered per board.
export const sprintStore = $state<{
  cycles: Cycle[];
  selection: SprintSelection;
  showAllDone: boolean;
}>({ cycles: [], selection: "active", showAllDone: false });

const SPRINT_SELECTION_KEY = "pandan.sprintSelection.";

function readSelection(boardId: number): SprintSelection {
  try {
    const raw = localStorage.getItem(SPRINT_SELECTION_KEY + boardId);
    if (raw === "all" || raw === "active") return raw;
    if (raw != null && Number.isInteger(Number(raw))) return Number(raw);
  } catch {
    /* storage unavailable — fall through to the default */
  }
  return "active";
}

export function setSprintSelection(selection: SprintSelection): void {
  sprintStore.selection = selection;
  const id = boardStore.activeBoardId;
  if (id == null) return;
  try {
    localStorage.setItem(SPRINT_SELECTION_KEY + id, String(selection));
  } catch {
    /* per-viewer convenience only */
  }
}

export async function refetchCycles(): Promise<void> {
  const id = boardStore.activeBoardId;
  if (id == null) {
    sprintStore.cycles = [];
    return;
  }
  try {
    sprintStore.cycles = await listCycles(id);
  } catch {
    sprintStore.cycles = []; // unscoped board is the safe fallback
  }
  sprintStore.selection = readSelection(id);
  // A remembered sprint that no longer exists falls back to the active one.
  if (
    typeof sprintStore.selection === "number" &&
    !sprintStore.cycles.some((c) => c.id === sprintStore.selection)
  ) {
    sprintStore.selection = "active";
  }
}

// Close a past-due cycle and roll its unfinished cards on (PAN-239), then reload.
export async function closeCycle(cycleId: number, rolloverTo: number | null): Promise<number> {
  const id = boardStore.activeBoardId;
  if (id == null) return 0;
  const done = await closeCycleApi(id, cycleId, rolloverTo);
  await Promise.all([refetchCycles(), refetch(), refetchBacklog()]);
  return done.rolled_over_count;
}

// Opt the active board into sprints: a run of back-to-back cycles, then reload so
// the board scopes to the current one. Server-authoritative like every mutation.
export async function startSprints(payload: CycleGenerateRequest): Promise<void> {
  const id = boardStore.activeBoardId;
  if (id == null) return;
  await generateCycles(id, payload);
  await refetchCycles();
}

// The cards the board actually renders: everything the server returned, narrowed
// by the sprint selection and the Done hide.
const scoped = $derived(
  scopeCards(board.cards, {
    cycles: sprintStore.cycles,
    selection: sprintStore.selection,
    showAllDone: sprintStore.showAllDone,
    now: Date.now(),
  }),
);

export function hiddenDoneCount(): number {
  return scoped.hiddenDone;
}

export function cardsFor(column: Column): Card[] {
  const cards = scoped.visible.filter((c) => c.column === column);
  // Done reads newest-completed first (PAN-237); cards without a done_at sink.
  if (categoryOf(column) === "done") {
    return cards.sort(
      (a, b) =>
        (b.done_at ? Date.parse(b.done_at) : 0) - (a.done_at ? Date.parse(a.done_at) : 0) ||
        a.position - b.position,
    );
  }
  return cards.sort((a, b) => a.position - b.position);
}

// A card by id, for rendering dependency references (blocked_by / blocks) by
// their ticket number + title (KAN-30). Null if it isn't in the loaded board —
// callers fall back to a bare id.
export function cardById(id: number): Card | null {
  // Falls back to the backlog store (M8 V56, KAN-977): the backlog view opens
  // CardModal by id too, and its cards are fetched independently of whatever
  // filter the main board view currently has active — a card the backlog holds
  // is not guaranteed to also be in `board.cards` (e.g. a saved view narrowing
  // the board to `column=done`).
  return (
    board.cards.find((c) => c.id === id) ??
    backlogStore.cards.find((c) => c.id === id) ??
    null
  );
}

// Epics live in their own store (they are not board cards — ADR 0009). Loaded
// alongside cards so both the Board (story epic-tags) and the Epics view can read
// them.
export const epicStore = $state<{
  epics: Epic[];
  loading: boolean;
  error: string | null;
}>({
  epics: [],
  loading: false,
  error: null,
});

// The epic a story belongs to (for its card-face tag), or null.
export function epicFor(id: number | null): Epic | null {
  if (id == null) return null;
  return epicStore.epics.find((e) => e.id === id) ?? null;
}

// Stories that belong to a given epic (for the Epics-view rollup).
// Stepping between cards from inside the card view (PAN-297): the modal asks for the
// neighbour by id, and that card's own component opens its modal.
export const cardNav = $state<{ openId: number | null }>({ openId: null });

// The cards either side of this one in its column, as the board lists them.
export function neighbourIds(card: Card): { prev: number | null; next: number | null } {
  const list = cardsFor(card.column);
  const i = list.findIndex((c) => c.id === card.id);
  if (i < 0) return { prev: null, next: null };
  return { prev: list[i - 1]?.id ?? null, next: list[i + 1]?.id ?? null };
}

export function cardsForEpic(epicId: number): Card[] {
  return board.cards.filter((c) => c.epic_id === epicId);
}

export async function refetch(): Promise<void> {
  board.loading = true;
  board.error = null;
  try {
    // Scope to the active board; with none selected there's nothing to show. The
    // active saved-view query (M5 V14) filters + sorts server-side — an empty
    // query means "all cards" (identical to the pre-V14 behaviour).
    board.cards =
      boardStore.activeBoardId == null
        ? []
        : await listCards(boardStore.activeBoardId, viewStore.query);
  } catch (e) {
    board.error = e instanceof Error ? e.message : "Failed to load cards";
  } finally {
    board.loading = false;
  }
}

// Card create/edit/delete can all change an epic's rollup (a new/removed child, or
// a re-linked epic_id), so refetch epics alongside cards — the Epics view's
// server-authoritative progress + health (V32, KAN-296) must not go stale.
export async function addCard(payload: CardCreate): Promise<void> {
  await createCard({ ...payload, board_id: boardStore.activeBoardId ?? undefined });
  await Promise.all([refetch(), refetchEpics(), refetchBacklog()]);
}

export async function editCard(id: number, payload: CardUpdate): Promise<void> {
  await updateCard(id, payload);
  await Promise.all([refetch(), refetchEpics(), refetchBacklog()]);
}

export async function toggleDod(cardId: number, itemId: number, checked: boolean): Promise<void> {
  await checkDod(cardId, itemId, checked);
  await Promise.all([refetch(), refetchEpics(), refetchBacklog()]);
}

export async function recordVerdict(
  cardId: number,
  verdict: VerdictValue,
  summary?: string,
): Promise<void> {
  await addVerdict(cardId, verdict, summary);
  await Promise.all([refetch(), refetchEpics(), refetchBacklog()]);
}

// Mark one acceptance criterion, or append a new one (PAN-265).
export async function markAcceptance(
  cardId: number,
  itemId: number,
  status: CriterionStatus,
): Promise<void> {
  await markCriterion(cardId, itemId, status);
  await Promise.all([refetch(), refetchEpics(), refetchBacklog()]);
}

export async function addAcceptance(card: Card, text: string): Promise<void> {
  const kept = (card.acceptance ?? []).map((c) => ({ id: c.id, text: c.text, status: c.status }));
  await updateCard(card.id, { acceptance: [...kept, { text }] });
  await Promise.all([refetch(), refetchEpics(), refetchBacklog()]);
}

// Answer a pending decision (or just clear a plain needs-human flag). Server-
// authoritative like every mutation: refetch to pick up the cleared flag.
export async function resolveHandoff(
  id: number,
  payload: { answer?: string; note?: string } = {},
): Promise<void> {
  await apiResolveCard(id, payload);
  await Promise.all([refetch(), refetchEpics(), refetchBacklog()]);
}

export async function removeCard(id: number): Promise<void> {
  await deleteCard(id);
  await Promise.all([refetch(), refetchEpics(), refetchBacklog()]);
}

// Dependency edits (KAN-30). Like every other mutation these are
// server-authoritative: the endpoint enforces the same-board / no-cycle rules
// and we refetch() to pick up the refreshed blocked_by/blocks/blocked on every
// affected card (a blocker moving in/out of a card also flips `blocked`).
export async function addBlocker(cardId: number, blockerId: number): Promise<void> {
  await addDependency(cardId, blockerId);
  await refetch();
}

export async function removeBlocker(cardId: number, blockerId: number): Promise<void> {
  await removeDependency(cardId, blockerId);
  await refetch();
}

// Work-link edits (KAN-34). Links are inlined on every card read, so like the
// other mutations these are server-authoritative: add/remove then refetch() to
// pick up the card's refreshed `links` array.
export async function addCardLink(
  cardId: number,
  label: string,
  url: string,
): Promise<void> {
  await addLink(cardId, label, url);
  await refetch();
}

export async function removeCardLink(cardId: number, linkId: number): Promise<void> {
  await removeLink(cardId, linkId);
  await refetch();
}

export async function moveCard(id: number, payload: CardMove): Promise<void> {
  // Unlike the other mutations, a drag has already changed the board visually
  // (svelte-dnd-action reorders optimistically). So on failure we must refetch
  // to snap back to the authoritative server order, then surface the error —
  // refetch() clears board.error, so set it afterwards (BREADBOARD §7).
  try {
    await apiMoveCard(id, payload);
    // A column change flips the done-count, so refresh the epic rollups too (V32).
    await Promise.all([refetch(), refetchEpics()]);
  } catch (e) {
    await refetch();
    board.error = e instanceof Error ? e.message : "Failed to move card";
  }
}

export async function refetchEpics(): Promise<void> {
  epicStore.loading = true;
  epicStore.error = null;
  try {
    epicStore.epics =
      boardStore.activeBoardId == null ? [] : await listEpics(boardStore.activeBoardId);
  } catch (e) {
    epicStore.error = e instanceof Error ? e.message : "Failed to load epics";
  } finally {
    epicStore.loading = false;
  }
}

export async function addEpic(payload: EpicCreate): Promise<void> {
  await createEpic({ ...payload, board_id: boardStore.activeBoardId ?? undefined });
  await refetchEpics();
}

export async function editEpic(id: number, payload: EpicUpdate): Promise<void> {
  await updateEpic(id, payload);
  await refetchEpics();
}

export async function removeEpic(id: number): Promise<void> {
  await deleteEpic(id);
  // Deleting an epic detaches its stories server-side (epic_id → null), so
  // refetch cards too to drop their now-stale epic tags.
  await Promise.all([refetchEpics(), refetch()]);
}

// The backlog (M8 V56, KAN-977) lives in its own store, like epics — it's a
// different filtered slice of cards (cycle_id IS NULL) than whatever query the
// main board view currently has active, so it can't share `board.cards`.
export const backlogStore = $state<{
  cards: Card[];
  loading: boolean;
  error: string | null;
}>({
  cards: [],
  loading: false,
  error: null,
});

export async function refetchBacklog(): Promise<void> {
  backlogStore.loading = true;
  backlogStore.error = null;
  try {
    backlogStore.cards =
      boardStore.activeBoardId == null
        ? []
        : await listCards(boardStore.activeBoardId, { backlog: true });
  } catch (e) {
    backlogStore.error = e instanceof Error ? e.message : "Failed to load the backlog";
  } finally {
    backlogStore.loading = false;
  }
}

// Labels live in their own store (M5 V11, KAN-244) — board-scoped, colored tags
// the CardForm/CardModal multi-select reads and each Card renders as chips. Loaded
// alongside cards + epics so a card's inlined `labels` and the picker stay in step.
export const labelStore = $state<{
  labels: Label[];
  loading: boolean;
  error: string | null;
}>({ labels: [], loading: false, error: null });

export async function refetchLabels(): Promise<void> {
  labelStore.loading = true;
  labelStore.error = null;
  try {
    labelStore.labels =
      boardStore.activeBoardId == null ? [] : await listLabels(boardStore.activeBoardId);
  } catch (e) {
    labelStore.error = e instanceof Error ? e.message : "Failed to load labels";
  } finally {
    labelStore.loading = false;
  }
}

// Create a label on the active board, then refetch the label list (server
// authoritative). Returns the created label so a caller can attach it immediately.
export async function addLabel(
  name: string,
  color: string,
  emoji?: string | null,
): Promise<Label | null> {
  if (boardStore.activeBoardId == null) return null;
  const created = await createLabel(boardStore.activeBoardId, { name, color, emoji });
  await refetchLabels();
  return created;
}

// Rename and/or recolour a label (V61, KAN-982). Refetch the cards as well as the
// labels: a card's `labels` are INLINED in its payload, so a rename that only
// refreshed labelStore would leave every chip on the board showing the old text.
// That coupling is the same one removeLabel documents below, for the same reason.
export async function editLabel(
  id: number,
  patch: { name?: string; color?: string; emoji?: string | null },
): Promise<void> {
  await updateLabel(id, patch);
  await Promise.all([refetchLabels(), refetch()]);
}

// Delete a label board-wide; it detaches from every card server-side (cascade),
// so refetch cards too to drop the now-stale chips.
export async function removeLabel(id: number): Promise<void> {
  await deleteLabel(id);
  await Promise.all([refetchLabels(), refetch()]);
}

// Saved views + the active query (M5 V14, KAN-247). `query` is the live filter+sort
// applied to the board (empty = all cards); `activeViewId` names the saved view it
// came from (null = an ad-hoc/unsaved query). `mode` toggles the board vs. a
// sortable table over the same (filtered) cards. Server-authoritative: changing the
// query refetch()es so the board only ever shows what the server returned.
export const viewStore = $state<{
  views: SavedView[];
  activeViewId: number | null;
  query: CardQuery;
  mode: "board" | "table";
  loading: boolean;
  error: string | null;
}>({ views: [], activeViewId: null, query: {}, mode: "board", loading: false, error: null });

// Reset to the unfiltered ad-hoc query (does not refetch — callers pair it with one).
function clearActiveView(): void {
  viewStore.activeViewId = null;
  viewStore.query = {};
}

export async function refetchViews(): Promise<void> {
  viewStore.loading = true;
  viewStore.error = null;
  try {
    viewStore.views =
      boardStore.activeBoardId == null ? [] : await listViews(boardStore.activeBoardId);
  } catch (e) {
    viewStore.error = e instanceof Error ? e.message : "Failed to load views";
  } finally {
    viewStore.loading = false;
  }
}

// Activate a saved view (apply its stored query), or pass null for "All cards"
// (the unfiltered ad-hoc query). Refetches so the board reflects the server.
export async function setActiveView(id: number | null): Promise<void> {
  if (id == null) {
    clearActiveView();
  } else {
    const view = viewStore.views.find((v) => v.id === id);
    if (!view) return;
    viewStore.activeViewId = id;
    viewStore.query = { ...view.query };
  }
  await refetch();
}

// Merge an ad-hoc filter/sort change into the active query. This detaches from any
// named view (it's now an unsaved query) and refetches.
export async function setQuery(patch: Partial<CardQuery>): Promise<void> {
  const next: CardQuery = { ...viewStore.query };
  for (const [key, value] of Object.entries(patch)) {
    if (value === undefined || value === null || value === "") {
      delete (next as Record<string, unknown>)[key];
    } else {
      (next as Record<string, unknown>)[key] = value;
    }
  }
  viewStore.query = next;
  viewStore.activeViewId = null;
  await refetch();
}

// Save the current ad-hoc query as a new named view, then select it.
export async function saveCurrentView(name: string): Promise<void> {
  if (boardStore.activeBoardId == null) return;
  const created = await createView(boardStore.activeBoardId, {
    name,
    query: viewStore.query,
  });
  await refetchViews();
  viewStore.activeViewId = created.id;
}

// Delete a saved view; if it was active, fall back to the unfiltered query.
export async function removeView(id: number): Promise<void> {
  if (boardStore.activeBoardId == null) return;
  await deleteView(boardStore.activeBoardId, id);
  const wasActive = viewStore.activeViewId === id;
  await refetchViews();
  if (wasActive) await setActiveView(null);
}

// Toggle the board/table presentation (client-side only — same cards).
export function setViewMode(mode: "board" | "table"): void {
  viewStore.mode = mode;
}
