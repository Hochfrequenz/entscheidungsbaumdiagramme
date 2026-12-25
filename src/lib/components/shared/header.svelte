<script lang="ts">
  import { createEventDispatcher, onMount, setContext } from "svelte";
  import { writable } from "svelte/store";

  import {
    EbdInput,
    EbdNavigation,
    FilterPanel,
    FormatVersionSelect,
    IconLogo,
  } from "#lib/components/index.ts";
  import { hasActiveFilter } from "#lib/filters.ts";
  import { HEADER_MENU_SHOWN } from "#lib/header-menu.ts";
  import { isOpenCombobox } from "#lib/listbox.ts";
  import type { EbdNameExtended, MetaData } from "#lib/types/metadata.ts";
  import { resolve } from "$app/paths";

  type PanelToggleEvent = {
    detail: {
      isOpen: boolean;
    };
  };
  const dispatch = createEventDispatcher<{
    panelToggle: { isOpen: boolean };
  }>();

  export let formatVersions: Array<{
    code: string;
    detailedFormatVersion: string;
  }> = [];
  export let selectedFormatVersion: string = "";
  export let onFormatVersionSelect: (version: string) => void;
  export let ebdList: EbdNameExtended[] = [];
  export let selectedEbd: string = "";
  export let selectedEbdName: string = "";
  export let onEbdSelect: (ebdCode: string) => void;
  export let roles: Record<string, string[]> = {};
  export let selectedRoles: string[] = [];
  export let onRoleSelect: (roles: string[]) => void;
  export let chapters: Record<string, string[]> = {};
  export let selectedChapters: string[] = [];
  export let onChapterSelect: (chapters: string[]) => void;
  export let selectedSection: string = "";
  export let metadata: Record<string, Record<string, MetaData>> = {};
  export let onSectionSelect: (section: string) => void;

  let hasFormatVersionSelected = selectedFormatVersion !== "";
  $: hasFormatVersionSelected = selectedFormatVersion !== "";

  function handlePanelToggle(event: PanelToggleEvent) {
    dispatch("panelToggle", event.detail);
  }

  // Below xl the controls sit in a menu. It is hidden with CSS only, so the controls keep their
  // state. A navigation to another route unmounts the header, which closes the menu; the
  // navigations of the /ebd page itself (Formatversion, filters) leave it open.
  let isMenuOpen = false;
  let menuButton: HTMLButtonElement;
  // there is a menu only below xl, which the CSS decides
  let isNarrow = false;
  const updateNarrow = () => (isNarrow = isMenuButtonShown());
  onMount(updateNarrow);
  const menuShown = writable(true);
  setContext(HEADER_MENU_SHOWN, menuShown);
  $: menuShown.set(isMenuOpen || !isNarrow);
  // the closed menu hides the filter button and its mark, so the menu button says it instead
  $: isMenuMarked =
    !isMenuOpen &&
    hasActiveFilter(selectedRoles, selectedChapters, selectedSection);

  function isMenuButtonShown() {
    return window.getComputedStyle(menuButton).display !== "none";
  }

  function handleEbdPick(ebdCode: string) {
    onEbdSelect(ebdCode);
    // the clear cross reports "": nothing was picked
    if (!ebdCode || !isMenuOpen) return;
    isMenuOpen = false;
    // after the press on a suggestion has moved the focus
    if (isMenuButtonShown()) {
      setTimeout(() => menuButton?.focus({ preventScroll: true }));
    }
  }

  // Escape closes one layer per press, topmost first: the MCP dialog (its own listener), the open
  // list of a search box (the box itself), this menu, then the highlight in the diagram. Listens in the capture phase, before the diagram.
  function handleKeydown(event: KeyboardEvent) {
    if (event.key !== "Escape" || !isMenuOpen || !isMenuButtonShown()) return;
    // an open MCP dialog or list closes first
    if (
      event.defaultPrevented ||
      isOpenCombobox(event.target) ||
      document.querySelector(
        '#header-menu-actions [role="dialog"]:not([hidden])',
      )
    ) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    isMenuOpen = false;
    menuButton.focus();
  }
</script>

<svelte:window on:keydown|capture={handleKeydown} on:resize={updateNarrow} />

<header class="bg-primary">
  <div class="mx-auto">
    <nav
      class="flex items-center px-6 py-2 border-b border-white/10 max-xl:flex-wrap max-xl:px-4"
      aria-label="Global"
    >
      <!-- From xl one row. The fields shrink down to 120 px each; the group stops shrinking at 742 px (its content at that point).
           Below xl the bar holds logo, title and the menu button; the fields and the actions are the menu, on rows of their own. -->
      <div
        class="flex items-center gap-4 min-w-[742px] hdrwords:min-w-[922px] max-xl:contents"
      >
        <div
          class="flex pt-1 shrink-0 max-xl:flex-1 max-xl:shrink max-xl:min-w-0 max-xl:items-center max-xl:pt-0"
        >
          <a
            href={resolve("/")}
            class="w-7 h-7 max-xl:shrink-0"
            title="landingpage"
          >
            <IconLogo size={23} />
          </a>
          <span
            class="text-xl px-4 text-black/70 whitespace-nowrap max-xl:min-w-0 max-xl:px-3 max-xl:text-base max-xl:whitespace-normal max-xl:break-words"
          >
            Entscheidungsbaumdiagramme
          </span>
        </div>
        <button
          bind:this={menuButton}
          type="button"
          aria-label={isMenuMarked ? "Menü (Filter aktiv)" : "Menü"}
          aria-expanded={isMenuOpen}
          aria-controls="header-menu-fields header-menu-actions"
          on:click={() => (isMenuOpen = !isMenuOpen)}
          class="relative xl:hidden shrink-0 flex items-center justify-center w-11 h-11 rounded-full bg-secondary text-black/70 ring-1 ring-black/5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black/70"
        >
          <svg
            class="w-6 h-6"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            stroke-linecap="round"
            aria-hidden="true"
          >
            <path
              d={isMenuOpen
                ? "M6 18L18 6M6 6l12 12"
                : "M4 6h16M4 12h16M4 18h16"}
            />
          </svg>
          {#if isMenuMarked}
            <span
              class="absolute right-0.5 top-0.5 h-3 w-3 rounded-full bg-black/70 ring-2 ring-white"
              data-testid="menu-filter-active"
            ></span>
          {/if}
        </button>
        <div
          id="header-menu-fields"
          class="xl:contents {isMenuOpen
            ? 'max-xl:flex max-xl:min-w-0 max-xl:basis-full max-xl:flex-col max-xl:gap-3 max-xl:pt-4'
            : 'max-xl:hidden'}"
        >
          <div
            class="w-[245px] min-w-[120px] hdrwords:min-w-[200px] flex items-center pl-1 pb-1 max-xl:w-full max-xl:p-0"
          >
            <FormatVersionSelect
              {formatVersions}
              selectedVersion={selectedFormatVersion}
              onSelect={onFormatVersionSelect}
            />
          </div>
          <div
            class="flex items-center gap-1 pl-[2px] pb-1 min-w-0 max-xl:flex-wrap max-xl:p-0"
          >
            <div
              class="w-[298px] min-w-[120px] hdrwords:min-w-[220px] flex items-center max-xl:w-auto max-xl:min-w-0 max-xl:flex-1"
            >
              <EbdInput
                ebds={ebdList}
                disabled={!hasFormatVersionSelected}
                selectedEbdCode={selectedEbd}
                {selectedEbdName}
                onSelect={handleEbdPick}
              />
            </div>
            <div
              class="flex items-center gap-4 pl-1.5 shrink-0 max-xl:contents"
            >
              <div class="pt-2 pr-2 max-xl:mx-1 max-xl:pr-0">
                <EbdNavigation
                  currentEbds={ebdList}
                  selectedEbdCode={selectedEbd}
                  currentFormatVersion={selectedFormatVersion}
                  onSelect={handleEbdPick}
                  isDisabled={!selectedFormatVersion || !selectedEbd}
                />
              </div>

              <FilterPanel
                isDisabled={!selectedFormatVersion}
                formatVersion={selectedFormatVersion}
                {roles}
                {selectedRoles}
                {onRoleSelect}
                {chapters}
                {selectedChapters}
                {onChapterSelect}
                {selectedSection}
                {metadata}
                {onSectionSelect}
                on:panelToggle={handlePanelToggle}
              />
            </div>
          </div>
        </div>
      </div>

      <div class="flex-1 max-xl:hidden"></div>

      <div
        id="header-menu-actions"
        class="flex items-center shrink-0 {isMenuOpen
          ? 'max-xl:block max-xl:basis-full max-xl:pt-3 max-xl:pb-2'
          : 'max-xl:hidden'}"
      >
        <slot name="actions" />
      </div>
    </nav>
  </div>
</header>
