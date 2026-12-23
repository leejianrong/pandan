<script lang="ts">
  // The cross-board "needs you" list (PAN-259): every card flagged for a human on any
  // board you can read, most urgent first. Answering a decision (or clearing a plain
  // flag) goes through the same resolve endpoint as the card modal, then re-reads the
  // list — server-authoritative, so an answered card simply disappears.
  import { onMount } from "svelte";
  import { Hand } from "lucide-svelte";
  import { listNeedsYou, resolveCard, type NeedsYouItem } from "../api";

  // `embedded` is the portfolio's own first section (PAN-263): same list, no page
  // chrome, and nothing at all when empty so a phone's first screen is the projects.
  let { embedded = false }: { embedded?: boolean } = $props();

  let items = $state<NeedsYouItem[]>([]);
  let loading = $state(true);
  let error = $state<string | null>(null);
  let busyId = $state<number | null>(null);

  async function load() {
    try {
      items = await listNeedsYou();
      error = null;
    } catch (e) {
      error = e instanceof Error ? e.message : "Failed to load";
    } finally {
      loading = false;
    }
  }
  onMount(load);

  async function answer(item: NeedsYouItem, option?: string) {
    if (busyId != null) return;
    busyId = item.card_id;
    try {
      await resolveCard(item.card_id, option ? { answer: option } : {});
      await load();
    } catch (e) {
      error = e instanceof Error ? e.message : "Could not answer";
    } finally {
      busyId = null;
    }
  }

  function age(seconds: number): string {
    if (seconds < 3600) return `${Math.max(1, Math.round(seconds / 60))}m`;
    if (seconds < 172800) return `${Math.round(seconds / 3600)}h`;
    return `${Math.round(seconds / 86400)}d`;
  }
</script>

<div class={embedded ? "needs-you-embedded" : "page"}>
  {#if embedded}
    {#if items.length > 0}<h3>Needs you</h3>{/if}
  {:else}
    <div class="page-head">
      <div>
        <h2>Needs you</h2>
        <p class="page-sub">Everything waiting on you, across every board, most urgent first.</p>
      </div>
    </div>
  {/if}

  {#if loading}
    {#if !embedded}<p class="hint">Loading…</p>{/if}
  {:else if error}
    <p class="error" role="alert">{error}</p>
  {:else if items.length === 0}
    {#if !embedded}<p class="hint">Nothing is waiting on you.</p>{/if}
  {:else}
    <ul class="needs-you-list">
      {#each items as item (item.card_id)}
        <li class="needs-you-row card" data-card-id={item.card_id}>
          <div class="needs-you-main">
            <span class="needs-you-board">{item.board_name}</span>
            <strong>{item.ref ?? item.ticket_number}</strong>
            <span>{item.title}</span>
            <span class="needs-you-age" title={item.flagged_at}>waiting {age(item.age_seconds)}</span>
            {#if item.overdue}<span class="needs-you-overdue">overdue</span>{/if}
          </div>
          {#if item.decision && item.decision.status === "pending"}
            <p class="handoff-q">{item.decision.question}</p>
            {#if item.decision.consequence}
              <p class="handoff-meta">If it waits: {item.decision.consequence}</p>
            {/if}
            <div class="handoff-options" role="group" aria-label="Answer {item.ticket_number}">
              {#each item.decision.options as opt (opt)}
                <button
                  type="button"
                  class:primary={opt === item.decision.recommendation}
                  disabled={busyId != null}
                  onclick={() => answer(item, opt)}
                >
                  {opt}{opt === item.decision.recommendation ? " (recommended)" : ""}
                </button>
              {/each}
            </div>
          {:else}
            {#if item.attention_note}<p class="handoff-q">{item.attention_note}</p>{/if}
            <button type="button" disabled={busyId != null} onclick={() => answer(item)}>
              <Hand size={12} aria-hidden="true" /> Mark resolved
            </button>
          {/if}
        </li>
      {/each}
    </ul>
  {/if}
</div>
