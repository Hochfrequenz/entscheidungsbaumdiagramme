<script lang="ts">
  import { getContext, onMount } from "svelte";
  import { readable } from "svelte/store";

  import { IconLogout } from "#lib/components/index.ts";
  import { HEADER_MENU_OPEN, type HeaderMenuOpen } from "#lib/header-menu.ts";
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

  // The message is hidden with the menu; closing it dismisses the message, so that it does not
  // come back outdated. From xl, and without a header, this never changes.
  const menuOpen =
    getContext<HeaderMenuOpen | undefined>(HEADER_MENU_OPEN) ?? readable(false);
  $: if (!$menuOpen) logoutFailed = false;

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
  <!-- fixed: the header row has no room for a sentence -->
  <div
    role="alert"
    class="fixed inset-x-4 bottom-4 z-50 mx-auto flex max-w-md items-start gap-2 rounded-lg bg-white p-4 text-sm text-red-800 shadow-lg ring-1 ring-black/10"
  >
    <p class="min-w-0 flex-1">
      Abmelden hat nicht geklappt, du bist noch angemeldet. Bitte erlaube der
      Seite den Browserspeicher und versuche es noch einmal. Website-Daten zu
      löschen meldet dich hier ab, aber vielleicht nicht beim Anmeldedienst
      (wichtig an gemeinsam genutzten Rechnern).
    </p>
    <button
      type="button"
      aria-label="Meldung schließen"
      class="flex h-10 w-10 shrink-0 items-center justify-center rounded text-xl text-black/70 hover:bg-gray-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-black/70"
      on:click={closeMessage}
    >
      ×
    </button>
  </div>
{/if}
