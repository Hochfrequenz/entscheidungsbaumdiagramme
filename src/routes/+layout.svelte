<script lang="ts">
  import "$src/app.scss";

  import { onMount, type Snippet, untrack } from "svelte";

  import { initAnalytics } from "#lib/analytics.ts";
  import { Footer } from "#lib/components/index.ts";
  import { goto } from "$app/navigation";
  import { resolve } from "$app/paths";
  import { page } from "$app/state";
  import auth from "$src/auth/authService";
  import { isLoginReturn } from "$src/auth/loginReturn";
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

  // A private page is not shown to a visitor who is not logged in, also not for the moment until
  // the guard below has brought them to the start page.
  const isHidden = $derived(
    !$isAuthenticated && !isPublicPath(page.url.pathname),
  );

  function sendToLandingPage() {
    const { pathname, search, hash } = window.location;
    if (!isPublicPath(pathname)) {
      auth.rememberReturnTo(pathname + search + hash);
    }
    goto(resolve("/"));
  }

  // Runs after a failed return too: a used or bogus code= must not stay in the URL. The entry keeps
  // its state: without it SvelteKit does not render the page again on Back and Forward. Not its own
  // replaceState: that stores page.url, still with code=, on the entry.
  function removeLoginParameters() {
    window.history.replaceState(
      window.history.state,
      document.title,
      window.location.pathname,
    );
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
    let returnPending = isLoginReturn(window.location.search);
    let returnFailed = false;
    try {
      await auth.createClient();

      if (returnPending) {
        const result = await auth.handleRedirectCallback();
        returnPending = false;
        removeLoginParameters();
        returnFailed = !result.ok;
        returnTo = result.ok ? result.returnTo : undefined;
      }

      await auth.checkAuth();
    } catch (e) {
      // A failed auth init counts as logged out: the guard still protects private routes, and
      // public pages render instead of hanging on "Loading...".
      console.error(e);
      if (returnPending) {
        removeLoginParameters();
        returnFailed = true;
      }
    } finally {
      // A stale return URL (restored tab, bookmark) fails for someone who is logged in already:
      // there is nothing to tell them.
      if (returnFailed && !$isAuthenticated) {
        loginError.set("return");
      }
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

{#if isLoading || isHidden}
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
    <!-- Below xl /ebd never scrolls sideways: what is wider than the screen is clipped. -->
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
