<script lang="ts">
  // Board switcher in the top bar (M3 V7): select the active board, and
  // create / rename / delete boards. Selecting a board reloads the board view
  // for it (board.svelte.ts owns the state + server calls).
  import { Plus, MoreHorizontal, Pencil, Trash2, ExternalLink, NotebookText, Columns3 } from "lucide-svelte";
  import ColumnEditor from "./ColumnEditor.svelte";
  import {
    addBoard,
    boardStore,
    editBoard,
    removeBoard,
    setActiveBoard,
    activeBoard,
  } from "../board.svelte";
  import { DropdownMenu, Select, TextInput } from "./ui";
  import type { MenuItem, SelectOption } from "./ui";
  import { BOARD_LIFECYCLES, type BoardLifecycle, type BoardTemplate } from "../api";
  import { workspaceStore } from "../workspaces.svelte";

  import type { Board, Role } from "../api";

  type Mode = "idle" | "creating" | "renaming" | "confirmDelete";
  let mode = $state<Mode>("idle");
  let name = $state("");
  // The Workspace picker (M9 V70, KAN-1059): "" means no workspace (personal board). Only
  // workspaces the caller belongs to are offered — the API 403s on any other workspace_id,
  // so restricting the options here means that 403 can never actually happen.
  let workspaceId = $state("");
  // The project's lifecycle state (PAN-257).
  let lifecycle = $state<BoardLifecycle>("active");
  // Definition of Done (PAN-269): one item per line, plus the strict gate.
  let dodText = $state("");
  let dodStrict = $state(false);
  // Links to the project in Cuttlefish and Kaya (PAN-264); empty clears.
  let cuttlefishUrl = $state("");
  let kayaUrl = $state("");
  // The sidebar folder the project is filed under (PAN-299); empty = none.
  let folder = $state("");
  const lifecycleOptions: SelectOption[] = BOARD_LIFECYCLES.map((v) => ({
    value: v,
    label: v[0].toUpperCase() + v.slice(1),
  }));
  // The columns a new board starts with (PAN-255); only offered when creating.
  let template = $state<BoardTemplate>("default");
  const templateOptions: SelectOption[] = [
    { value: "default", label: "Todo / In Progress / Done" },
    { value: "scrum", label: "Scrum: Backlog … In Review … Done" },
    { value: "agentic", label: "Agentic: Ready … Verification … Done" },
  ];
  let busy = $state(false);

  const workspaceOptions = $derived<SelectOption[]>([
    { value: "", label: "No workspace" },
    ...workspaceStore.workspaces.map((t) => ({ value: String(t.id), label: t.name })),
  ]);

  // A board the caller doesn't own is "shared" — surface the role (KAN-15).
  // The option label carries the role in text and the active board also gets a
  // styled pill next to the select.
  const sharedRole = (b: Board): Role | null =>
    b.role && b.role !== "owner" ? b.role : null;

  const boardOptions = $derived(
    boardStore.boards.map((b) => ({
      value: String(b.id),
      label: `${b.name}${sharedRole(b) ? ` (${sharedRole(b)})` : ""}`,
    })),
  );

  // Rename/Delete live in a "⋯" DropdownMenu — Bits UI handles outside-click,
  // Escape, and focus, so no manual document listeners are needed here.
  let editingColumns = $state(false);
  const boardMenuItems = $derived<MenuItem[]>([
    { label: "Rename board", icon: Pencil, onSelect: startRename },
    { label: "Edit columns", icon: Columns3, onSelect: () => (editingColumns = true) },
    {
      label: "Delete board",
      icon: Trash2,
      danger: true,
      onSelect: () => {
        mode = "confirmDelete";
      },
    },
  ]);

  function onSelect(value: string) {
    const id = Number(value);
    if (id && id !== boardStore.activeBoardId) setActiveBoard(id);
  }

  function startCreate() {
    name = "";
    workspaceId = "";
    lifecycle = "active";
    template = "default";
    mode = "creating";
  }
  function startRename() {
    const b = activeBoard();
    name = b?.name ?? "";
    workspaceId = b?.workspace_id != null ? String(b.workspace_id) : "";
    lifecycle = b?.lifecycle ?? "active";
    dodText = (b?.definition_of_done ?? []).map((i) => i.text).join("\n");
    dodStrict = b?.dod_strict ?? false;
    cuttlefishUrl = b?.cuttlefish_url ?? "";
    kayaUrl = b?.kaya_url ?? "";
    folder = b?.folder ?? "";
    mode = "renaming";
  }
  function cancel() {
    mode = "idle";
    name = "";
    workspaceId = "";
  }

  async function submit() {
    const trimmed = name.trim();
    if (busy) return;
    if (mode === "creating") {
      if (!trimmed) return;
      busy = true;
      try {
        await addBoard(trimmed, workspaceId ? Number(workspaceId) : null, lifecycle, template);
        cancel();
      } finally {
        busy = false;
      }
    } else if (mode === "renaming") {
      const b = activeBoard();
      if (!b || !trimmed) return;
      busy = true;
      try {
        // Keep an item's id when its text is unchanged, so cards' checks survive an edit.
        const existing = b.definition_of_done ?? [];
        const items = dodText
          .split("\n")
          .map((t) => t.trim())
          .filter(Boolean)
          .map((text) => {
            const hit = existing.find((i) => i.text === text);
            return hit ? { id: hit.id, text } : { text };
          });
        await editBoard(b.id, trimmed, workspaceId ? Number(workspaceId) : null, lifecycle, {
          items,
          strict: dodStrict,
        }, { cuttlefish: cuttlefishUrl, kaya: kayaUrl }, folder);
        cancel();
      } finally {
        busy = false;
      }
    }
  }

  async function confirmDelete() {
    const b = activeBoard();
    if (!b || busy) return;
    busy = true;
    try {
      await removeBoard(b.id);
      mode = "idle";
    } finally {
      busy = false;
    }
  }
</script>

<div class="board-switcher">
  {#if mode === "creating" || mode === "renaming"}
    <form
      onsubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <TextInput
        placeholder={mode === "creating" ? "Board name (required)" : "Rename board"}
        bind:value={name}
        aria-label="Board name"
      />
      <div class="board-workspace-select">
        <Select
          aria-label="Workspace"
          bind:value={workspaceId}
          options={workspaceOptions}
          placeholder="No workspace"
        />
      </div>
      <div class="board-workspace-select">
        <Select aria-label="Lifecycle" bind:value={lifecycle} options={lifecycleOptions} />
      </div>
      {#if mode === "creating"}
        <div class="board-workspace-select">
          <Select aria-label="Board template" bind:value={template} options={templateOptions} />
        </div>
      {/if}
      {#if mode === "renaming"}
        <textarea
          class="dod-edit"
          rows="3"
          bind:value={dodText}
          placeholder="Definition of done — one item per line"
          aria-label="Definition of done"
        ></textarea>
        <label class="dod-strict">
          <input type="checkbox" bind:checked={dodStrict} /> Block moving to Done until checked
        </label>
        <TextInput placeholder="Sidebar folder (optional)" bind:value={folder} aria-label="Folder" />
        <TextInput
          type="url"
          placeholder="Cuttlefish project URL"
          bind:value={cuttlefishUrl}
          aria-label="Cuttlefish project URL"
        />
        <TextInput
          type="url"
          placeholder="Kaya workspace URL"
          bind:value={kayaUrl}
          aria-label="Kaya workspace URL"
        />
      {/if}
      <button type="submit" class="primary" disabled={!name.trim() || busy}>
        {mode === "creating" ? "Create" : "Save"}
      </button>
      <button type="button" class="link" onclick={cancel}>Cancel</button>
    </form>
  {:else if mode === "confirmDelete"}
    <span class="confirm-msg">Delete “{activeBoard()?.name}” and all its cards?</span>
    <button class="danger" onclick={confirmDelete} disabled={busy}>Delete</button>
    <button class="link" onclick={() => (mode = "idle")}>Cancel</button>
  {:else}
    <div class="board-select">
      <Select
        aria-label="Switch board"
        value={String(boardStore.activeBoardId ?? "")}
        options={boardOptions}
        onValueChange={onSelect}
      />
    </div>
    {#if activeBoard() && sharedRole(activeBoard()!)}
      <span
        class="role-badge"
        title="Shared board — you are a {sharedRole(activeBoard()!)}"
      >
        {sharedRole(activeBoard()!)}
      </span>
    {/if}
    <button class="icon-btn" title="New board" aria-label="New board" onclick={startCreate}>
      <Plus size={16} />
    </button>
    {#if activeBoard()?.cuttlefish_url}
      <a
        class="icon-btn"
        href={activeBoard()?.cuttlefish_url}
        target="_blank"
        rel="noopener noreferrer"
        title="Open in Cuttlefish"
        aria-label="Open in Cuttlefish"
      >
        <ExternalLink size={16} />
      </a>
    {/if}
    {#if activeBoard()?.kaya_url}
      <a
        class="icon-btn"
        href={activeBoard()?.kaya_url}
        target="_blank"
        rel="noopener noreferrer"
        title="Open in Kaya"
        aria-label="Open in Kaya"
      >
        <NotebookText size={16} />
      </a>
    {/if}
    {#if activeBoard()}
      <DropdownMenu
        items={boardMenuItems}
        triggerClass="icon-btn"
        triggerLabel="Board actions"
      >
        {#snippet trigger()}
          <MoreHorizontal size={16} />
        {/snippet}
      </DropdownMenu>
    {/if}
  {/if}
</div>

{#if editingColumns}
  <ColumnEditor onclose={() => (editingColumns = false)} />
{/if}

<style>
  /* Constrain the board Select trigger (which is width:100%) in the top bar. */
  .board-select {
    width: 12rem;
    max-width: 12rem;
  }
  /* The Workspace picker (M9 V70) in the create/rename form — same constrained width
     as the board switcher's own select, so it doesn't stretch the top bar. */
  .board-workspace-select {
    width: 10rem;
    max-width: 10rem;
  }
  /* Role pill for a shared board (KAN-15): you're a member, not the owner. */
  .role-badge {
    display: inline-flex;
    align-items: center;
    padding: 0.1rem 0.45rem;
    border-radius: var(--shape-full);
    font-size: var(--type-label-small-size);
    line-height: var(--type-label-small-line-height);
    font-weight: 600;
    text-transform: capitalize;
    letter-spacing: 0.01em;
    color: var(--agent);
    background: var(--agent-soft);
    white-space: nowrap;
  }
</style>
