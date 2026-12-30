<script lang="ts">
  // The left sidebar (PAN-293). Persistent on wide screens, a drawer with a scrim on
  // narrow ones (App.svelte owns `open`; the topbar toggle flips it). Layout, top to
  // bottom: Search, the cross-project views (Home, Needs you), the Projects list with the
  // active project expanded into its own views, then the account entries.
  import {
    Activity,
    Archive,
    Briefcase,
    ChevronDown,
    ChevronRight,
    Columns3,
    Folder,
    MoreHorizontal,
    Pencil,
    Plus,
    Hand,
    KeyRound,
    Layers,
    LayoutDashboard,
    Search,
    Settings,
    SquareKanban,
    Tag,
    Trash2,
    Users,
    UsersRound,
  } from "lucide-svelte";
  import type { Icon } from "lucide-svelte";
  import { labelColor, type Board } from "../api";
  import { boardStore, boardUi, setActiveBoard } from "../board.svelte";
  import { DropdownMenu } from "./ui";
  import type { MenuItem } from "./ui";

  export type RailView =
    | "board"
    | "dashboard"
    | "epics"
    | "labels"
    | "backlog"
    | "activity"
    | "members"
    | "trash"
    | "portfolio"
    | "needs-you"
    | "tokens"
    | "workspaces"
    | "settings";

  let {
    view,
    open,
    wide,
    onNavigate,
    onClose,
    onSearch,
  }: {
    view: string;
    open: boolean;
    // True when the viewport is wide enough for the persistent column.
    wide: boolean;
    onNavigate: (view: RailView) => void;
    onClose: () => void;
    onSearch: () => void;
  } = $props();

  type Item = { id: RailView; label: string; icon: typeof Icon };

  const global: Item[] = [
    { id: "portfolio", label: "Home", icon: Briefcase },
    { id: "needs-you", label: "Needs you", icon: Hand },
  ];
  // The views of whichever project is active, nested under it.
  const projectViews: Item[] = [
    { id: "board", label: "Board", icon: SquareKanban },
    { id: "backlog", label: "Backlog", icon: Archive },
    { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
    { id: "epics", label: "Epics", icon: Layers },
    { id: "labels", label: "Labels", icon: Tag },
    { id: "activity", label: "Activity", icon: Activity },
    { id: "members", label: "Members", icon: Users },
    { id: "trash", label: "Trash", icon: Trash2 },
  ];
  const account: Item[] = [
    { id: "tokens", label: "Tokens", icon: KeyRound },
    { id: "workspaces", label: "Workspaces", icon: UsersRound },
    { id: "settings", label: "Settings", icon: Settings },
  ];

  // Projects whose nested view list is folded away. Persisted, so a fold survives reloads.
  const FOLD_KEY = "pandan.navFolded";
  function loadFolded(): Set<number> {
    try {
      return new Set(JSON.parse(localStorage.getItem(FOLD_KEY) ?? "[]") as number[]);
    } catch {
      return new Set();
    }
  }
  let folded = $state(loadFolded());
  function toggleFold(id: number) {
    const next = new Set(folded);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    folded = next;
    try {
      localStorage.setItem(FOLD_KEY, JSON.stringify([...next]));
    } catch {
      /* private mode: the fold just doesn't persist */
    }
  }

  // Folders (PAN-299): a board's `folder` names its group; closed ones are remembered.
  const FOLDER_KEY = "pandan.navFoldersClosed";
  function loadClosed(): Set<string> {
    try {
      return new Set(JSON.parse(localStorage.getItem(FOLDER_KEY) ?? "[]") as string[]);
    } catch {
      return new Set();
    }
  }
  let closedFolders = $state(loadClosed());
  function toggleFolder(name: string) {
    const next = new Set(closedFolders);
    if (next.has(name)) next.delete(name);
    else next.add(name);
    closedFolders = next;
    try {
      localStorage.setItem(FOLDER_KEY, JSON.stringify([...next]));
    } catch {
      /* private mode */
    }
  }

  let filter = $state("");
  const shown = $derived.by(() => {
    const q = filter.trim().toLowerCase();
    if (!q) return boardStore.boards;
    return boardStore.boards.filter(
      (b) => b.name.toLowerCase().includes(q) || (b.key ?? "").toLowerCase().includes(q),
    );
  });

  const groups = $derived.by(() => {
    const byName = new Map<string, Board[]>();
    const loose: Board[] = [];
    for (const b of shown) {
      const f = b.folder?.trim();
      if (!f) loose.push(b);
      else byName.set(f, [...(byName.get(f) ?? []), b]);
    }
    const folders = [...byName.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([name, boards]) => ({ name, boards }));
    return { folders, loose };
  });

  // Board actions for the current project (they used to sit in the top bar).
  function boardMenu(b: Board): MenuItem[] {
    const ask = (r: "rename" | "columns" | "delete") => () => {
      boardUi.request = r;
      if (!wide) onClose();
    };
    const items: MenuItem[] = [
      { label: "Edit board", icon: Pencil, onSelect: ask("rename") },
      { label: "Edit columns", icon: Columns3, onSelect: ask("columns") },
    ];
    items.push({ label: "Delete board", icon: Trash2, danger: true, separatorBefore: true, onSelect: ask("delete") });
    return items;
  }
  function newBoard() {
    boardUi.request = "create";
    if (!wide) onClose();
  }

  const hidden = $derived(!wide && !open);

  // On the drawer, picking a destination also closes it; the persistent column stays put.
  function pick(id: RailView) {
    onNavigate(id);
    if (!wide) onClose();
  }

  async function pickProject(b: Board) {
    if (b.id !== boardStore.activeBoardId) await setActiveBoard(b.id);
    pick("board");
  }

  function isUrl(s: string): boolean {
    return /^https?:\/\//.test(s);
  }

  function onKeydown(e: KeyboardEvent) {
    if (!wide && open && e.key === "Escape") onClose();
  }
</script>

<svelte:window onkeydown={onKeydown} />

{#if !wide}
  <div class="nav-scrim" class:open onclick={onClose} aria-hidden="true"></div>
{/if}

{#snippet project(b: Board)}
    {@const current = b.id === boardStore.activeBoardId}
    {@const expanded = current && !folded.has(b.id)}
    <div class="project-row">
    <button
      class="rail-item project"
      class:current
      aria-label={b.name}
      title={b.name}
      onclick={() => pickProject(b)}
    >
      <span
        class="tile"
        style={b.background ? `background:${labelColor(b.background)};color:#fff` : ""}
        aria-hidden="true"
      >
        {#if b.logo && isUrl(b.logo)}
          <img src={b.logo} alt="" />
        {:else if b.logo}
          {b.logo}
        {:else}
          {b.name.charAt(0).toUpperCase()}
        {/if}
      </span>
      <span class="label">{b.name}</span>
    </button>
    {#if current}
      <span class="row-actions">
      <button
        class="fold"
        aria-label={expanded ? `Collapse ${b.name}` : `Expand ${b.name}`}
        aria-expanded={expanded}
        onclick={() => toggleFold(b.id)}
      >
        {#if expanded}<ChevronDown size={14} />{:else}<ChevronRight size={14} />{/if}
      </button>
      <DropdownMenu items={boardMenu(b)} triggerClass="fold" triggerLabel="Board actions" align="start">
        {#snippet trigger()}<MoreHorizontal size={14} />{/snippet}
      </DropdownMenu>
      </span>
    {/if}
    </div>
    {#if expanded}
      <div class="nested">
        {#each projectViews as item (item.id)}
          {@const ItemIcon = item.icon}
          <button
            class="rail-item sub"
            class:active={view === item.id}
            aria-current={view === item.id ? "page" : undefined}
            onclick={() => pick(item.id)}
          >
            <ItemIcon size={15} />
            <span>{item.label}</span>
          </button>
        {/each}
      </div>
    {/if}
{/snippet}

<nav
  class="nav-rail"
  class:wide
  class:open
  class:collapsed={wide && !open}
  aria-label="Views"
  aria-hidden={hidden || (wide && !open)}
  inert={hidden || (wide && !open)}
>
  <button class="rail-item search" onclick={onSearch}>
    <Search size={16} />
    <span>Search</span>
    <kbd>⌘K</kbd>
  </button>

  {#each global as item (item.id)}
    {@const ItemIcon = item.icon}
    <button
      class="rail-item"
      class:active={view === item.id}
      aria-current={view === item.id ? "page" : undefined}
      onclick={() => pick(item.id)}
    >
      <ItemIcon size={16} />
      <span>{item.label}</span>
    </button>
  {/each}

  <div class="rail-heading-row">
    <div class="rail-heading">Projects</div>
    <button class="fold" aria-label="New board" title="New board" onclick={newBoard}>
      <Plus size={14} />
    </button>
  </div>
  {#if boardStore.boards.length > 1}
    <input
      class="rail-filter"
      type="search"
      placeholder="Filter projects"
      aria-label="Filter projects"
      bind:value={filter}
    />
  {/if}
  {#each groups.folders as g (g.name)}
    {@const isOpen = filter.trim() !== "" || !closedFolders.has(g.name)}
    <button
      class="rail-item folder"
      aria-expanded={isOpen}
      onclick={() => toggleFolder(g.name)}
    >
      {#if isOpen}<ChevronDown size={14} />{:else}<ChevronRight size={14} />{/if}
      <Folder size={15} />
      <span class="label">{g.name}</span>
      <span class="folder-count">{g.boards.length}</span>
    </button>
    {#if isOpen}
      <div class="in-folder">
        {#each g.boards as b (b.id)}
          {@render project(b)}
        {/each}
      </div>
    {/if}
  {/each}
  {#each groups.loose as b (b.id)}
    {@render project(b)}
  {/each}
  {#if filter && shown.length === 0}
    <p class="rail-none">No project matches</p>
  {/if}

  <div class="spacer"></div>

  {#each account as item (item.id)}
    {@const ItemIcon = item.icon}
    <button
      class="rail-item"
      class:active={view === item.id}
      aria-current={view === item.id ? "page" : undefined}
      onclick={() => pick(item.id)}
    >
      <ItemIcon size={16} />
      <span>{item.label}</span>
    </button>
  {/each}
</nav>

<style>
  .nav-scrim {
    position: fixed;
    inset: 0;
    z-index: 90;
    background: var(--scrim);
    opacity: 0;
    pointer-events: none;
    transition: opacity 0.18s ease;
  }
  .nav-scrim.open {
    opacity: 1;
    pointer-events: auto;
  }

  /* Narrow: a fixed drawer. Wide: a sticky column that takes layout space, so main
     reflows beside it, and collapses to nothing when toggled off. */
  .nav-rail {
    position: fixed;
    top: 0;
    left: 0;
    bottom: 0;
    z-index: 100;
    width: 240px;
    max-width: 82vw;
    display: flex;
    flex-direction: column;
    gap: 1px;
    padding: 0.6rem 0.5rem;
    background: var(--surface-2);
    border-right: 1px solid var(--border);
    overflow-y: auto;
    transform: translateX(-100%);
    transition: transform 0.2s ease;
  }
  .nav-rail.open {
    transform: translateX(0);
    box-shadow: var(--elevation-3-shadow);
  }
  .nav-rail.wide {
    position: sticky;
    top: 0;
    align-self: flex-start;
    flex: none;
    height: calc(100dvh - var(--topbar-h, 3.5rem));
    transform: none;
    box-shadow: none;
  }
  .nav-rail.wide.collapsed {
    display: none;
  }

  .rail-heading {
    margin: 0.9rem 0.5rem 0.25rem;
    font-size: 0.72rem;
    font-weight: 600;
    letter-spacing: 0.02em;
    color: var(--muted);
  }
  .spacer {
    flex: 1;
    min-height: 0.75rem;
  }
  .nested {
    display: flex;
    flex-direction: column;
    gap: 1px;
    margin: 1px 0 4px 1.15rem;
    padding-left: 0.4rem;
    border-left: 1px solid var(--border);
  }

  .rail-item {
    display: flex;
    align-items: center;
    gap: 0.55rem;
    width: 100%;
    height: 1.75rem;
    padding: 0 0.5rem;
    border: 0;
    border-radius: 6px;
    background: none;
    color: var(--text);
    font: inherit;
    font-size: 0.8125rem;
    font-weight: 500;
    text-align: left;
    cursor: pointer;
  }
  .rail-item :global(svg) {
    color: var(--muted);
    flex: none;
  }
  .rail-item:hover {
    background: var(--state-hover);
  }
  .rail-item:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: -2px;
  }
  .rail-item.active {
    background: var(--accent-soft);
    color: var(--text);
    font-weight: 600;
  }
  .rail-item.active :global(svg) {
    color: var(--accent);
  }
  .rail-item.sub {
    height: 1.6rem;
    color: var(--muted);
  }
  .rail-item.sub.active {
    color: var(--text);
  }
  .search {
    color: var(--muted);
    margin-bottom: 0.4rem;
    border: 1px solid var(--border);
    background: var(--card-bg);
  }
  .search span {
    flex: 1;
  }
  .search kbd {
    font: inherit;
    font-size: 0.7rem;
    color: var(--muted);
  }

  .project-row {
    position: relative;
  }
  .rail-item.folder {
    color: var(--muted);
    font-weight: 600;
  }
  .rail-item.folder .label {
    flex: 1;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .folder-count {
    font-size: 0.72rem;
    font-weight: 500;
  }
  .in-folder {
    display: flex;
    flex-direction: column;
    gap: 1px;
    padding-left: 0.6rem;
  }
  .project-row .project {
    padding-right: 1.6rem;
  }
  .rail-heading-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-right: 0.2rem;
  }
  .row-actions {
    position: absolute;
    right: 0.2rem;
    top: 50%;
    transform: translateY(-50%);
    display: flex;
    gap: 1px;
  }
  .project-row:has(.row-actions) .project {
    padding-right: 3.3rem;
  }
  :global(.fold) {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 1.3rem;
    height: 1.3rem;
    padding: 0;
    border: 0;
    border-radius: 4px;
    background: none;
    color: var(--muted);
    cursor: pointer;
  }
  :global(.fold:hover) {
    background: var(--state-hover);
  }
  :global(.fold:focus-visible) {
    outline: 2px solid var(--accent);
  }
  .rail-filter {
    margin: 0 0 0.25rem;
    height: 1.75rem;
    padding: 0 0.5rem;
    border: 1px solid var(--border);
    border-radius: 6px;
    background: var(--card-bg);
    color: var(--text);
    font: inherit;
    font-size: 0.8125rem;
  }
  .rail-filter:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: -1px;
  }
  .rail-none {
    margin: 0.25rem 0.5rem;
    font-size: 0.78rem;
    color: var(--muted);
  }
  .project .label {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  .project.current {
    font-weight: 600;
  }
  .tile {
    flex: none;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 1.1rem;
    height: 1.1rem;
    border-radius: 4px;
    background: var(--muted);
    color: var(--card-bg);
    font-size: 0.68rem;
    font-weight: 700;
    overflow: hidden;
  }
  .tile img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
</style>
