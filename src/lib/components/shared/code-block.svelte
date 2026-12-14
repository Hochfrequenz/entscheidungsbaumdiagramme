<script lang="ts">
  import CopyButton from "$lib/components/shared/copy-button.svelte";

  export let text: string;
  export let wrap = false;
</script>

<div
  class="flex items-start gap-2 rounded-xl bg-white border border-primary px-3 py-2"
>
  <pre
    class="flex-1 min-w-0 font-mono text-sm {wrap
      ? 'whitespace-pre-wrap break-all'
      : 'overflow-x-auto'}"><code>{text}</code></pre>
  <div class="flex-none"><CopyButton {text} /></div>
</div>
