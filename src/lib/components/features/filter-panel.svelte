<script lang="ts">
  import { createEventDispatcher } from "svelte";

  import {
    FilterChapterSelect,
    FilterRoleSelect,
    FilterSectionInput,
    IconFilter,
  } from "#lib/components/index.ts";
  import { hasActiveFilter } from "#lib/filters.ts";
  import type { MetaData } from "#lib/types/metadata.ts";

  const dispatch = createEventDispatcher<{
    panelToggle: { isOpen: boolean };
  }>();

  export let isDisabled: boolean = false;
  export let formatVersion: string = "";
  export let roles: Record<string, string[]> = {};
  export let selectedRoles: string[] = [];
  export let onRoleSelect: (roles: string[]) => void;
  export let chapters: Record<string, string[]> = {};
  export let selectedChapters: string[] = [];
  export let onChapterSelect: (chapters: string[]) => void;
  export let selectedSection: string = "";
  export let metadata: Record<string, Record<string, MetaData>> = {};
  export let onSectionSelect: (section: string) => void;

  let isOpen = false;
  // the closed panel shows none of its filters, so the button says that there are some
  $: isMarked =
    !isOpen &&
    hasActiveFilter(selectedRoles, selectedChapters, selectedSection);

  function togglePanel() {
    isOpen = !isOpen;
    dispatch("panelToggle", { isOpen });
  }
</script>

<!-- Below xl the box dissolves: button and filters are items of the header's wrapping EBD row. -->
<div class="inline-block pr-4 max-xl:contents">
  <button
    on:click={togglePanel}
    aria-label={isMarked ? "Filter (aktiv)" : "Filter"}
    class="relative flex flex-row justify-center items-center gap-2 rounded-full bg-secondary mt-1.5 p-3 transition-opacity duration-200 whitespace-nowrap cursor-pointer disabled:cursor-not-allowed w-11 h-11 max-xl:shrink-0"
    class:opacity-30={isDisabled}
    disabled={isDisabled}
  >
    <IconFilter />
    {#if isMarked}
      <span
        class="absolute right-0.5 top-0.5 h-3 w-3 rounded-full bg-black/70 ring-2 ring-white"
        data-testid="filter-active"
      ></span>
    {/if}
  </button>

  {#if isOpen}
    <!-- below xl in flow, on a row of its own: an overlay would cover the menu's controls -->
    <div
      class="absolute left-0 mt-1 px-4 py-6 z-30 max-xl:static max-xl:min-w-0 max-xl:basis-full max-xl:p-0"
    >
      <div
        class="flex gap-4 max-w-[800px] mx-auto max-xl:max-w-none max-xl:flex-col"
      >
        <div class="min-w-[300px] flex-1 max-xl:min-w-0 max-xl:flex-none">
          <FilterRoleSelect
            {isDisabled}
            {formatVersion}
            {roles}
            onSelect={onRoleSelect}
            selected={selectedRoles}
          />
        </div>
        <div class="min-w-[300px] flex-1 max-xl:min-w-0 max-xl:flex-none">
          <FilterChapterSelect
            {isDisabled}
            {formatVersion}
            chapter={chapters}
            onSelect={onChapterSelect}
            selected={selectedChapters}
          />
        </div>
        <div class="min-w-[300px] flex-1 max-xl:min-w-0 max-xl:flex-none">
          <FilterSectionInput
            {metadata}
            {formatVersion}
            disabled={isDisabled}
            selected={selectedSection}
            onSelect={onSectionSelect}
          />
        </div>
      </div>
    </div>
  {/if}
</div>
