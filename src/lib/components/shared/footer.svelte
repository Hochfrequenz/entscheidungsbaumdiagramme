<script lang="ts">
  import { onMount } from "svelte";

  import { getUmamiWebsiteId } from "#lib/analytics.ts";
  import { IconHeart, IconLogoWithText } from "#lib/components/index.ts";
  import { asset, resolve } from "$app/paths";

  let currentYear = new Date().getFullYear();

  type VersionInfo = {
    build_branch_or_tag: string;
    commit_hash: string;
    build_date: string;
  };
  let versionInfo: VersionInfo | null = null;

  // The Reichweitenmessung link only exists when Umami is switched on (APP_UMAMI_WEBSITE_ID).
  let umamiConfigured = false;

  onMount(async () => {
    umamiConfigured = Boolean(getUmamiWebsiteId());
    const response = await fetch(asset("version.json"));
    const data: VersionInfo = await response.json();
    versionInfo = data;
  });
</script>

<footer class="bg-secondary px-6 py-4">
  <div class="flex items-center justify-between min-w-0">
    <div class="flex-shrink-0">
      <a href={resolve("/")} title="landingpage">
        <IconLogoWithText width={160} />
      </a>
    </div>

    <div
      class="flex-1 flex justify-center items-center text-sm text-black min-w-0 px-4 pt-0.5"
    >
      <p
        class="flex items-center flex-wrap justify-center space-x-1 text-center"
      >
        © {currentYear}
        {#if versionInfo}
          <span class="ml-1">-</span>
          <a
            href={asset("version.json")}
            class="mx-1 cursor-pointer"
            title="commit {versionInfo.commit_hash} built on {versionInfo.build_date}"
          >
            {versionInfo.build_branch_or_tag}
          </a>
        {/if}
        <span class="mx-1"> - made with </span>
        <IconHeart />
        <span class="mx-1"> by </span>
        <a class="font-bold mr-2" href="https://hochfrequenz.de">
          Hochfrequenz
        </a>
        <span class="ml-2">| powered by</span>
        <a
          class="font-mono mx-1"
          href="https://github.com/hochfrequenz/ebdamame"
        >
          <code>ebdamame</code>
        </a>
        <span> &amp; </span>
        <a
          class="font-mono ml-1 mr-2"
          href="https://github.com/hochfrequenz/rebdhuhn"
        >
          <code>rebdhuhn</code>
        </a>
        <span> | </span>
        <a class="mx-2" href={resolve("mcp-info/")}>MCP</a>
        <span> | </span>
        <a
          class="mx-2"
          target="_blank"
          href="https://www.hochfrequenz.de/datenschutz/"
        >
          Datenschutz
        </a>
        {#if umamiConfigured}
          <span> | </span>
          <a class="mx-2" href={resolve("reichweitenmessung/")}>
            Reichweitenmessung
          </a>
        {/if}
        <span> | </span>
        <a
          class="mx-2"
          target="_blank"
          href="https://www.hochfrequenz.de/impressum/"
        >
          Impressum
        </a>
      </p>
    </div>

    <div class="flex-shrink-0 w-40 hidden lg:block"></div>
  </div>
</footer>
