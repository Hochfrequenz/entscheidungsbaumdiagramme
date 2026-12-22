<script lang="ts">
  import "$src/app.scss";

  import { onMount, type Snippet, untrack } from "svelte";

  import { initAnalytics } from "#lib/analytics.ts";
  import { Footer } from "#lib/components/index.ts";
  import { goto } from "$app/navigation";
  import { resolve } from "$app/paths";
  import { page } from "$app/state";
  import auth from "$src/auth/authService";
  import { isAuthenticated, loginError } from "$src/store";

  let { children }: { children?: Snippet } = $props();

  let isLoading = $state(true);

  // Reachable without login. The site uses trailingSlash = "always", but accept both forms.
  function isPublicPath(pathname: string): boolean {
    return (
      pathname === resolve("/") ||
      pathname === resolve("mcp-info/") ||
      pathname === resolve("/mcp-info") ||
      pathname === resolve("reichweitenmessung/") ||
      pathname === resolve("/reichweitenmessung")
    );
  }

  function sendToLandingPage() {
    const { pathname, search, hash } = window.location;
    if (!isPublicPath(pathname)) {
      auth.rememberReturnTo(pathname + search + hash);
    }
    goto(resolve("/"));
  }

  // Runs after a failed return too: a used or bogus code= must not stay in the URL.
  function finishLoginReturn(failed: boolean) {
    if (failed) {
      loginError.set("return");
    }
    window.history.replaceState({}, document.title, window.location.pathname);
  }

  onMount(async () => {
    // Independent of login, and a no-op unless APP_UMAMI_WEBSITE_ID is set at runtime.
    try {
      initAnalytics();
    } catch (e) {
      console.error(e);
    }

    let returnTo: string | undefined;
    // True while a return from the login provider still has to be dealt with.
    let returnPending =
      window.location.search.includes("code=") ||
      window.location.search.includes("state=");
    try {
      await auth.createClient();

      if (returnPending) {
        const result = await auth.handleRedirectCallback();
        returnPending = false;
        finishLoginReturn(!result.ok);
        returnTo = result.ok ? result.returnTo : undefined;
      }

      await auth.checkAuth();
    } catch (e) {
      // A failed auth init counts as logged out: the guard still protects private routes, and
      // public pages render instead of hanging on "Loading...".
      console.error(e);
      if (returnPending) {
        finishLoginReturn(true);
      }
    } finally {
      isLoading = false;
    }

    if (returnTo && $isAuthenticated) {
      try {
        await goto(returnTo, { replace: true });
      } catch {
        // kit 3's goto rejects paths that match no route; let the server answer those (404 page).
        window.location.replace(returnTo);
      }
    }

    isAuthenticated.subscribe((value: boolean) => {
      if (!value && !isLoading && !isPublicPath(page.url.pathname)) {
        sendToLandingPage();
      }
    });
  });

  $effect(() => {
    if (!$isAuthenticated && !isLoading && !isPublicPath(page.url.pathname)) {
      untrack(sendToLandingPage);
    }
  });

  const isEbdRoute = $derived(page.url.pathname.startsWith(resolve("/ebd")));
</script>

{#if isLoading}
  <div class="flex items-center justify-center h-screen">
    <p>Loading...</p>
  </div>
{:else}
  <!-- /ebd is a fixed-height shell from xl up only; below it scrolls as a normal document. -->
  <div
    class="flex flex-col {isEbdRoute
      ? 'max-xl:min-h-screen xl:h-screen'
      : 'min-h-screen'}"
  >
    <!-- Below xl the filter overlay of the header menu is wider than the screen: clip it sideways. -->
    <main
      class="flex-grow flex flex-col {isEbdRoute
        ? 'max-xl:overflow-x-clip xl:overflow-hidden'
        : ''}"
    >
      {@render children?.()}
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
