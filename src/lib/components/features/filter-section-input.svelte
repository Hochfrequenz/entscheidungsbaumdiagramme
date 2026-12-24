<script lang="ts">
  import { tick } from "svelte";

  import NoHits from "#lib/components/features/no-hits.svelte";
  import { isPlainKey, listboxKey, revealWhenActive } from "#lib/listbox.ts";
  import type { MetaData } from "#lib/types/metadata.ts";
  import { extractSectionHeading } from "#lib/types/metadata.ts";

  export let metadata: Record<string, Record<string, MetaData>> = {};
  export let formatVersion: string = "";
  export let disabled: boolean = false;
  export let selected: string = ""; // the applied section heading, held by the page
  export let onSelect: (section: string) => void;

  // what the input holds while it has the focus: a search, or the section just chosen
  let text: string = "";
  // what is typed to search the options; never applied by itself
  let query: string = "";
  let showOptions: boolean = false;
  let isFocused: boolean = false; // true while the input or its clear cross has the focus
  let activeIndex: number = -1; // option reached with the arrow keys
  let widget: HTMLDivElement; // input and clear cross
  let input: HTMLInputElement;
  $: isOpen = showOptions && !disabled;
  $: if (filteredSections) activeIndex = -1;

  // the sorted section headings of a Formatversion
  function headings(version: string): string[] {
    const all = Object.values(metadata[version] || {})
      .filter((data) => data.metadata.section)
      .map((data) => extractSectionHeading(data.metadata.section));
    return [...new Set(all)].sort((a, b) => a.localeCompare(b));
  }

  $: sections = headings(formatVersion);
  $: filteredSections = sections.filter((section) =>
    section.toLowerCase().includes(query.toLowerCase()),
  );
  // without the focus it holds the applied section
  $: inputValue = isFocused ? text : selected;

  function handleInput(event: Event) {
    const input = event.target as HTMLInputElement;
    text = input.value;
    query = input.value;
    showOptions = true;
  }

  function handleSelect(section: string) {
    text = section;
    query = ""; // a choice is no search: the list offers everything again
    showOptions = false;
    onSelect(section);
  }

  const staysInBox = (event: FocusEvent) =>
    widget.contains(event.relatedTarget as Node | null);

  function handleFocus() {
    // back from the clear cross; not so when the focus came in from outside through the cross
    const wasInBox = isFocused;
    isFocused = true;
    if (wasInBox) return;
    showOptions = true;
    text = "";
    query = "";
  }

  function handleBlur(event: FocusEvent) {
    showOptions = false;
    activeIndex = -1;
    if (!staysInBox(event)) isFocused = false;
  }

  async function handleKeydown(event: KeyboardEvent) {
    // as in a chip field: deleting where nothing is searched (empty box, or the section just
    // chosen) removes what is applied
    if (
      (event.key === "Backspace" || event.key === "Delete") &&
      isPlainKey(event) &&
      !event.repeat &&
      !query &&
      selected
    ) {
      event.preventDefault();
      text = "";
      onSelect("");
      return;
    }
    const next = listboxKey(
      event,
      { open: isOpen, active: activeIndex },
      filteredSections.length,
    );
    if (!next) return;
    showOptions = next.open;
    activeIndex = next.active;
    if (next.pick === undefined) return;
    handleSelect(filteredSections[next.pick]);
    await tick(); // the section is in the input
    input.select(); // typing on replaces it
  }

  function clearInput() {
    // by keyboard the focus is on the cross, which goes now
    if (widget.contains(document.activeElement)) input.focus();
    text = "";
    query = "";
    showOptions = false;
    onSelect("");
  }
</script>

<!-- py-[9.5px] is required to match py-3 of <select> since the browser renders <input> and <select> slightly differently -->
<div class="flex flex-col items-start mt-2 w-full relative">
  <div class="relative w-full" bind:this={widget}>
    <input
      bind:this={input}
      type="text"
      id="section-search"
      {disabled}
      value={inputValue}
      on:input={handleInput}
      on:focus={handleFocus}
      on:blur={handleBlur}
      on:click={() => (showOptions = true)}
      on:keydown={handleKeydown}
      role="combobox"
      aria-autocomplete="list"
      aria-expanded={isOpen}
      aria-controls={isOpen ? "section-options" : undefined}
      aria-activedescendant={isOpen && activeIndex >= 0
        ? `section-options-${activeIndex}`
        : undefined}
      placeholder={isFocused ? selected : 'z.B. "Lieferbeginn"'}
      class="inline-block border-2 border-white rounded-lg bg-primary py-[15px] px-2 ps-3 pe-10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black/70 w-full placeholder-white disabled:placeholder-opacity-25 text-base leading-relaxed cursor-pointer text-white"
    />
    {#if (inputValue || selected) && !disabled}
      <button
        type="button"
        class="absolute right-3 top-1/2 -translate-y-1/2 max-xl:right-0 max-xl:flex max-xl:h-10 max-xl:w-10 max-xl:items-center max-xl:justify-center"
        on:mousedown|preventDefault
        on:click={clearInput}
        on:blur={handleBlur}
        aria-label="Prozessfilter zurücksetzen"
      >
        <svg
          class="w-4 h-4"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
        >
          <path d="M6 18L18 6M6 6l12 12" />
        </svg>
      </button>
    {/if}
  </div>

  <label
    for="section-search"
    class="absolute top-0.5 left-3 -translate-y-1/2 text-xs text-slate-500 bg-white px-1 rounded"
  >
    Filter: Prozess
  </label>

  <NoHits isShown={isOpen && filteredSections.length === 0} />

  {#if isOpen}
    <!-- a press in the list leaves the focus in the input -->
    <div
      id="section-options"
      role="listbox"
      aria-label="Prozess"
      tabindex="-1"
      on:mousedown|preventDefault
      class:hidden={filteredSections.length === 0}
      class="absolute top-full left-0 w-full bg-white border text-black border-gray-200 rounded-b-lg shadow-lg max-h-60 overflow-y-auto z-50 mt-1"
    >
      {#each filteredSections as section, index}
        <button
          type="button"
          id="section-options-{index}"
          role="option"
          aria-selected={index === activeIndex}
          tabindex="-1"
          use:revealWhenActive={index === activeIndex}
          class:bg-gray-100={index === activeIndex}
          on:mousedown={() => {
            handleSelect(section);
            input.blur(); // a pick by pointer is the end of the search
          }}
          class="w-full text-left px-4 py-2 hover:bg-gray-100 focus:bg-gray-100 focus:outline-none max-xl:break-words"
        >
          {section}
        </button>
      {/each}
    </div>
  {/if}
</div>
