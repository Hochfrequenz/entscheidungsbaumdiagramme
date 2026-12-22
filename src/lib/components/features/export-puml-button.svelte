<script lang="ts">
  import { onMount } from "svelte";

  import { IconDownload } from "#lib/components/index.ts";
  import { isMissingEbd } from "#lib/data/missing-ebds.ts";
  import { HEADER_BUTTON } from "#lib/header-button.ts";
  import { asset } from "$app/paths";
  import type { AssetPath } from "$app/types";

  export let currentFormatVersion: string = "";
  export let currentEbd: string = "";
  export let isDisabled: boolean = false;

  let isExportReady = true;
  let cooldownTimer: ReturnType<typeof setTimeout>;
  let remainingSeconds = 0;
  let downloadStarted = false;
  let isPumlAvailable = false;

  onMount(() => {
    return () => {
      if (cooldownTimer) clearTimeout(cooldownTimer);
    };
  });

  // check if PUML file is availabe (roughly 75% of SVGs have an associated PUML file)
  $: if (currentFormatVersion && currentEbd) {
    checkPumlAvailability();
  }

  async function checkPumlAvailability() {
    if (!currentFormatVersion || !currentEbd) {
      isPumlAvailable = false;
      return;
    }

    if (isMissingEbd(currentFormatVersion, currentEbd)) {
      isPumlAvailable = false;
      return;
    }

    const pumlPath = asset(
      `ebd/${currentFormatVersion}/${currentEbd}.puml` as AssetPath,
    );

    try {
      const response = await fetch(pumlPath, { method: "HEAD" });
      isPumlAvailable = response.ok;
    } catch (err) {
      console.error(`Error checking PUML availability: ${err}`);
      isPumlAvailable = false;
    }
  }

  // 5 seconds cooldown to prevent download from being spammed
  function startCooldownTimer() {
    remainingSeconds = 5;
    downloadStarted = true;

    const updateTimer = () => {
      if (remainingSeconds > 0) {
        remainingSeconds--;
        cooldownTimer = setTimeout(updateTimer, 1000);
      } else {
        isExportReady = true;
        downloadStarted = false;
      }
    };

    cooldownTimer = setTimeout(updateTimer, 1000);
  }

  async function handleExport() {
    if (
      isDisabled ||
      !isExportReady ||
      !currentFormatVersion ||
      !currentEbd ||
      !isPumlAvailable
    )
      return;

    isExportReady = false;
    const pumlPath = asset(
      `ebd/${currentFormatVersion}/${currentEbd}.puml` as AssetPath,
    );

    try {
      const response = await fetch(pumlPath);
      if (!response.ok) {
        throw new Error(`http error: ${response.status}`);
      }
      const pumlContent = await response.text();

      const blob = new Blob([pumlContent], { type: "text/plain" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${currentFormatVersion}_${currentEbd}.puml`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);

      startCooldownTimer();
    } catch (err) {
      console.error(`error exporting puml: ${err}`);
      isExportReady = true;
    }
  }
</script>

{#if isPumlAvailable}
  <button
    on:click={handleExport}
    class="{HEADER_BUTTON} transition-opacity duration-200 px-4 hdrwords:min-w-[150px] hdrwords:px-5 max-xl:w-full"
    aria-label="Export PUML"
    title="Export PUML"
    class:opacity-30={isDisabled || !isExportReady}
    class:cursor-not-allowed={!isExportReady}
    disabled={isDisabled || !isExportReady}
  >
    {#if downloadStarted}
      {remainingSeconds} s
    {:else}
      <IconDownload />
      <span class="max-xl:hidden hdrwords:hidden">PUML</span>
      <span class="hidden max-xl:inline hdrwords:inline">Export PUML</span>
    {/if}
  </button>
{/if}
