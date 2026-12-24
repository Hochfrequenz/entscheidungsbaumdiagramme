<script lang="ts">
  import type { EbdNameExtended } from "#lib/types/metadata.ts";

  import IconArrow from "../shared/icon-arrow.svelte";

  export let currentEbds: EbdNameExtended[] = [];
  export let currentFormatVersion: string = "";
  export let selectedEbdCode: string = "";
  export let onSelect: (ebdCode: string) => void;
  export let isDisabled: boolean = false;

  $: currentIndex = currentEbds.findIndex(
    (ebd) => ebd.ebd_code === selectedEbdCode,
  );

  // an EBD the filters leave out of the list has no neighbour there
  $: isFirstEbd = currentIndex <= 0;
  $: isLastEbd = currentIndex === -1 || currentIndex === currentEbds.length - 1;

  function handleNavigation(event: MouseEvent): void {
    if (isDisabled) return;

    // the whole button counts, not only its 16 px icon
    const button = event.currentTarget as HTMLElement;
    const ebdListIndex = button.querySelector("svg")?.id;

    if (
      !ebdListIndex ||
      !currentFormatVersion ||
      !selectedEbdCode ||
      !currentEbds.length
    ) {
      return;
    }

    // set boundaries to disable navigation once the first/last EBD is reached
    if (ebdListIndex === "previousEbd" && isFirstEbd) return;
    if (ebdListIndex === "nextEbd" && isLastEbd) return;

    let newIndex: number;
    if (ebdListIndex === "nextEbd") {
      newIndex = currentIndex + 1;
    } else if (ebdListIndex === "previousEbd") {
      newIndex = currentIndex - 1;
    } else {
      return;
    }

    const newEbd = currentEbds[newIndex];
    onSelect(newEbd.ebd_code);
  }
</script>

<!-- below xl: side by side, each 40 px to tap -->
<div class="flex flex-col gap-2.5 max-xl:flex-row max-xl:gap-0">
  <button
    on:click={handleNavigation}
    class="cursor-pointer max-xl:flex max-xl:h-10 max-xl:w-10 max-xl:items-center max-xl:justify-center"
    class:opacity-35={isFirstEbd || isDisabled}
    disabled={isDisabled}
    aria-label="Vorheriges EBD"
  >
    <IconArrow id="previousEbd" />
  </button>
  <button
    on:click={handleNavigation}
    class="cursor-pointer max-xl:flex max-xl:h-10 max-xl:w-10 max-xl:items-center max-xl:justify-center"
    class:opacity-35={isLastEbd || isDisabled}
    disabled={isDisabled}
    aria-label="Nächstes EBD"
  >
    <IconArrow orientation="rotate-180" id="nextEbd" />
  </button>
</div>
