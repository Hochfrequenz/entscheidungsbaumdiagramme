<script lang="ts">
  import type { EbdNameExtended } from "#lib/types/metadata.ts";

  export let ebds: EbdNameExtended[] = []; // the filtered list to choose from
  export let disabled: boolean = false;
  export let selectedEbdCode: string = "";
  // held by the page like the code: the filters may leave the selected EBD out of `ebds`
  export let selectedEbdName: string = "";
  export let onSelect: (ebdCode: string) => void;

  let inputValue: string = ""; // preselected EBD on dynamic routes
  let searchQuery: string = ""; // preserves user's search text across selections
  let filteredEbds: EbdNameExtended[] = ebds; // by default (without filter), the list of filtered EBDs is equivalent to a list containing all fetched EBDs
  let showOptions: boolean = false; // used for setting the visibility state of the window containing the selectable EBDs
  let isFocused: boolean = false; // used for setting the focus state of the EBD input to show/hide the window containing the selectable EBDs

  // a new list (filters, Formatversion) starts a new search and leaves the selection alone
  $: {
    filteredEbds = ebds;
    searchQuery = "";
  }

  // the box names the selected EBD unless it is being searched
  $: if (selectedEbdCode && !isFocused) {
    inputValue = selectedEbdName || selectedEbdCode;
  }
  $: if (!selectedEbdCode) inputValue = "";

  function matchesSearch(ebd: EbdNameExtended, query: string): boolean {
    const q = query.toUpperCase();
    if (ebd.ebd_name.toUpperCase().includes(q)) return true;
    if (ebd.pruefidentifikatoren?.some((pid) => pid.includes(q))) return true;
    return false;
  }

  function handleInput(event: Event) {
    const input = event.target as HTMLInputElement;
    inputValue = input.value;
    searchQuery = input.value;
    filteredEbds = ebds.filter((ebd) => matchesSearch(ebd, inputValue));
    showOptions = true;
  }

  function handleSelect(ebd: EbdNameExtended) {
    inputValue = ebd.ebd_name;
    selectedEbdCode = ebd.ebd_code;
    showOptions = false;
    onSelect(ebd.ebd_code);
  }

  function handleFocus() {
    isFocused = true;
    showOptions = true;
    inputValue = searchQuery;
    filteredEbds = searchQuery
      ? ebds.filter((ebd) => matchesSearch(ebd, searchQuery))
      : ebds;
  }

  // closes list of selectable EBDs when removing focus
  function handleBlur() {
    isFocused = false;
    setTimeout(() => {
      showOptions = false;
      inputValue = selectedEbdName || selectedEbdCode;
    }, 200);
  }

  function clearInput() {
    inputValue = "";
    searchQuery = "";
    selectedEbdCode = "";
    filteredEbds = ebds;
    isFocused = false;
    showOptions = false;
    onSelect("");
  }
</script>

<!-- py-[9.5px] is required to match py-3 of <select> since the browser renders <input> and <select> slightly differently -->
<div class="flex flex-col items-start mt-2 w-full relative">
  <div class="relative w-full">
    <input
      type="text"
      id="ebd-input"
      {disabled}
      value={inputValue}
      on:input={handleInput}
      on:focus={handleFocus}
      on:blur={handleBlur}
      placeholder={isFocused ? "" : "Bitte auswählen"}
      class="inline-block border-2 border-white rounded-lg bg-secondary h-[50px] px-2 ps-3 pe-10 focus:outline-none w-full placeholder-black disabled:placeholder-opacity-25 text-base leading-relaxed cursor-pointer"
    />
    {#if inputValue && !disabled}
      <button
        type="button"
        class="absolute right-3 top-1/2 -translate-y-1/2 max-xl:right-0 max-xl:flex max-xl:h-10 max-xl:w-10 max-xl:items-center max-xl:justify-center"
        on:mousedown|preventDefault={clearInput}
        on:click={clearInput}
        aria-label="Suche zurücksetzen"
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
    for="ebd-input"
    class="absolute top-0.5 left-3 -translate-y-1/2 text-xs text-slate-500 bg-white px-1 rounded"
  >
    EBD
  </label>

  {#if showOptions && !disabled}
    <div
      class="absolute top-full left-0 w-full bg-white border border-gray-200 rounded-b-lg shadow-lg max-h-60 overflow-y-auto z-40 mt-1"
    >
      {#each filteredEbds as ebd}
        <button
          on:mousedown={() => handleSelect(ebd)}
          class="w-full text-left px-4 py-2 hover:bg-gray-100 focus:bg-gray-100 focus:outline-none max-xl:break-words"
        >
          <span>{ebd.ebd_name}</span>
          {#if ebd.pruefidentifikatoren?.length}
            <span class="text-xs text-slate-400 ml-2">
              PID: {ebd.pruefidentifikatoren.join(", ")}
            </span>
          {/if}
        </button>
      {/each}
    </div>
  {/if}
</div>
