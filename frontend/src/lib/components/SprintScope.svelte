<script lang="ts">
  // Sprint selector + Done-hide control above the board (PAN-235/236). Renders
  // nothing for a board that has no sprints and nothing hidden, so a board that
  // never opted into sprints looks exactly as it did before.
  import {
    activeBoard,
    closeCycle,
    hiddenDoneCount,
    setSprintSelection,
    sprintStore,
  } from "../board.svelte";
  import { activeCycle, pastDueCycles, type SprintSelection } from "../sprintScope";
  import { Select } from "./ui";
  import SprintStartModal from "./SprintStartModal.svelte";

  let starting = $state(false);
  // Creating cycles needs editor+; a viewer would only meet a 403.
  const canStart = $derived(activeBoard()?.role !== "viewer");

  const hasSprints = $derived(sprintStore.cycles.length > 0);
  const hidden = $derived(hiddenDoneCount());
  const active = $derived(activeCycle(sprintStore.cycles, Date.now()));

  // PAN-239: a sprint past its end that nobody has closed. Closing is a deliberate click.
  const pastDue = $derived(pastDueCycles(sprintStore.cycles, Date.now())[0] ?? null);
  const nextOpen = $derived(
    sprintStore.cycles
      .filter((c) => !c.closed_at && c.id !== pastDue?.id)
      .sort((a, b) => (a.starts_on ?? "").localeCompare(b.starts_on ?? ""))[0] ?? null,
  );
  let closing = $state(false);
  let closeError = $state("");
  async function closePastDue() {
    if (!pastDue || closing) return;
    closing = true;
    closeError = "";
    try {
      await closeCycle(pastDue.id, nextOpen?.id ?? null);
    } catch (e) {
      closeError = e instanceof Error ? e.message : "Could not close the sprint";
    } finally {
      closing = false;
    }
  }

  const options = $derived([
    { value: "active", label: active ? `Current sprint · ${active.name}` : "Current sprint" },
    { value: "all", label: "All cards" },
    ...[...sprintStore.cycles]
      .sort((a, b) => (b.starts_on ?? "").localeCompare(a.starts_on ?? ""))
      .map((c) => ({
        value: String(c.id),
        label: c.closed_at ? `${c.name} (closed)` : c.name,
      })),
  ]);

  function onSelect(raw: string) {
    const selection: SprintSelection =
      raw === "active" || raw === "all" ? raw : Number(raw);
    setSprintSelection(selection);
  }
</script>

{#if hasSprints || hidden > 0 || sprintStore.showAllDone || canStart}
  <div class="sprint-scope">
    {#if hasSprints}
      <label class="sprint-select">
        <span>Sprint</span>
        <Select
          class="compact"
          aria-label="Sprint"
          value={String(sprintStore.selection)}
          {options}
          onValueChange={onSelect}
        />
      </label>
    {/if}
    {#if !hasSprints && canStart}
      <button type="button" class="chip-btn start-sprints" onclick={() => (starting = true)}>
        Start sprints
      </button>
    {/if}
    {#if hidden > 0 || sprintStore.showAllDone}
      <button
        type="button"
        class="chip-btn done-hide-toggle"
        onclick={() => (sprintStore.showAllDone = !sprintStore.showAllDone)}
      >
        {sprintStore.showAllDone
          ? "Hide old done cards"
          : `${hidden} older done ${hidden === 1 ? "card" : "cards"} hidden · Show all`}
      </button>
    {/if}
  </div>
{/if}

{#if pastDue && canStart}
  <div class="past-due" role="status">
    <span>
      <strong>{pastDue.name}</strong> ended {pastDue.ends_on?.slice(0, 10)} and is still open.
    </span>
    <button type="button" class="chip-btn" disabled={closing} onclick={closePastDue}>
      Close and move unfinished cards to {nextOpen ? nextOpen.name : "the backlog"}
    </button>
    {#if closeError}<span class="error">{closeError}</span>{/if}
  </div>
{/if}

{#if starting}
  <SprintStartModal onclose={() => (starting = false)} />
{/if}

<style>
  .sprint-scope {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 0.75rem;
    margin: 0 0 0.75rem;
  }
  .past-due {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.75rem;
    margin: 0 0 0.75rem;
    padding: 0.5rem 0.75rem;
    border: 1px solid var(--border, currentColor);
    border-radius: 6px;
    font-size: 0.85rem;
  }
  .sprint-select {
    display: inline-flex;
    align-items: center;
    gap: 0.5rem;
    font-size: 0.85rem;
  }
</style>
