<script lang="ts">
  import { isPlainKey } from "#lib/listbox.ts";

  export let tabs: { id: string; label: string }[];
  export let name: string;
  export let label: string;

  let active = tabs[0].id;
  let tabButtons: { focus: () => void }[] = [];

  function select(index: number) {
    active = tabs[index].id;
    tabButtons[index]?.focus();
  }

  function onKeydown(event: KeyboardEvent, index: number) {
    // Alt+ArrowLeft and the like are the browser's (back, forward)
    if (!isPlainKey(event)) return;
    const last = tabs.length - 1;
    let next: number | undefined;
    if (event.key === "ArrowRight") next = index === last ? 0 : index + 1;
    else if (event.key === "ArrowLeft") next = index === 0 ? last : index - 1;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = last;
    if (next !== undefined) {
      event.preventDefault();
      select(next);
    }
  }
</script>

<div>
  <div role="tablist" aria-label={label} class="flex flex-wrap gap-1 mb-3">
    {#each tabs as tab, i (tab.id)}
      <button
        type="button"
        role="tab"
        id="{name}-tab-{tab.id}"
        aria-selected={active === tab.id}
        aria-controls="{name}-panel-{tab.id}"
        tabindex={active === tab.id ? 0 : -1}
        bind:this={tabButtons[i]}
        class="px-3 py-1 rounded-lg text-sm border border-primary focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black/70 {active ===
        tab.id
          ? 'bg-primary text-black'
          : 'bg-white hover:bg-primary/20'}"
        on:click={() => select(i)}
        on:keydown={(e) => onKeydown(e, i)}
      >
        {tab.label}
      </button>
    {/each}
  </div>
  {#each tabs as tab (tab.id)}
    <div
      role="tabpanel"
      id="{name}-panel-{tab.id}"
      aria-labelledby="{name}-tab-{tab.id}"
      hidden={active !== tab.id}
    >
      {#if active === tab.id}
        <slot {active} />
      {/if}
    </div>
  {/each}
</div>
