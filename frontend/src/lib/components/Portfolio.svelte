<script lang="ts">
  // The portfolio (PAN-260): one row per project, the ones that need you first,
  // filterable by lifecycle state. One request (GET /boards/summary) feeds every row;
  // clicking a row opens that board.
  import { onMount } from "svelte";
  import { BOARD_LIFECYCLES, listBoardsSummary, type BoardLifecycle, type BoardSummary } from "../api";
  import { setActiveBoard } from "../board.svelte";
  import { ago, rankByAttention } from "../portfolio";

  let { navigate }: { navigate: () => void } = $props();

  let rows = $state<BoardSummary[]>([]);
  let loading = $state(true);
  let error = $state<string | null>(null);
  // Archived projects are hidden until asked for.
  let shown = $state<Set<BoardLifecycle>>(new Set(BOARD_LIFECYCLES.filter((s) => s !== "archived")));

  onMount(async () => {
    try {
      rows = await listBoardsSummary();
    } catch (e) {
      error = e instanceof Error ? e.message : "Failed to load";
    } finally {
      loading = false;
    }
  });

  const visible = $derived(rankByAttention(rows.filter((r) => shown.has(r.lifecycle))));

  function toggle(state: BoardLifecycle) {
    const next = new Set(shown);
    if (next.has(state)) next.delete(state);
    else next.add(state);
    shown = next;
  }

  async function open(id: number) {
    await setActiveBoard(id);
    navigate();
  }
</script>

<div class="page">
  <div class="page-head">
    <div>
      <h2>Portfolio</h2>
      <p class="page-sub">Every project, the ones that need you first.</p>
    </div>
  </div>

  <div class="portfolio-filters" role="group" aria-label="Lifecycle filter">
    {#each BOARD_LIFECYCLES as state (state)}
      <label class="portfolio-filter">
        <input type="checkbox" checked={shown.has(state)} onchange={() => toggle(state)} />
        {state}
      </label>
    {/each}
  </div>

  {#if loading}
    <p class="hint">Loading…</p>
  {:else if error}
    <p class="error" role="alert">{error}</p>
  {:else if visible.length === 0}
    <p class="hint">No projects in these states.</p>
  {:else}
    <ul class="portfolio-list">
      {#each visible as b (b.id)}
        <li>
          <button type="button" class="portfolio-row card" data-board-id={b.id} onclick={() => open(b.id)}>
            <span class="portfolio-name">
              <strong>{b.name}</strong>
              <span class="portfolio-key">{b.key}</span>
              {#if b.lifecycle !== "active"}<span class="portfolio-life">{b.lifecycle}</span>{/if}
            </span>
            <span class="portfolio-flags">
              {#if b.overdue_decisions}<span class="portfolio-flag danger">{b.overdue_decisions} overdue</span>{/if}
              {#if b.needs_human}<span class="portfolio-flag warn">{b.needs_human} needs you</span>{/if}
              {#if b.blocked}<span class="portfolio-flag">{b.blocked} blocked</span>{/if}
            </span>
            <span class="portfolio-counts" title="to do / in progress / done">
              {b.counts.todo ?? 0} · {b.counts.in_progress ?? 0} · {b.counts.done ?? 0}
            </span>
            <span class="portfolio-meta">
              {b.current_cycle ? b.current_cycle.name : "no sprint"} · {ago(b.last_activity_at)}
            </span>
          </button>
        </li>
      {/each}
    </ul>
  {/if}
</div>
