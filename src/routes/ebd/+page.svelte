<script lang="ts">
  import { getCurrentEdifactFormatVersion } from "@hochfrequenz/efoli";
  import { onMount } from "svelte";

  import { goto } from "$app/navigation";
  import { base } from "$app/paths";
  import {
    AuthButton,
    ErrorPage,
    ExportPumlButton,
    ExportSvgButton,
    Header,
    McpPanel,
    ResultSelect,
    SvgContainer,
  } from "$lib/components";
  import { isMissingEbd } from "$lib/data/missing-ebds";
  import type { ResultGroup } from "$lib/ebd-way";
  import { ahbUrl } from "$lib/links";
  import type { EbdNameExtended } from "$lib/types/metadata";
  import { extractSectionHeading } from "$lib/types/metadata";

  import type { PageData } from "./$types";

  export let data: PageData;

  let selectedFormatVersion: string = data.initialState.formatVersion;
  let selectedEbd: string = data.initialState.ebd;
  let selectedRoles: string[] = data.initialState.roles || [];
  let selectedChapters: string[] = data.initialState.chapters || [];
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

  function updateURL() {
    // make sure URL updates only if the initial load phase is over
    if (isInitialLoad) return;

    const params = new URLSearchParams();

    if (selectedFormatVersion) {
      params.set("formatversion", selectedFormatVersion);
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

    const url = `${base}/ebd/?${params.toString()}`;
    goto(url, { replaceState: true, keepFocus: true });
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
        await goto(`${base}/ebd/?${resolved.toString()}`, {
          replaceState: true,
          keepFocus: true,
        });
      }
    }

    const ebd = searchParams.get("ebd");
    const rolesParam = searchParams.get("rolle");
    const chaptersParam = searchParams.get("chapter");

    if (formatVersion) selectedFormatVersion = formatVersion;
    if (ebd) selectedEbd = ebd;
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

    if (selectedFormatVersion && selectedEbd) {
      await loadSvg();
    }

    isInitialLoad = false;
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
    const ebdPath = `${base}/ebd/${selectedFormatVersion}/${selectedEbd}.svg`;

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
    updateURL();
  }

  function handleChapterSelect(chapters: string[]) {
    selectedChapters = chapters;
    ebdList = selectedFormatVersion
      ? filterEbds(selectedFormatVersion, selectedRoles, chapters)
      : [];
    updateURL();
  }

  function handleSectionSelect(ebdCode: string) {
    if (!ebdCode) {
      // reset list of selectable EBD options of ebd-input as soon as filter is cleared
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
          ebdList = filterEbds(
            selectedFormatVersion,
            selectedRoles,
            selectedChapters,
            sectionHeading,
          );
        }
      }
    }
    updateURL();
  }

  function filterEbds(
    formatVersion: string,
    roles: string[],
    chapters: string[],
    section?: string,
  ): EbdNameExtended[] {
    const formatVersionMetadata = data.metadata[formatVersion] || {};
    const allEbds = data.ebds[formatVersion] || [];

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

  // may be undefined, null or [] (absent for e.g. FV2504)
  $: pruefidentifikatoren =
    !error && selectedEbd
      ? (data.metadata[selectedFormatVersion]?.[selectedEbd]?.metadata
          .pruefidentifikatoren ?? [])
      : [];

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
      <div class="flex gap-4">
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
    <div class="w-full py-12 bg-secondary relative z-10"></div>
  {/if}

  <div class="flex-1 flex flex-col bg-secondary p-4">
    {#if pruefidentifikatoren.length > 0}
      <div class="shrink-0 flex flex-wrap items-center gap-x-3 gap-y-2 pb-3">
        <span class="text-sm text-gray-700">
          Prüfidentifikatoren (AHB-Tabellen):
        </span>
        <div class="flex flex-wrap gap-2">
          {#each pruefidentifikatoren as entry}
            <a
              href={ahbUrl(entry.format_version, entry.pruefidentifikator)}
              target="_blank"
              rel="noopener noreferrer"
              title="AHB {entry.pruefidentifikator} in AHB-Tabellen öffnen"
              class="bg-ahb_tone text-white text-sm px-2 py-0.5 rounded-full ring-1 ring-black/5 hover:ring-black/10 transition-all duration-300 ease-in-out"
            >
              {entry.pruefidentifikator}
            </a>
          {/each}
        </div>
      </div>
    {/if}
    <div class="flex-1 min-h-0">
      {#if error}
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
