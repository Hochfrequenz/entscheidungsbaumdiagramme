<script lang="ts">
  export let isDisabled: boolean = false; // controls whether the chapter filter is disabled (depending on state of <FormatVersionSelect />)
  export let formatVersion: string = ""; // currently selected format version that determines available chapters
  export let chapter: Record<string, string[]> = {}; // maps format versions to their available chapter for EBD filtering
  export let selected: string[] = []; // the applied chapters, held by the page
  export let onSelect: (selectedChapters: string[]) => void;

  let selectElement: HTMLSelectElement;

  $: availableChapters = formatVersion ? chapter[formatVersion] || [] : [];
  $: isExhausted =
    availableChapters.length > 0 &&
    availableChapters.every((option) => selected.includes(option));

  // map chapter aliases for "MeMi" and "Modell 2" due to their names being way too long and messing with the <select>
  const chapterMapping: Record<string, string> = {
    "Prozesse zur Ermittlung und Abrechnung von Mehr-/Mindermengen Strom und Gas":
      "MeMi",
    "Zum Modell 2 zur ladevorgangscharfen bilanziellen Energiemengenzuordnungsmöglichkeit":
      "Modell 2",
  };

  // get chapter alias if one exists, otherwise get original chapter name
  function getChapterName(chapterName: string): string {
    return chapterMapping[chapterName] || chapterName;
  }

  function handleSelect(event: Event) {
    const select = event.target as HTMLSelectElement;
    const chapter = select.value;
    if (chapter && !selected.includes(chapter)) {
      onSelect([...selected, chapter]);
    }
    select.value = "";
  }

  function removeChapter(chapter: string) {
    onSelect(selected.filter((c) => c !== chapter));
  }

  // visual indicator that all chapters are selected and no EBDs are filtered (by chapter)
  function removePlaceholderChip() {
    onSelect([]);
  }
</script>

<div class="flex flex-col items-start mt-2 w-full relative">
  <div class="w-full">
    <label
      for="chapter-select"
      class="absolute top-0.5 left-3 -translate-y-1/2 text-xs text-slate-500 bg-white px-1 rounded z-10"
    >
      Filter: Netzzugangsthema
    </label>

    <div
      class="border-2 border-white rounded-lg bg-primary p-3 flex flex-wrap items-center gap-x-2 gap-y-4 overflow-x-auto whitespace-nowrap"
    >
      {#if selected.length === 0}
        <button
          type="button"
          class="inline-flex min-w-0 max-w-full items-center whitespace-normal text-left [overflow-wrap:anywhere] border-2 border-tint rounded-3xl px-3 py-1 text-sm text-white disabled:opacity-25 max-xl:relative max-xl:before:absolute max-xl:before:inset-x-0 max-xl:before:-inset-y-1.5"
          on:click={removePlaceholderChip}
          disabled={isDisabled}
        >
          alle
          <svg
            class="w-4 h-4 ml-1 shrink-0"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
          >
            <path d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      {:else}
        {#each selected as chapter}
          <button
            type="button"
            class="inline-flex min-w-0 max-w-full items-center whitespace-normal text-left [overflow-wrap:anywhere] border-2 border-tint rounded-3xl px-3 py-1 text-sm text-white max-xl:relative max-xl:before:absolute max-xl:before:inset-x-0 max-xl:before:-inset-y-1.5"
            on:click={() => removeChapter(chapter)}
            disabled={isDisabled}
          >
            {getChapterName(chapter)}
            <svg
              class="w-4 h-4 ml-1 shrink-0"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
            >
              <path d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        {/each}
      {/if}

      <select
        id="chapter-select"
        bind:this={selectElement}
        on:change={handleSelect}
        disabled={isDisabled}
        class="flex-1 {isExhausted
          ? 'min-w-8'
          : 'min-w-[120px]'} bg-transparent text-black disabled:text-black/25 cursor-pointer disabled:cursor-not-allowed appearance-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black/70 max-xl:h-10 max-xl:-my-2"
      >
        <option value="" class="hidden"> </option>
        {#each availableChapters as chapter}
          {#if !selected.includes(chapter)}
            <option value={chapter} class="bg-primary" title={chapter}>
              {getChapterName(chapter)}
            </option>
          {/if}
        {/each}
      </select>
    </div>
  </div>
</div>
