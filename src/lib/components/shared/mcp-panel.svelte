<script lang="ts">
  import { onMount, tick } from "svelte";

  import { CopyButton } from "#lib/components/index.ts";
  import { HEADER_BUTTON } from "#lib/header-button.ts";
  import { buildMcpPanel } from "#lib/mcp-panel.ts";
  import { beforeNavigate } from "$app/navigation";
  import { asset, resolve } from "$app/paths";

  export let selectedEbd = "";

  // Says "MCP" first: the button shows that word at most widths (WCAG 2.5.3 "Label in Name").
  const LABEL = "MCP: mit KI-Agent verbinden";
  const FOCUSABLE =
    'a[href],button,input,select,textarea,summary,[tabindex]:not([tabindex="-1"])';
  const linkClass =
    "rounded underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-black/70";

  let open = false;
  let root: HTMLDivElement;
  let button: HTMLButtonElement;
  let panel: HTMLDivElement;
  let panelId = "mcp-panel";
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

  $: content = buildMcpPanel({ selectedEbd, location });

  // the page's scroll position before and after the dialog was scrolled into view
  let scrolled: { from: number; to: number } | undefined;

  async function toggle() {
    if (open) {
      open = false;
      scrollBack();
      return;
    }
    open = true;
    scrolled = undefined;
    await tick();
    // From xl nothing scrolls: the page box is fixed there and could not be scrolled back by hand.
    if (window.matchMedia("(min-width: 1280px)").matches) return;
    // low in the header menu of a short screen it would open below the screen
    const from = window.scrollY;
    panel.scrollIntoView?.({ block: "nearest" });
    scrolled = { from, to: window.scrollY };
  }

  // Only if the user has not scrolled on since. Not after a press or focus outside: the page
  // must not move under what is being used there.
  function scrollBack() {
    if (
      scrolled &&
      scrolled.to !== scrolled.from &&
      window.scrollY === scrolled.to
    ) {
      window.scrollTo(window.scrollX, scrolled.from);
    }
    scrolled = undefined;
  }

  function closeToButton() {
    open = false;
    scrollBack();
    button?.focus();
  }

  // Any in-app navigation closes the panel.
  beforeNavigate(() => {
    open = false;
  });

  // On the window, not the root: after a click on plain text in the panel the focus is on body.
  // In the capture phase, and stopping the event: the dialog is the topmost layer, so one Escape
  // closes it and nothing below (the header menu, the highlight in the diagram).
  function onKeydown(e: KeyboardEvent) {
    if (open && e.key === "Escape" && !e.defaultPrevented) {
      e.preventDefault();
      e.stopPropagation();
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
    // After the press: the mousedown that follows moves the focus to body. preventDefault would
    // stop that, but also cancel mousedown for the content, e.g. dragging a diagram.
    setTimeout(() => {
      if (document.activeElement === document.body) button?.focus();
    });
  }
</script>

<svelte:window on:pointerdown={onPointerdown} on:keydown|capture={onKeydown} />

<!-- svelte-ignore a11y-no-static-element-interactions -->
<div
  bind:this={root}
  class="relative shrink-0 self-center max-xl:self-stretch"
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
    class="{HEADER_BUTTON} w-12 px-0 mcpword:w-auto mcpword:px-5 max-xl:w-full focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-black/70"
  >
    <img
      src={asset("companystylesheet/icons/ai.svg")}
      alt=""
      aria-hidden="true"
      width="18"
      height="18"
    />
    <span class="sr-only max-xl:not-sr-only mcpword:not-sr-only">MCP</span>
  </button>
  <div
    bind:this={panel}
    id={panelId}
    role="dialog"
    aria-label={LABEL}
    hidden={!open}
    class="fixed inset-x-4 top-16 z-30 space-y-3 rounded-lg border border-black/10 bg-white p-3 text-black/70 shadow-lg sm:absolute sm:inset-x-auto sm:right-0 sm:top-full sm:mt-2 sm:w-[26rem]"
  >
    <div class="flex items-center gap-3">
      <code class="min-w-0 flex-1 break-all font-mono text-xs">
        {content.url}
      </code>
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
              class={linkClass}
            >
              {e.label}
            </a>
          {/if}
        {/each}
      </p>
      <a
        href={resolve("mcp-info/")}
        target="_blank"
        rel="noopener noreferrer"
        class="shrink-0 self-end font-medium {linkClass}"
      >
        Einrichten →
      </a>
    </nav>
  </div>
</div>
