<script lang="ts">
  // The portfolio (PAN-260): one row per project, the ones that need you first,
  // filterable by lifecycle state. One request (GET /boards/summary) feeds every row;
  // clicking a row opens that board.
  import { onMount } from "svelte";
  import {
    BOARD_LIFECYCLES,
    labelColor,
    listBoardsSummary,
    type BoardLifecycle,
    type BoardSummary,
    type HealthThresholds,
  } from "../api";
  import { recentBoardIds, setActiveBoard } from "../board.svelte";
  import { ago, rankByAttention } from "../portfolio";
  import NeedsYou from "./NeedsYou.svelte";

  let { navigate }: { navigate: () => void } = $props();

  let rows = $state<BoardSummary[]>([]);
  let loading = $state(true);
  let error = $state<string | null>(null);
  // Archived projects are hidden until asked for.
  let shown = $state<Set<BoardLifecycle>>(new Set(BOARD_LIFECYCLES.filter((s) => s !== "archived")));

  // Health thresholds (PAN-261): the user's own, remembered in this browser and sent
  // with each read — the server judges, so the CLI/MCP will see the same signals.
  const DEFAULTS: HealthThresholds = { stale_days: 14, wip_limit: 5, blocked_days: 7, ci_days: 3 };
  const KEY = "pandan.portfolio.thresholds";
  function stored(): HealthThresholds {
    try {
      return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(KEY) ?? "{}") };
    } catch {
      return { ...DEFAULTS };
    }
  }
  let thresholds = $state<HealthThresholds>(stored());
  const FIELDS: { key: keyof HealthThresholds; label: string }[] = [
    { key: "stale_days", label: "Stale after (days)" },
    { key: "wip_limit", label: "WIP limit" },
    { key: "blocked_days", label: "Blocked too long (days)" },
    { key: "ci_days", label: "CI failure window (days)" },
  ];

  async function load() {
    try {
      rows = await listBoardsSummary(thresholds);
      error = null;
    } catch (e) {
      error = e instanceof Error ? e.message : "Failed to load";
    } finally {
      loading = false;
    }
  }
  onMount(load);

  function saveThreshold(key: keyof HealthThresholds, raw: string) {
    const n = Math.floor(Number(raw));
    if (!Number.isFinite(n) || n < 1) return;
    thresholds = { ...thresholds, [key]: n };
    localStorage.setItem(KEY, JSON.stringify(thresholds));
    load();
  }

  const visible = $derived(rankByAttention(rows.filter((r) => shown.has(r.lifecycle))));

  function toggle(state: BoardLifecycle) {
    const next = new Set(shown);
    if (next.has(state)) next.delete(state);
    else next.add(state);
    shown = next;
  }

  // The last few projects opened, newest first, that are still in the list.
  const recent = $derived(
    recentBoardIds()
      .map((id) => rows.find((r) => r.id === id))
      .filter((r): r is BoardSummary => r != null)
      .slice(0, 5),
  );

  function isUrl(s: string): boolean {
    return /^https?:\/\//.test(s);
  }

  async function open(id: number) {
    await setActiveBoard(id);
    navigate();
  }
</script>

<div class="page">
  <div class="page-head">
    <div>
      <h2>Home</h2>
      <p class="page-sub">Every project, the ones that need you first.</p>
    </div>
  </div>

  <NeedsYou embedded />

  {#if recent.length > 0}
    <section class="home-recent" aria-label="Recently visited">
      <h3 class="home-heading">Recently visited</h3>
      <div class="home-recent-row">
        {#each recent as b (b.id)}
          <button type="button" class="home-recent-tile" onclick={() => open(b.id)}>
            <span class="home-logo" style={b.background ? `background:${labelColor(b.background)};color:#fff` : ""}>
              {#if b.logo && isUrl(b.logo)}<img src={b.logo} alt="" />{:else if b.logo}{b.logo}{:else}{b.name.charAt(0).toUpperCase()}{/if}
            </span>
            <span class="home-recent-name">{b.name}</span>
          </button>
        {/each}
      </div>
    </section>
  {/if}

  <div class="portfolio-filters" role="group" aria-label="Lifecycle filter">
    {#each BOARD_LIFECYCLES as state (state)}
      <label class="portfolio-filter">
        <input type="checkbox" checked={shown.has(state)} onchange={() => toggle(state)} />
        {state}
      </label>
    {/each}
  </div>

  <details class="portfolio-thresholds">
    <summary>Health thresholds</summary>
    {#each FIELDS as f (f.key)}
      <label>
        {f.label}
        <input
          type="number"
          min="1"
          value={thresholds[f.key]}
          onchange={(e) => saveThreshold(f.key, e.currentTarget.value)}
        />
      </label>
    {/each}
  </details>

  {#if loading}
    <p class="hint">Loading…</p>
  {:else if error}
    <p class="error" role="alert">{error}</p>
  {:else if visible.length === 0}
    <p class="hint">No projects in these states.</p>
  {:else}
    <ul class="portfolio-list">
      {#each visible as b (b.id)}
        <li class="portfolio-item">
          <button type="button" class="portfolio-row card" data-board-id={b.id} onclick={() => open(b.id)}>
            <span class="portfolio-name">
              <span class="home-logo" aria-hidden="true" style={b.background ? `background:${labelColor(b.background)};color:#fff` : ""}>
                {#if b.logo && isUrl(b.logo)}<img src={b.logo} alt="" />{:else if b.logo}{b.logo}{:else}{b.name.charAt(0).toUpperCase()}{/if}
              </span>
              <strong>{b.name}</strong>
              <span class="portfolio-key">{b.key}</span>
              {#if b.lifecycle !== "active"}<span class="portfolio-life">{b.lifecycle}</span>{/if}
            </span>
            <span class="portfolio-flags">
              {#if b.overdue_decisions}<span class="portfolio-flag danger">{b.overdue_decisions} overdue</span>{/if}
              {#if b.needs_human}<span class="portfolio-flag warn">{b.needs_human} needs you</span>{/if}
              {#if b.blocked}<span class="portfolio-flag">{b.blocked} blocked</span>{/if}
              {#each b.signals as sig (sig.code)}
                <span class="portfolio-flag signal" data-signal={sig.code} title={sig.reason}>
                  {sig.reason}
                </span>
              {/each}
            </span>
            <span class="portfolio-counts" title="to do / in progress / done">
              {b.counts.todo ?? 0} · {b.counts.in_progress ?? 0} · {b.counts.done ?? 0}
            </span>
            <span class="portfolio-meta">
              {b.current_cycle ? b.current_cycle.name : "no sprint"} · {ago(b.last_activity_at)}
            </span>
          </button>
          {#if b.cuttlefish_url || b.kaya_url}
            <span class="portfolio-links">
              {#if b.cuttlefish_url}
                <a href={b.cuttlefish_url} target="_blank" rel="noopener noreferrer" title="Open in Cuttlefish">Cuttlefish</a>
              {/if}
              {#if b.kaya_url}
                <a href={b.kaya_url} target="_blank" rel="noopener noreferrer" title="Open in Kaya">Kaya</a>
              {/if}
            </span>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
</div>

<style>
  .home-heading {
    margin: 0 0 0.5rem;
    font-size: 0.8rem;
    font-weight: 600;
    color: var(--muted);
  }
  .home-recent {
    margin-bottom: 1.25rem;
  }
  .home-recent-row {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(9.5rem, 1fr));
    gap: 0.6rem;
  }
  .home-recent-tile {
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 0.6rem;
    padding: 0.75rem;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--card-bg);
    color: var(--text);
    font: inherit;
    font-weight: 600;
    text-align: left;
    cursor: pointer;
  }
  .home-recent-tile:hover {
    background: var(--state-hover);
  }
  .home-recent-name {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    max-width: 100%;
  }
  .home-logo {
    flex: none;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 1.5rem;
    height: 1.5rem;
    border-radius: 6px;
    background: var(--muted);
    color: var(--card-bg);
    font-size: 0.85rem;
    font-weight: 700;
    overflow: hidden;
  }
  .home-logo img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }
</style>
