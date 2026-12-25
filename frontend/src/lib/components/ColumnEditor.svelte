<script lang="ts">
  // Board columns editor (ADR 0029, PAN-254): add, rename, recolour, reorder, set the
  // category and WIP limit, and delete. Every change is its own API call followed by a
  // refetch, so the board behind the dialog is already updated (server state is
  // authoritative; no optimistic UI). Reorder is up/down buttons, which also work on a phone.
  import {
    LABEL_PALETTE,
    createColumn,
    deleteColumn,
    updateColumn,
    type BoardColumn,
    type BoardColumnPatch,
    type ColumnCategory,
  } from "../api";
  import { boardStore, columnStore, refetch, refetchColumns } from "../board.svelte";
  import Modal from "./Modal.svelte";

  let { onclose }: { onclose: () => void } = $props();

  const CATEGORIES: { value: ColumnCategory; label: string }[] = [
    { value: "todo", label: "Todo (not started)" },
    { value: "active", label: "Active (in progress)" },
    { value: "done", label: "Done" },
  ];

  let error = $state<string | null>(null);
  let busy = $state(false);
  let newName = $state("");
  let newCategory = $state<ColumnCategory>("active");
  // The column being deleted, and where its cards go.
  let deleting = $state<string | null>(null);
  let moveTo = $state("");

  const columns = $derived(columnStore.columns);
  const boardId = $derived(boardStore.activeBoardId);

  async function run(work: () => Promise<unknown>) {
    if (busy || boardId == null) return;
    busy = true;
    error = null;
    try {
      await work();
      await Promise.all([refetchColumns(), refetch()]);
    } catch (e) {
      error = e instanceof Error ? e.message : "That change was refused";
      await refetchColumns();
    } finally {
      busy = false;
    }
  }

  const patch = (key: string, body: BoardColumnPatch) =>
    run(() => updateColumn(boardId!, key, body));

  function onWip(c: BoardColumn, raw: string) {
    const n = raw.trim() === "" ? null : Number(raw);
    if (n !== null && (!Number.isInteger(n) || n < 1)) {
      error = "A WIP limit is a whole number, 1 or more (leave empty for none)";
      return;
    }
    if (n !== c.wip_limit) patch(c.key, { wip_limit: n });
  }

  function onRename(c: BoardColumn, value: string) {
    const name = value.trim();
    if (name && name !== c.name) patch(c.key, { name });
  }

  async function add() {
    const name = newName.trim();
    if (!name) return;
    await run(() => createColumn(boardId!, { name, category: newCategory }));
    if (!error) newName = "";
  }

  function askDelete(c: BoardColumn) {
    error = null;
    if (c.card_count === 0) {
      run(() => deleteColumn(boardId!, c.key));
      return;
    }
    deleting = c.key;
    moveTo = columns.find((o) => o.key !== c.key)?.key ?? "";
  }

  async function confirmDelete() {
    const key = deleting;
    if (!key || !moveTo) return;
    await run(() => deleteColumn(boardId!, key, moveTo));
    if (!error) deleting = null;
  }
</script>

<Modal label="Board columns" {onclose}>
  <div class="col-editor">
    <h2>Columns</h2>
    <p class="hint">
      The category is what metrics, blockers and the Definition of Done read; the name is
      yours. 2 to 12 columns, with at least one Todo and one Done.
    </p>
    {#if error}<div class="banner error" role="alert"><span>{error}</span></div>{/if}

    <ul class="col-list">
      {#each columns as c, i (c.key)}
        <li class="col-row" data-column-key={c.key}>
          <input
            class="ui-input"
            aria-label="Name of {c.name}"
            value={c.name}
            maxlength="64"
            onchange={(e) => onRename(c, e.currentTarget.value)}
          />
          <select
            class="ui-input"
            aria-label="Category of {c.name}"
            value={c.category}
            onchange={(e) => patch(c.key, { category: e.currentTarget.value as ColumnCategory })}
          >
            {#each CATEGORIES as o (o.value)}<option value={o.value}>{o.label}</option>{/each}
          </select>
          <select
            class="ui-input"
            aria-label="Colour of {c.name}"
            value={c.color ?? ""}
            onchange={(e) => patch(c.key, { color: e.currentTarget.value || null })}
          >
            <option value="">No colour</option>
            {#each LABEL_PALETTE as token (token)}<option value={token}>{token}</option>{/each}
          </select>
          <input
            class="ui-input col-wip"
            aria-label="WIP limit of {c.name}"
            placeholder="WIP"
            inputmode="numeric"
            value={c.wip_limit ?? ""}
            onchange={(e) => onWip(c, e.currentTarget.value)}
          />
          <label class="col-strict" title="Refuse moves past the limit instead of warning">
            <input
              type="checkbox"
              checked={c.wip_strict}
              disabled={c.wip_limit == null}
              onchange={(e) => patch(c.key, { wip_strict: e.currentTarget.checked })}
            /> strict
          </label>
          <span class="col-count">{c.card_count} cards</span>
          <button
            type="button"
            class="icon-btn"
            aria-label="Move {c.name} up"
            disabled={busy || i === 0}
            onclick={() => patch(c.key, { position: i - 1 })}>↑</button
          >
          <button
            type="button"
            class="icon-btn"
            aria-label="Move {c.name} down"
            disabled={busy || i === columns.length - 1}
            onclick={() => patch(c.key, { position: i + 1 })}>↓</button
          >
          <button
            type="button"
            class="danger"
            aria-label="Delete {c.name}"
            disabled={busy}
            onclick={() => askDelete(c)}>Delete</button
          >
          {#if deleting === c.key}
            <div class="col-delete">
              Move its {c.card_count} cards to
              <select class="ui-input" aria-label="Move cards to" bind:value={moveTo}>
                {#each columns.filter((o) => o.key !== c.key) as o (o.key)}
                  <option value={o.key}>{o.name}</option>
                {/each}
              </select>
              <button type="button" class="danger" disabled={busy} onclick={confirmDelete}>
                Delete column
              </button>
              <button type="button" class="link" onclick={() => (deleting = null)}>Cancel</button>
            </div>
          {/if}
        </li>
      {/each}
    </ul>

    <form
      class="col-add"
      onsubmit={(e) => {
        e.preventDefault();
        add();
      }}
    >
      <input
        class="ui-input"
        aria-label="New column name"
        placeholder="New column name"
        maxlength="64"
        bind:value={newName}
      />
      <select class="ui-input" aria-label="New column category" bind:value={newCategory}>
        {#each CATEGORIES as o (o.value)}<option value={o.value}>{o.label}</option>{/each}
      </select>
      <button type="submit" class="primary" disabled={busy || !newName.trim()}>Add column</button>
    </form>
    <div class="col-actions"><button type="button" class="link" onclick={onclose}>Done</button></div>
  </div>
</Modal>

<style>
  .col-editor {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    padding: 1rem;
    min-width: min(46rem, 92vw);
  }
  .col-list {
    list-style: none;
    margin: 0;
    padding: 0;
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
  }
  .col-row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.4rem;
  }
  .col-row > input[aria-label^="Name"] {
    flex: 1 1 10rem;
  }
  .col-wip {
    width: 4.5rem;
  }
  .col-count {
    font-size: var(--type-label-small-size);
    color: var(--muted);
  }
  .col-delete {
    flex-basis: 100%;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.4rem;
  }
  .col-add {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem;
  }
  .col-add input {
    flex: 1 1 10rem;
  }
  .col-actions {
    display: flex;
    justify-content: flex-end;
  }
</style>
