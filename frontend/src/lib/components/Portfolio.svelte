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

  function greeting(): string {
    const h = new Date().getHours();
    return h < 5 ? "Working late" : h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
  }
  const needCount = $derived(rows.filter((r) => r.needs_human > 0 || r.overdue_decisions > 0).length);

  // Done share of a project's cards, for the thin progress bar on its row.
  function donePct(b: BoardSummary): number {
    const total = Object.values(b.counts).reduce((a, n) => a + n, 0);
    return total === 0 ? 0 : Math.round(((b.counts.done ?? 0) / total) * 100);
  }

  async function open(id: number) {
    await setActiveBoard(id);
    navigate();
  }
</script>

<div class="page home">
  <header class="home-head">
    <h2 class="home-eyebrow">Home</h2>
    <p class="home-greeting">{greeting()}</p>
    {#if !loading && !error}
      <p class="home-summary">
        {rows.length} {rows.length === 1 ? "project" : "projects"}{#if needCount > 0}
          · <strong>{needCount} {needCount === 1 ? "needs" : "need"} you</strong>{:else}
          · nothing is waiting on you{/if}
      </p>
    {/if}
  </header>

  <NeedsYou embedded />

  {#if recent.length > 0}
    <section class="home-recent" aria-label="Recently visited">
      <h3 class="home-heading">Recently visited</h3>
      <div class="home-recent-row">
        {#each recent as b (b.id)}
          <button type="button" class="home-recent-tile" onclick={() => open(b.id)}>
            <span
              class="home-cover"
              aria-hidden="true"
              style={b.background ? `--cover:${labelColor(b.background)}` : ""}
            ></span>
            <span class="home-logo lg" style={b.background ? `background:${labelColor(b.background)};color:#fff` : ""}>
              {#if b.logo && isUrl(b.logo)}<img src={b.logo} alt="" />{:else if b.logo}{b.logo}{:else}{b.name.charAt(0).toUpperCase()}{/if}
            </span>
            <span class="home-recent-name">{b.name}</span>
            <span class="home-recent-meta">{ago(b.last_activity_at)}</span>
          </button>
        {/each}
      </div>
    </section>
  {/if}

  <h3 class="home-heading all">All projects</h3>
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
            <span class="portfolio-progress" title="{b.counts.todo ?? 0} to do · {b.counts.in_progress ?? 0} in progress · {b.counts.done ?? 0} done">
              <span class="bar"><span class="fill" style="width:{donePct(b)}%"></span></span>
              <span class="portfolio-counts">{donePct(b)}%</span>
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
  .home {
    max-width: 56rem;
    margin: 0 auto;
    padding-top: 1.5rem;
  }
  .home-head {
    margin-bottom: 1.75rem;
  }
  .home-eyebrow {
    margin: 0;
    font-size: 0.75rem;
    font-weight: 600;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--muted);
  }
  .home-greeting {
    margin: 0.2rem 0 0;
    font-size: 2rem;
    line-height: 2.4rem;
    font-weight: 650;
    letter-spacing: -0.02em;
  }
  .home-summary {
    margin: 0.25rem 0 0;
    color: var(--muted);
  }
  .home-summary strong {
    color: var(--text);
    font-weight: 600;
  }
  .home-heading {
    margin: 0 0 0.6rem;
    font-size: 0.8125rem;
    font-weight: 600;
    color: var(--muted);
  }
  .home-heading.all {
    margin-top: 1.75rem;
  }
  .home-recent {
    margin-bottom: 1.25rem;
  }
  .home-recent-row {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(11rem, 1fr));
    gap: 0.75rem;
  }
  .home-recent-tile {
    position: relative;
    display: flex;
    flex-direction: column;
    align-items: flex-start;
    gap: 0.15rem;
    padding: 0 0.85rem 0.8rem;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--card-bg);
    color: var(--text);
    font: inherit;
    text-align: left;
    cursor: pointer;
    overflow: hidden;
    transition: border-color 0.12s ease, background 0.12s ease;
  }
  .home-recent-tile:hover {
    border-color: color-mix(in srgb, var(--text) 22%, var(--border));
  }
  .home-recent-tile:focus-visible {
    outline: 2px solid var(--accent);
    outline-offset: 2px;
  }
  .home-cover {
    align-self: stretch;
    height: 3.25rem;
    margin: 0 -0.85rem 0;
    background: color-mix(in srgb, var(--cover, var(--accent)) 28%, var(--card-bg));
  }
  .home-recent-tile .home-logo {
    margin-top: -1rem;
    margin-bottom: 0.4rem;
    border: 2px solid var(--card-bg);
  }
  .home-recent-name {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    max-width: 100%;
    font-weight: 600;
  }
  .home-recent-meta {
    font-size: 0.75rem;
    color: var(--muted);
  }
  .home-logo {
    flex: none;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    width: 1.6rem;
    height: 1.6rem;
    border-radius: 6px;
    background: var(--muted);
    color: var(--card-bg);
    font-size: 0.85rem;
    font-weight: 700;
    overflow: hidden;
  }
  .home-logo.lg {
    width: 2rem;
    height: 2rem;
    border-radius: 8px;
    font-size: 1rem;
  }
  .home-logo img {
    width: 100%;
    height: 100%;
    object-fit: cover;
  }

  /* The project list: quiet rows, a thin progress bar, pills only when something is up. */
  .portfolio-list {
    gap: 0.35rem;
  }
  .portfolio-row {
    grid-template-columns: minmax(10rem, 2fr) 3fr minmax(6rem, 1fr) minmax(9rem, 1.2fr);
    padding: 0.6rem 0.85rem;
    border-radius: 10px;
    box-shadow: none;
    transition: border-color 0.12s ease, background 0.12s ease;
  }
  .portfolio-row:hover {
    border-color: color-mix(in srgb, var(--text) 22%, var(--border));
  }
  .portfolio-name {
    display: flex;
    align-items: center;
    gap: 0.55rem;
    min-width: 0;
  }
  .portfolio-flag {
    border: 0;
    background: var(--surface-2);
    color: var(--muted);
  }
  .portfolio-flag.warn {
    background: var(--warning-soft);
    color: var(--warning);
  }
  .portfolio-flag.danger {
    background: var(--danger-soft);
    color: var(--danger);
  }
  .portfolio-progress {
    display: flex;
    align-items: center;
    gap: 0.5rem;
  }
  .bar {
    flex: 1;
    height: 4px;
    border-radius: 2px;
    background: var(--surface-2);
    overflow: hidden;
  }
  .fill {
    display: block;
    height: 100%;
    background: var(--accent);
  }
  .portfolio-meta {
    text-align: right;
  }
  .portfolio-filters {
    gap: 0.4rem;
    margin: 0 0 0.75rem;
  }
  .portfolio-filter {
    padding: 0.15rem 0.6rem;
    border: 1px solid var(--border);
    border-radius: 999px;
    font-size: 0.8125rem;
    color: var(--muted);
  }
  .portfolio-filter:has(input:checked) {
    background: var(--accent-soft);
    color: var(--text);
  }
  @media (max-width: 720px) {
    .home {
      padding-top: 0.5rem;
    }
    .home-greeting {
      font-size: 1.6rem;
    }
    .portfolio-row {
      grid-template-columns: 1fr;
    }
    .portfolio-meta {
      text-align: left;
    }
  }
</style>
