<script lang="ts">
  import { onMount, tick } from "svelte";

  import { beforeNavigate } from "$app/navigation";
  import { base } from "$app/paths";
  import { CopyButton } from "$lib/components";
  import { buildMcpPanel } from "$lib/mcp-panel";

  export let selectedEbd = "";

  const LABEL = "Mit KI-Agent verbinden";
  const FOCUSABLE =
    'a[href],button,input,select,textarea,summary,[tabindex]:not([tabindex="-1"])';
  const linkClass =
    "rounded underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-black/70";

  let open = false;
  let root: HTMLDivElement;
  let button: HTMLButtonElement;
  let panelId = "mcp-panel";
  // Evaluated when the panel opens (the MaKo-Prozesse gate depends on the date).
  let now = new Date();
  let location: { hostname: string; origin: string } = {
    hostname: "",
    origin: "",
  };
  onMount(() => {
    location = {
      hostname: window.location.hostname,
      origin: window.location.origin,
    };
  });

  $: content = buildMcpPanel({ selectedEbd, now, location });

  function toggle() {
    if (!open) now = new Date();
    open = !open;
  }

  function closeToButton() {
    open = false;
    button?.focus();
  }

  // Any in-app navigation closes the panel.
  beforeNavigate(() => {
    open = false;
  });

  function onKeydown(e: KeyboardEvent) {
    if (open && e.key === "Escape") {
      e.preventDefault();
      closeToButton();
    }
  }

  // Focus moving on to something outside closes it.
  function onFocusout(e: FocusEvent) {
    if (
      open &&
      e.relatedTarget instanceof Node &&
      !root.contains(e.relatedTarget)
    ) {
      open = false;
    }
  }

  // A press outside closes it. A press on a control keeps its claim on the focus, plain content
  // hands the focus back to the control.
  function onPointerdown(e: PointerEvent) {
    if (!open) return;
    const target = e.target instanceof Element ? e.target : null;
    if (target && root.contains(target)) return;
    open = false;
    if (target?.closest(FOCUSABLE)) return;
    tick().then(() => button?.focus());
  }
</script>

<svelte:window on:pointerdown={onPointerdown} />

<!-- svelte-ignore a11y-no-static-element-interactions -->
<div
  bind:this={root}
  class="relative shrink-0 self-center"
  on:keydown={onKeydown}
  on:focusout={onFocusout}
>
  <button
    bind:this={button}
    type="button"
    aria-expanded={open}
    aria-controls={panelId}
    aria-label={LABEL}
    title={LABEL}
    on:click={toggle}
    class="flex h-8 w-8 items-center justify-center rounded-full bg-secondary text-sm font-medium text-black/70 ring-1 ring-black/5 hover:ring-black/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black/70 mcpword:w-auto mcpword:gap-2 mcpword:px-3"
  >
    <img
      src="{base}/companystylesheet/icons/ai.svg"
      alt=""
      aria-hidden="true"
      width="14"
      height="14"
      class="h-3.5 w-3.5"
    />
    <span class="sr-only mcpword:not-sr-only">MCP</span>
  </button>
  <div
    id={panelId}
    role="dialog"
    aria-label={LABEL}
    hidden={!open}
    class="fixed inset-x-4 top-16 z-30 space-y-3 rounded-lg border border-black/10 bg-white p-3 text-black/70 shadow-lg sm:absolute sm:inset-x-auto sm:right-0 sm:top-full sm:mt-2 sm:w-[26rem]"
  >
    <div class="flex items-center gap-3">
      <code class="min-w-0 flex-1 break-all font-mono text-xs"
        >{content.url}</code
      >
      <CopyButton text={content.url} />
    </div>
    <div class="flex items-center gap-3">
      <p class="min-w-0 flex-1 text-sm">{content.question}</p>
      <CopyButton text={content.question} />
    </div>
    <nav aria-label="MCP-Server der Familie" class="flex gap-3 text-xs">
      <p class="min-w-0 flex-1">
        {#each content.family as e, i (e.slug)}
          {#if i > 0}<span aria-hidden="true">{" · "}</span>{/if}
          {#if e.isOwn}
            <span aria-current="page" class="font-semibold">{e.label}</span>
          {:else}
            <a
              href={e.infoUrl}
              target="_blank"
              rel="noopener noreferrer"
              class={linkClass}>{e.label}</a
            >
          {/if}
        {/each}
      </p>
      <a
        href="{base}/mcp-info/"
        target="_blank"
        rel="noopener noreferrer"
        class="shrink-0 self-end font-medium {linkClass}">Einrichten →</a
      >
    </nav>
  </div>
</div>
