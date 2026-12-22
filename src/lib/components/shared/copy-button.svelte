<script lang="ts">
  import { onDestroy } from "svelte";

  export let text: string;

  let copied = false;
  let timer: ReturnType<typeof setTimeout> | undefined;

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      // a failing clipboard call is ignored
      return;
    }
    copied = true;
    clearTimeout(timer);
    timer = setTimeout(() => (copied = false), 2000);
  }

  onDestroy(() => clearTimeout(timer));
</script>

<button
  type="button"
  class="inline-flex items-center justify-center w-8 h-8 rounded-lg hover:bg-primary/20 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black/70"
  aria-label={copied ? "Kopiert" : "Kopieren"}
  on:click={copy}
>
  <svg
    class="w-4 h-4"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="2"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    {#if copied}
      <path d="M5 13l4 4L19 7" />
    {:else}
      <rect x="9" y="9" width="11" height="11" rx="2" />
      <path d="M5 15V6a2 2 0 0 1 2-2h9" />
    {/if}
  </svg>
</button>
