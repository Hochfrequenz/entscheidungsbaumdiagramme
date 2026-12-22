<script lang="ts">
  import { getCurrentEdifactFormatVersion } from "@hochfrequenz/efoli";
  import { onMount } from "svelte";

  import {
    AuthButton,
    ErrorPage,
    ExportPumlButton,
    ExportSvgButton,
    Header,
    McpPanel,
    ResultSelect,
    SvgContainer,
  } from "#lib/components/index.ts";
  import { isMissingEbd } from "#lib/data/missing-ebds.ts";
  import type { ResultGroup } from "#lib/ebd-way.ts";
  import { ahbUrl, hasProzesseData, prozesseUrl } from "#lib/links.ts";
  import {
    chipText,
    filterByPruefi,
    isLookupActive,
    lookupMessage,
    parsePruefi,
  } from "#lib/pruefi-lookup.ts";
  import type { EbdNameExtended } from "#lib/types/metadata.ts";
  import { extractSectionHeading } from "#lib/types/metadata.ts";
  import { goto } from "$app/navigation";
  import { asset, resolve } from "$app/paths";
  import type { AssetPath } from "$app/types";

  import type { PageData } from "./$types";

  export let data: PageData;

  let selectedFormatVersion: string = data.initialState.formatVersion;
  let selectedEbd: string = data.initialState.ebd;
  let selectedRoles: string[] = data.initialState.roles || [];
  let selectedChapters: string[] = data.initialState.chapters || [];
  // `?pruefi=` exact lookup: trimmed value of the parameter, null while there is none
  let pruefiParam: string | null = null;
  // heading of the active section filter (the filter panel keeps no state the page can read)
  let selectedSection = "";
  let ebdList: EbdNameExtended[] = filterEbds(
    selectedFormatVersion,
    selectedRoles,
    selectedChapters,
  );

  let svgContent = "";
  let isLoading = false;
  let error: boolean = false;
  let isInitialLoad = true;
  // result boxes of the shown diagram and the highlighted one (kept by SvgContainer, chosen here or by a click)
  let resultGroups: ResultGroup[] = [];
  let selectedResult = "";

  $: if (!svgContent || error) {
    resultGroups = [];
    selectedResult = "";
  }

  $: if (selectedFormatVersion) {
    ebdList = filterEbds(
      selectedFormatVersion,
      selectedRoles,
      selectedChapters,
    );
  }

  // Rebuild the list when the lookup changes. Only pruefiParam is named here on purpose: this
  // block only re-runs for the variables it names, and it must not re-run (and re-apply the
  // section) for role or chapter changes.
  $: if (pruefiParam !== undefined) rebuildForLookup();
  function rebuildForLookup() {
    if (!selectedFormatVersion) return;
    ebdList = filterEbds(
      selectedFormatVersion,
      selectedRoles,
      selectedChapters,
      selectedSection || undefined,
    );
  }

  function updateURL() {
    // make sure URL updates only if the initial load phase is over
    if (isInitialLoad) return;

    const params = new URLSearchParams();

    if (selectedFormatVersion) {
      params.set("formatversion", selectedFormatVersion);
    }
    if (pruefiParam !== null) {
      params.set("pruefi", pruefiParam);
    }
    if (selectedRoles.length > 0) {
      params.set("rolle", selectedRoles.join(","));
    }
    if (selectedChapters.length > 0) {
      params.set("chapter", selectedChapters.join(","));
    }
    if (selectedEbd) {
      params.set("ebd", selectedEbd);
    }

    const url = resolve(`ebd/?${params.toString()}`);
    goto(url, { replace: true, reset: false });
  }

  onMount(async () => {
    const searchParams = new URLSearchParams(window.location.search);

    let formatVersion = searchParams.get("formatversion");
    if (formatVersion?.toLowerCase() === "current") {
      const currentVersion = getCurrentEdifactFormatVersion();
      // Fall back to latest available version if the static build doesn't yet include currentVersion
      const availableCodes = data.formatVersions.map((fv) => fv.code);
      formatVersion = availableCodes.includes(currentVersion)
        ? currentVersion
        : (availableCodes[availableCodes.length - 1] ?? null);
      if (formatVersion) {
        const resolved = new URLSearchParams(searchParams);
        resolved.set("formatversion", formatVersion);
        await goto(resolve(`ebd/?${resolved.toString()}`), {
          replace: true,
          reset: false,
        });
      }
    }

    const ebd = searchParams.get("ebd");
    const rolesParam = searchParams.get("rolle");
    const chaptersParam = searchParams.get("chapter");

    if (formatVersion) selectedFormatVersion = formatVersion;
    if (ebd) selectedEbd = ebd;
    // Order matters: without `formatversion` in the URL, FormatVersionSelect's onMount (child, runs
    // first) calls handleFormatVersionSelect, which resets pruefiParam. Setting it here, after
    // that, keeps the lookup.
    pruefiParam = searchParams.get("pruefi")?.trim() ?? null;
    if (rolesParam) {
      selectedRoles = rolesParam.split(",");
    }
    if (chaptersParam) {
      selectedChapters = chaptersParam.split(",");
    }

    if (selectedFormatVersion) {
      ebdList = filterEbds(
        selectedFormatVersion,
        selectedRoles,
        selectedChapters,
      );
    }

    // single hit: only here, on a deep link; a filter change never selects by itself
    applyLookupToSelection(true);

    if (selectedFormatVersion && selectedEbd) {
      await loadSvg();
    }

    isInitialLoad = false;
    // updateURL() returned early until now: write the state the page shows (e.g. the single hit)
    if (pruefiParam !== null) updateURL();
  });

  async function loadSvg() {
    if (!selectedFormatVersion || !selectedEbd) {
      svgContent = "";
      return;
    }

    if (isMissingEbd(selectedFormatVersion, selectedEbd)) {
      svgContent = "";
      isLoading = false;
      error = true;
      return;
    }

    isLoading = true;
    error = false;
    const ebdPath = asset(
      `ebd/${selectedFormatVersion}/${selectedEbd}.svg` as AssetPath,
    );

    try {
      const response = await fetch(ebdPath);
      if (!response.ok) {
        error = true;
        return;
      }
      svgContent = await response.text();
    } catch {
      error = true;
      svgContent = "";
    } finally {
      isLoading = false;
    }
  }

  function handleFormatVersionSelect(version: string) {
    selectedFormatVersion = version;
    selectedRoles = [];
    selectedChapters = [];
    selectedEbd = "";
    svgContent = "";
    selectedResult = "";
    // a new Formatversion removes the lookup; the section input resets itself, so does the state
    pruefiParam = null;
    selectedSection = "";
    ebdList = version ? filterEbds(version, [], []) : [];
    updateURL();
  }

  function handleEbdInput(ebdCode: string) {
    selectedEbd = ebdCode;
    selectedResult = "";
    loadSvg();
    updateURL();
  }

  function handleRoleSelect(roles: string[]) {
    selectedRoles = roles;
    ebdList = selectedFormatVersion
      ? filterEbds(selectedFormatVersion, roles, selectedChapters)
      : [];
    applyLookupToSelection();
    updateURL();
  }

  function handleChapterSelect(chapters: string[]) {
    selectedChapters = chapters;
    ebdList = selectedFormatVersion
      ? filterEbds(selectedFormatVersion, selectedRoles, chapters)
      : [];
    applyLookupToSelection();
    updateURL();
  }

  function handleSectionSelect(ebdCode: string) {
    if (!ebdCode) {
      // reset list of selectable EBD options of ebd-input as soon as filter is cleared
      selectedSection = "";
      ebdList = filterEbds(
        selectedFormatVersion,
        selectedRoles,
        selectedChapters,
      );
    } else {
      const formatVersionMetadata = data.metadata[selectedFormatVersion] || {};
      const section = formatVersionMetadata[ebdCode]?.metadata.section;
      if (section) {
        const sectionHeading = extractSectionHeading(section);
        if (sectionHeading) {
          selectedSection = sectionHeading;
          ebdList = filterEbds(
            selectedFormatVersion,
            selectedRoles,
            selectedChapters,
            sectionHeading,
          );
        }
      }
    }
    applyLookupToSelection();
    updateURL();
  }

  function handlePruefiRemove() {
    pruefiParam = null;
    ebdList = filterEbds(
      selectedFormatVersion,
      selectedRoles,
      selectedChapters,
      selectedSection || undefined,
    );
    updateURL();
  }

  // While the lookup is active: an EBD that is no hit is dropped (the lookup wins). A selected EBD
  // that is a hit stays. Hits are the lookup alone, before role, chapter and section.
  // With selectSingleHit (onMount only, the deep link) a single hit of the list is selected too;
  // the caller loads the SVG.
  function applyLookupToSelection(selectSingleHit = false) {
    // computed here, not read from the reactive `lookup`: onMount sets pruefiParam just before
    const current = parsePruefi(pruefiParam);
    if (!isLookupActive(current)) return;
    const lookupHits = filterByPruefi(
      data.ebds[selectedFormatVersion] || [],
      current,
    );
    if (selectedEbd && !lookupHits.some((e) => e.ebd_code === selectedEbd)) {
      selectedEbd = "";
      svgContent = "";
      error = false;
      selectedResult = "";
    }
    if (selectSingleHit && !selectedEbd && ebdList.length === 1) {
      selectedEbd = ebdList[0].ebd_code;
      selectedResult = "";
    }
  }

  function filterEbds(
    formatVersion: string,
    roles: string[],
    chapters: string[],
    section?: string,
    pruefi: string | null = pruefiParam,
  ): EbdNameExtended[] {
    const formatVersionMetadata = data.metadata[formatVersion] || {};
    // the lookup applies in every call, also without role, chapter or section
    const allEbds = filterByPruefi(
      data.ebds[formatVersion] || [],
      parsePruefi(pruefi),
    );

    if (!roles.length && !chapters.length && !section) return allEbds;

    return allEbds.filter((ebd) => {
      const ebdMetadata = formatVersionMetadata[ebd.ebd_code];
      if (!ebdMetadata) return false;

      const matchesRole =
        !roles.length ||
        (ebdMetadata.metadata.role &&
          roles.includes(ebdMetadata.metadata.role));
      const matchesChapter =
        !chapters.length ||
        (ebdMetadata.metadata.chapter &&
          chapters.includes(ebdMetadata.metadata.chapter));
      const matchesSection =
        !section ||
        (ebdMetadata.metadata.section &&
          extractSectionHeading(ebdMetadata.metadata.section) === section);

      return matchesRole && matchesChapter && matchesSection;
    });
  }

  $: lookup = parsePruefi(pruefiParam);
  $: formatVersionEbds = data.ebds[selectedFormatVersion] || [];
  $: message = lookupMessage(lookup, selectedFormatVersion, formatVersionEbds);
  // no count while there is no hit, no mapping or the value is invalid
  $: chipCount =
    lookup.state === "valid" && selectedFormatVersion && !message
      ? ebdList.length
      : null;

  // may be undefined, null or [] (absent for e.g. FV2504)
  $: pruefidentifikatoren =
    !error && selectedEbd
      ? (data.metadata[selectedFormatVersion]?.[selectedEbd]?.metadata
          .pruefidentifikatoren ?? [])
      : [];

  // "Prozesse" shows for a selected EBD that is not in an error state and not replaced by a lookup message; it also shows while the SVG is still loading
  $: showProzesse =
    !!selectedEbd &&
    !error &&
    !message &&
    !isMissingEbd(selectedFormatVersion, selectedEbd) &&
    hasProzesseData(selectedFormatVersion);

  let isFilterPanelOpen = false;

  function handlePanelToggle(event: CustomEvent<{ isOpen: boolean }>) {
    isFilterPanelOpen = event.detail.isOpen;
  }
</script>

<div class="flex flex-col flex-1">
  <Header
    formatVersions={data.formatVersions}
    {selectedFormatVersion}
    onFormatVersionSelect={handleFormatVersionSelect}
    {ebdList}
    {selectedEbd}
    onEbdSelect={handleEbdInput}
    roles={data.roles}
    {selectedRoles}
    onRoleSelect={handleRoleSelect}
    chapters={data.chapters}
    {selectedChapters}
    onChapterSelect={handleChapterSelect}
    metadata={data.metadata}
    onSectionSelect={handleSectionSelect}
    on:panelToggle={handlePanelToggle}
  >
    <svelte:fragment slot="actions">
      <div class="flex gap-4 max-xl:flex-col max-xl:gap-3">
        <ResultSelect
          groups={resultGroups}
          selected={selectedResult}
          isDisabled={isLoading || !svgContent}
          onSelect={(key) => (selectedResult = key)}
        />
        <ExportSvgButton
          currentFormatVersion={selectedFormatVersion}
          currentEbd={selectedEbd}
          isDisabled={!selectedFormatVersion ||
            !selectedEbd ||
            !svgContent ||
            isMissingEbd(selectedFormatVersion, selectedEbd)}
        />
        <ExportPumlButton
          currentFormatVersion={selectedFormatVersion}
          currentEbd={selectedEbd}
          isDisabled={!selectedFormatVersion ||
            !selectedEbd ||
            !svgContent ||
            isMissingEbd(selectedFormatVersion, selectedEbd)}
        />
        <McpPanel {selectedEbd} />
        <AuthButton />
      </div>
    </svelte:fragment>
  </Header>

  {#if isFilterPanelOpen}
    <!-- room for the filter overlay, which exists from xl up only -->
    <div class="w-full py-12 bg-secondary relative z-10 max-xl:hidden"></div>
  {/if}

  <div class="flex-1 flex flex-col bg-secondary p-4">
    {#if isLookupActive(lookup)}
      <div
        class="shrink-0 flex flex-wrap items-center gap-x-3 gap-y-2 pb-3 max-xl:pb-4"
      >
        <span
          class="inline-flex items-center gap-1 bg-white text-gray-800 text-sm pl-3 pr-1 py-0.5 rounded-full ring-1 ring-black/10"
          data-testid="pruefi-chip"
        >
          {chipText(lookup, chipCount)}
          <button
            type="button"
            aria-label="Filter Prüfidentifikator entfernen"
            class="w-6 h-6 rounded-full text-gray-600 hover:bg-gray-100 transition-all duration-300 ease-in-out max-xl:relative max-xl:shrink-0 max-xl:before:absolute max-xl:before:-inset-2"
            on:click={handlePruefiRemove}
          >
            ×
          </button>
        </span>
      </div>
    {/if}
    {#if pruefidentifikatoren.length > 0 || showProzesse}
      <!-- below xl: rows 16 px apart, the 40 px hit areas of the 24 px links just touch -->
      <div
        class="shrink-0 flex flex-wrap items-center gap-x-3 gap-y-2 pb-3 max-xl:gap-y-4"
      >
        {#if pruefidentifikatoren.length > 0}
          <span class="text-sm text-gray-700">
            Prüfidentifikatoren (AHB-Tabellen):
          </span>
          <div class="flex flex-wrap gap-2 max-xl:gap-y-4">
            {#each pruefidentifikatoren as entry}
              <a
                href={ahbUrl(entry.format_version, entry.pruefidentifikator)}
                target="_blank"
                rel="noopener noreferrer"
                title="AHB {entry.pruefidentifikator} in AHB-Tabellen öffnen"
                class="bg-ahb_tone text-white text-sm px-2 py-0.5 rounded-full ring-1 ring-black/5 hover:ring-black/10 transition-all duration-300 ease-in-out max-xl:relative max-xl:before:absolute max-xl:before:inset-x-0 max-xl:before:-inset-y-2"
              >
                {entry.pruefidentifikator}
              </a>
            {/each}
          </div>
        {/if}
        {#if showProzesse}
          <a
            href={prozesseUrl(selectedFormatVersion, selectedEbd)}
            target="_blank"
            rel="noopener noreferrer"
            title="Prozesse mit diesem EBD in MaKo-Prozesse anzeigen"
            data-testid="prozesse-link"
            class="ml-auto bg-mako_primary text-white text-sm px-2 py-0.5 rounded-full ring-1 ring-black/5 hover:ring-black/10 transition-all duration-300 ease-in-out max-xl:relative max-xl:before:absolute max-xl:before:inset-x-0 max-xl:before:-inset-y-2"
          >
            Prozesse
          </a>
        {/if}
      </div>
    {/if}
    <!-- Below xl the page scrolls, so a shown (or loading) diagram needs its own height:
         70svh, at least 22rem, never more than 85svh. -->
    <div
      class={!message && !error && (svgContent || isLoading)
        ? "max-xl:h-[max(70svh,min(22rem,85svh))] xl:flex-1 xl:min-h-0"
        : "flex-1 min-h-0"}
      data-testid="diagram-frame"
    >
      {#if message}
        <p class="text-gray-800" data-testid="pruefi-message">{message}</p>
      {:else if error}
        <ErrorPage
          ebdCode={selectedEbd}
          formatVersion={selectedFormatVersion}
        />
      {:else}
        <SvgContainer
          {svgContent}
          {isLoading}
          bind:groups={resultGroups}
          bind:selectedGroup={selectedResult}
        />
      {/if}
    </div>
  </div>
</div>
