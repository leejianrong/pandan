<script lang="ts">
  // The board dialogs (M3 V7, PAN-301 follow-up): create / edit / delete a board and edit its
  // columns, as modals. The sidebar opens them through `boardUi` (board.svelte.ts), which is
  // why nothing here lives in the top bar any more.
  import ColumnEditor from "./ColumnEditor.svelte";
  import {
    addBoard,
    boardUi,
    editBoard,
    removeBoard,
    activeBoard,
  } from "../board.svelte";
  import { Select, TextInput } from "./ui";
  import type { SelectOption } from "./ui";
  import { BOARD_LIFECYCLES, type BoardLifecycle, type BoardTemplate } from "../api";
  import { workspaceStore } from "../workspaces.svelte";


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

  let editingColumns = $state(false);

  // The sidebar asks for a dialog by setting boardUi.request; take it once.
  $effect(() => {
    const req = boardUi.request;
    if (!req) return;
    boardUi.request = null;
    if (req === "create") startCreate();
    else if (req === "rename") startRename();
    else if (req === "delete") mode = "confirmDelete";
    else if (req === "columns") editingColumns = true;
  });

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

  function onKeydown(e: KeyboardEvent) {
    if (e.key === "Escape" && mode !== "idle") cancel();
  }
</script>

<svelte:window onkeydown={onKeydown} />

{#if mode !== "idle"}
  <div class="modal-backdrop" role="presentation" onmousedown={(e) => e.target === e.currentTarget && cancel()}>
    <div
      class="modal board-dialog"
      role="dialog"
      aria-modal="true"
      aria-label={mode === "creating" ? "New board" : mode === "renaming" ? "Edit board" : "Delete board"}
    >
      {#if mode === "creating" || mode === "renaming"}
        <header class="modal-head">
          <h3>{mode === "creating" ? "New board" : "Edit board"}</h3>
        </header>
        <form
          class="board-form"
          onsubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <TextInput
            placeholder={mode === "creating" ? "Board name (required)" : "Board name"}
            bind:value={name}
            aria-label="Board name"
          />
          <Select
            aria-label="Workspace"
            bind:value={workspaceId}
            options={workspaceOptions}
            placeholder="No workspace"
          />
          <Select aria-label="Lifecycle" bind:value={lifecycle} options={lifecycleOptions} />
          {#if mode === "creating"}
            <Select aria-label="Board template" bind:value={template} options={templateOptions} />
          {:else}
            <TextInput placeholder="Sidebar folder (optional)" bind:value={folder} aria-label="Folder" />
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
          <div class="board-form-actions">
            <button type="button" class="link" onclick={cancel}>Cancel</button>
            <button type="submit" class="primary" disabled={!name.trim() || busy}>
              {mode === "creating" ? "Create" : "Save"}
            </button>
          </div>
        </form>
      {:else}
        <header class="modal-head">
          <h3>Delete board</h3>
        </header>
        <div class="board-form">
          <p class="confirm-msg">Delete “{activeBoard()?.name}” and all its cards?</p>
          <div class="board-form-actions">
            <button class="link" onclick={() => (mode = "idle")}>Cancel</button>
            <button class="danger" onclick={confirmDelete} disabled={busy}>Delete</button>
          </div>
        </div>
      {/if}
    </div>
  </div>
{/if}

{#if editingColumns}
  <ColumnEditor onclose={() => (editingColumns = false)} />
{/if}

<style>
  .board-dialog {
    width: min(440px, 100%);
  }
  .board-dialog h3 {
    margin: 0;
    font-size: var(--type-title-medium-size);
  }
  .board-form {
    display: flex;
    flex-direction: column;
    gap: 0.6rem;
    padding: 1rem 1.15rem 1.15rem;
    overflow-y: auto;
  }
  .board-form-actions {
    display: flex;
    justify-content: flex-end;
    gap: 0.5rem;
    margin-top: 0.4rem;
  }
  .confirm-msg {
    margin: 0;
  }
</style>
