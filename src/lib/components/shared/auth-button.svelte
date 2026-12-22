<script lang="ts">
  import { onMount } from "svelte";

  import { IconLogout } from "#lib/components/index.ts";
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

  async function logout() {
    await auth.logout();
  }
</script>

<div class="flex items-center gap-4">
  {#if $isAuthenticated}
    <button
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
