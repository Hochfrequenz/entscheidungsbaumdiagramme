<script lang="ts">
  import { onMount } from "svelte";

  import { IconDownload } from "#lib/components/index.ts";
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

  onMount(() => {
    return () => {
      if (cooldownTimer) clearTimeout(cooldownTimer);
    };
  });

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
    if (isDisabled || !isExportReady || !currentFormatVersion || !currentEbd)
      return;

    isExportReady = false;
    const ebdPath = asset(
      `ebd/${currentFormatVersion}/${currentEbd}.svg` as AssetPath,
    );

    try {
      const response = await fetch(ebdPath);
      if (!response.ok) {
        throw new Error(`http error: ${response.status}`);
      }
      const svgContent = await response.text();

      const blob = new Blob([svgContent], { type: "image/svg+xml" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${currentFormatVersion}_${currentEbd}.svg`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);

      startCooldownTimer();
    } catch (err) {
      console.error(`error exporting svg: ${err}`);
      isExportReady = true;
    }
  }
</script>

<button
  on:click={handleExport}
  class="{HEADER_BUTTON} transition-opacity duration-200 px-4 hdrwords:min-w-[150px] hdrwords:px-5 max-xl:w-full"
  aria-label="Export SVG"
  title="Export SVG"
  class:opacity-30={isDisabled || !isExportReady}
  class:cursor-not-allowed={!isExportReady}
  disabled={isDisabled || !isExportReady}
>
  {#if downloadStarted}
    {remainingSeconds} s
  {:else}
    <IconDownload />
    <span class="max-xl:hidden hdrwords:hidden">SVG</span>
    <span class="hidden max-xl:inline hdrwords:inline">Export SVG</span>
  {/if}
</button>
