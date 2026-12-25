<script lang="ts">
  import { getContext, onDestroy, onMount } from "svelte";
  import { readable } from "svelte/store";

  import { IconLogout } from "#lib/components/index.ts";
  import {
    HEADER_MENU_CLOSES,
    type HeaderMenuCloses,
  } from "#lib/header-menu.ts";
  import auth from "$src/auth/authService";
  import { isLoginReturn } from "$src/auth/loginReturn";
  import { isAuthenticated } from "$src/store";

  export let background = "bg-secondary";
  export let textColor = "text-black/70";

  onMount(async () => {
    if (isLoginReturn(window.location.search)) {
      await auth.handleRedirectCallback();
      // history.state is the router's, see removeLoginParameters in +layout.svelte
      window.history.replaceState(
        window.history.state,
        document.title,
        window.location.pathname,
      );
    }

    await auth.checkAuth();
  });

  let logoutFailed = false;
  let logoutButton: HTMLButtonElement | null;

  // Closing the menu dismisses the message, so that it does not come back outdated. A window
  // narrowed onto the closed menu only hides it: it may not have been read yet.
  const menuCloses =
    getContext<HeaderMenuCloses | undefined>(HEADER_MENU_CLOSES) ?? readable(0);
  onDestroy(menuCloses.subscribe(() => (logoutFailed = false)));

  async function logout() {
    // taken away first, so that a second failure is announced again
    logoutFailed = false;
    logoutFailed = !(await auth.logout());
  }

  function closeMessage() {
    logoutFailed = false;
    logoutButton?.focus({ preventScroll: true });
  }
</script>

<div class="flex items-center gap-4">
  {#if $isAuthenticated}
    <button
      bind:this={logoutButton}
      on:click={logout}
      class="
        flex
        items-center
        gap-2
        rounded-full
        {background}
        {textColor}
        text-[16px]
        justify-center
        h-12
        shrink-0
        py-3
        w-12
        px-0
        hdrwords:w-auto
        hdrwords:px-5
        max-xl:w-full
        ring-1
        ring-black/5"
      aria-label="Abmelden"
      title="Abmelden"
    >
      <span class="hidden hdrwords:inline">Abmelden</span>
      <IconLogout />
      <!-- in the menu the word follows the icon, like in the other rows -->
      <span class="xl:hidden">Abmelden</span>
    </button>
  {/if}
</div>

{#if logoutFailed}
  <!-- fixed: the header row has no room for a sentence. It grows upwards, so it is capped to the
       screen and scrolls; the padding stops growing with the text size, the words need the room. -->
  <div
    role="alert"
    class="fixed inset-x-[min(1rem,16px)] bottom-4 z-50 mx-auto max-h-[calc(100dvh-2rem)] max-w-md overflow-y-auto overscroll-contain break-words rounded-lg bg-white p-[min(1rem,16px)] text-sm text-red-800 shadow-lg ring-1 ring-black/10"
  >
    <button
      type="button"
      aria-label="Meldung schließen"
      class="sticky top-0 float-right ml-2 flex h-10 w-10 items-center justify-center rounded bg-white text-xl text-black/70 hover:bg-gray-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-black/70"
      on:click={closeMessage}
    >
      ×
    </button>
    <p>
      Abmelden hat nicht geklappt, du bist noch angemeldet. Bitte erlaube der
      Seite den Browserspeicher und versuche es noch einmal. Website-Daten zu
      löschen meldet dich hier ab, aber vielleicht nicht beim Anmeldedienst
      (wichtig an gemeinsam genutzten Rechnern).
    </p>
  </div>
{/if}
