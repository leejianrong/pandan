<script lang="ts">
  import type { ColumnCategory } from "../api";

  // A column's category drawn the way Linear draws status: an empty ring (todo),
  // a half-filled ring (active) and a filled disc with a tick (done).
  let { category, size = 14 }: { category: ColumnCategory; size?: number } = $props();
</script>

<svg class="status-icon {category}" width={size} height={size} viewBox="0 0 14 14" aria-hidden="true">
  {#if category === "done"}
    <circle cx="7" cy="7" r="7" fill="currentColor" />
    <path d="M4.2 7.2l2 2 3.6-4" fill="none" stroke="var(--card-bg)" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
  {:else}
    <circle cx="7" cy="7" r="5.75" fill="none" stroke="currentColor" stroke-width="1.5" />
    {#if category === "active"}
      <path d="M7 3.5a3.5 3.5 0 0 1 0 7z" fill="currentColor" />
    {/if}
  {/if}
</svg>

<style>
  .status-icon {
    flex: none;
    color: var(--muted);
  }
  .active {
    color: var(--accent);
  }
  .done {
    color: var(--success);
  }
</style>
