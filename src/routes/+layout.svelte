<script lang="ts">
  import "$src/app.scss";

  import { onMount } from "svelte";

  import { goto } from "$app/navigation";
  import { base } from "$app/paths";
  import { page } from "$app/stores";
  import { initAnalytics } from "$lib/analytics";
  import { Footer } from "$lib/components";
  import auth from "$src/auth/authService";
  import { isAuthenticated } from "$src/store";

  let isLoading = true;

  // Reachable without login. The site uses trailingSlash = "always", but accept both forms.
  function isPublicPath(pathname: string): boolean {
    return (
      pathname === `${base}/` ||
      pathname === `${base}/mcp-info/` ||
      pathname === `${base}/mcp-info` ||
      pathname === `${base}/reichweitenmessung/` ||
      pathname === `${base}/reichweitenmessung`
    );
  }

  function sendToLandingPage() {
    const { pathname, search, hash } = window.location;
    if (!isPublicPath(pathname)) {
      auth.rememberReturnTo(pathname + search + hash);
    }
    goto(`${base}/`);
  }

  onMount(async () => {
    // Independent of login, and a no-op unless APP_UMAMI_WEBSITE_ID is set at runtime.
    try {
      initAnalytics();
    } catch (e) {
      console.error(e);
    }

    let returnTo: string | undefined;
    try {
      await auth.createClient();

      if (
        window.location.search.includes("code=") ||
        window.location.search.includes("state=")
      ) {
        returnTo = await auth.handleRedirectCallback();
        window.history.replaceState(
          {},
          document.title,
          window.location.pathname,
        );
      }

      await auth.checkAuth();
    } catch (e) {
      // A failed auth init counts as logged out: the guard still protects private routes, and
      // public pages render instead of hanging on "Loading...".
      console.error(e);
    } finally {
      isLoading = false;
    }

    if (returnTo && $isAuthenticated) {
      await goto(returnTo, { replaceState: true });
    }

    isAuthenticated.subscribe((value: boolean) => {
      if (!value && !isLoading && !isPublicPath($page.url.pathname)) {
        sendToLandingPage();
      }
    });
  });

  $: if (!$isAuthenticated && !isLoading && !isPublicPath($page.url.pathname)) {
    sendToLandingPage();
  }

  $: isEbdRoute = $page.url.pathname.startsWith(`${base}/ebd`);
</script>

{#if isLoading}
  <div class="flex items-center justify-center h-screen">
    <p>Loading...</p>
  </div>
{:else}
  <div
    class="flex flex-col"
    class:min-h-screen={!isEbdRoute}
    class:h-screen={isEbdRoute}
  >
    <main class="flex-grow flex flex-col" class:overflow-hidden={isEbdRoute}>
      <slot />
    </main>
    {#if !isEbdRoute}
      <Footer />
    {/if}
  </div>
{/if}

<style>
  :global(body) {
    margin: 0;
    padding: 0;
    font-family: "Roboto", sans-serif;
  }
</style>
