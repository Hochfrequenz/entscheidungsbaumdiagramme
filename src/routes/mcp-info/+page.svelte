<script lang="ts">
  import { browser } from "$app/environment";
  import { base } from "$app/paths";
  import { CopyButton, Tabs } from "$lib/components";
  import { MCP_FAMILY, OWN_SLUG } from "$lib/mcp-family";

  const PROD_MCP_URL = "https://ebd.hochfrequenz.app/mcp";
  // Prod and stage each serve their own MCP server under /mcp on the app's hostname, so show
  // the one of the host this page is served from. Anywhere else (local dev, Azure previews)
  // has no MCP server: point at prod.
  const onOwnHost =
    browser && window.location.hostname.endsWith(".hochfrequenz.app");
  const mcpUrl = onOwnHost ? `${window.location.origin}/mcp` : PROD_MCP_URL;
  // "ebd" on prod, "ebd-stage" on stage, so both can be registered side by side
  const serverName = onOwnHost ? window.location.hostname.split(".")[0] : "ebd";

  // Only clients verified against this server belong in the tab lists below
  // (Claude, Claude Code, VS Code, opencode); verifying issue: Hochfrequenz/hf-apps-collection#72.
  const clientTabs = [
    { id: "claude", label: "Claude" },
    { id: "claude-code", label: "Claude Code" },
    { id: "vscode", label: "VS Code" },
    { id: "opencode", label: "opencode" },
  ];

  const claudeCodeCommand = `claude mcp add --transport http ${serverName} ${mcpUrl}`;
  const familyClaudeCode = MCP_FAMILY.map(
    (e) => `claude mcp add --transport http ${e.slug} ${e.mcpUrl}`,
  ).join("\n");
  const familyVsCode = JSON.stringify(
    {
      servers: Object.fromEntries(
        MCP_FAMILY.map((e) => [e.slug, { type: "http", url: e.mcpUrl }]),
      ),
    },
    null,
    2,
  );
  const familyOpencode = JSON.stringify(
    {
      $schema: "https://opencode.ai/config.json",
      mcp: Object.fromEntries(
        MCP_FAMILY.map((e) => [
          e.slug,
          { type: "remote", url: e.mcpUrl, enabled: true },
        ]),
      ),
    },
    null,
    2,
  );
  const ownVsCode = JSON.stringify(
    { servers: { [serverName]: { type: "http", url: mcpUrl } } },
    null,
    2,
  );
  const ownOpencode = JSON.stringify(
    {
      $schema: "https://opencode.ai/config.json",
      mcp: { [serverName]: { type: "remote", url: mcpUrl, enabled: true } },
    },
    null,
    2,
  );
  const opencodeAuth = `opencode mcp auth ${serverName}`;
</script>

<svelte:head>
  <title>MCP-Integration - Entscheidungsbaumdiagramme</title>
</svelte:head>

<section class="bg-primary flex-grow p-4 flex items-center justify-center">
  <div
    class="rounded-3xl bg-secondary p-6 sm:p-10 shadow-md w-full max-w-2xl text-black/70"
  >
    <h1 class="text-3xl pb-3">MCP-Integration</h1>

    <h2 class="font-semibold uppercase tracking-wide mt-6 mb-2">
      Server-Adresse
    </h2>
    <div
      class="flex items-center gap-2 rounded-xl bg-white border border-primary px-3 py-1"
    >
      <code class="font-mono text-sm overflow-x-auto flex-grow">{mcpUrl}</code>
      <CopyButton text={mcpUrl} />
    </div>
    <p class="text-sm mt-2 opacity-70">
      Beim ersten Verbinden öffnet sich eine Anmeldung mit deinem Konto für
      diese App.
    </p>

    <h2 class="font-semibold uppercase tracking-wide mt-6 mb-2">Alle fünf</h2>
    <Tabs tabs={clientTabs} name="alle-fuenf" let:active>
      {#if active === "claude"}
        <p class="mb-2 text-sm">
          Als Custom Connectors hinzufügen (Einstellungen → Konnektoren):
        </p>
        <ul class="space-y-2">
          {#each MCP_FAMILY as e (e.slug)}
            <li>
              <strong>{e.displayName}</strong>
              <div
                class="flex items-center gap-2 rounded-xl bg-white border border-primary px-3 py-1"
              >
                <code class="font-mono text-sm overflow-x-auto flex-grow"
                  >{e.mcpUrl}</code
                >
                <CopyButton text={e.mcpUrl} />
              </div>
            </li>
          {/each}
        </ul>
      {:else}
        {@const block =
          active === "claude-code"
            ? familyClaudeCode
            : active === "vscode"
              ? familyVsCode
              : familyOpencode}
        <div
          class="relative rounded-xl bg-white border border-primary px-3 py-2"
        >
          <div class="absolute top-1 right-1">
            <CopyButton text={block} />
          </div>
          <pre class="font-mono text-sm overflow-x-auto pr-8"><code
              >{block}</code
            ></pre>
        </div>
      {/if}
    </Tabs>

    <h2 class="font-semibold uppercase tracking-wide mt-6 mb-2">Einrichtung</h2>
    <Tabs tabs={clientTabs} name="einrichtung" let:active>
      {#if active === "claude"}
        <p>
          <strong>claude.ai</strong> und Claude Desktop: Einstellungen → Konnektoren
          → Custom Connector hinzufügen und die Server-Adresse als URL eintragen.
        </p>
      {:else if active === "claude-code"}
        <p class="mb-1"><strong>Claude Code</strong> (Terminal):</p>
        <div
          class="flex items-center gap-2 rounded-xl bg-white border border-primary px-3 py-1"
        >
          <code class="font-mono text-sm overflow-x-auto flex-grow"
            >{claudeCodeCommand}</code
          >
          <CopyButton text={claudeCodeCommand} />
        </div>
        <p class="text-sm mt-1 opacity-70">
          Danach im Claude-Prompt <code class="font-mono">/mcp</code> öffnen und „Authenticate“
          wählen (öffnet das Login-Fenster).
        </p>
      {:else if active === "vscode"}
        <p class="mb-1">
          In <code class="font-mono">.vscode/mcp.json</code> eintragen:
        </p>
        <div
          class="relative rounded-xl bg-white border border-primary px-3 py-2"
        >
          <div class="absolute top-1 right-1">
            <CopyButton text={ownVsCode} />
          </div>
          <pre class="font-mono text-sm overflow-x-auto pr-8"><code
              >{ownVsCode}</code
            ></pre>
        </div>
      {:else}
        <p class="mb-1">
          In die opencode-Konfiguration (<code class="font-mono"
            >opencode.json</code
          >) eintragen:
        </p>
        <div
          class="relative rounded-xl bg-white border border-primary px-3 py-2"
        >
          <div class="absolute top-1 right-1">
            <CopyButton text={ownOpencode} />
          </div>
          <pre class="font-mono text-sm overflow-x-auto pr-8"><code
              >{ownOpencode}</code
            ></pre>
        </div>
        <p class="mt-2 mb-1">Danach anmelden:</p>
        <div
          class="flex items-center gap-2 rounded-xl bg-white border border-primary px-3 py-1"
        >
          <code class="font-mono text-sm overflow-x-auto flex-grow"
            >{opencodeAuth}</code
          >
          <CopyButton text={opencodeAuth} />
        </div>
      {/if}
    </Tabs>

    <p class="mt-8 text-sm">
      {#each MCP_FAMILY as e, i (e.slug)}
        {#if i > 0}<span aria-hidden="true">{" · "}</span>{/if}
        {#if e.slug === OWN_SLUG}
          <span aria-current="page" class="font-semibold">{e.label}</span>
        {:else}
          <a
            href={e.infoUrl}
            class="underline hover:no-underline"
            target="_blank"
            rel="noopener noreferrer">{e.label}</a
          >
        {/if}
      {/each}
    </p>

    <div class="mt-4 pt-4 border-t-2 border-dashed border-primary">
      <a href="{base}/" class="text-sm hover:underline">
        ← Zurück zur Startseite
      </a>
    </div>
  </div>
</section>
