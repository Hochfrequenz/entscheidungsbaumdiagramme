<script lang="ts">
  import { browser } from "$app/environment";
  import { base } from "$app/paths";
  import { CodeBlock, Tabs } from "$lib/components";
  import { MCP_FAMILY, OWN_SLUG } from "$lib/mcp-family";

  const PROD_MCP_URL = "https://ebd.hochfrequenz.app/mcp";
  // Prod and stage each serve their own MCP server under /mcp on the app's hostname, so show
  // the one of the host this page is served from. Anywhere else (local dev, Azure previews)
  // has no MCP server: point at prod.
  const onOwnHost =
    browser && window.location.hostname.endsWith(".hochfrequenz.app");
  const mcpUrl = onOwnHost ? `${window.location.origin}/mcp` : PROD_MCP_URL;

  // Only clients verified against this server belong in the tab lists below
  // (Claude, Claude Code, VS Code, opencode); verifying issue: Hochfrequenz/hf-apps-collection#72.
  const linkClass = "font-medium underline hover:no-underline";
  const docs = {
    claude:
      "https://modelcontextprotocol.io/docs/tutorials/use-remote-mcp-server",
    claudeCode: "https://code.claude.com/docs/en/mcp",
    vscode: "https://code.visualstudio.com/docs/copilot/chat/mcp-servers",
    opencode: "https://opencode.ai/docs/mcp-servers/",
  };
  const clientTabs = [
    { id: "claude", label: "Claude" },
    { id: "claude-code", label: "Claude Code" },
    { id: "vscode", label: "VS Code" },
    { id: "opencode", label: "opencode" },
  ];

  const familyClaude = MCP_FAMILY.map(
    (e) => `${e.displayName}: ${e.mcpUrl}`,
  ).join("\n");
  const claudeCodeCommand = `claude mcp add --transport http ${OWN_SLUG} ${mcpUrl}`;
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
    { servers: { [OWN_SLUG]: { type: "http", url: mcpUrl } } },
    null,
    2,
  );
  const ownOpencode = JSON.stringify(
    {
      $schema: "https://opencode.ai/config.json",
      mcp: { [OWN_SLUG]: { type: "remote", url: mcpUrl, enabled: true } },
    },
    null,
    2,
  );
  const opencodeAuth = `opencode mcp auth ${OWN_SLUG}`;
</script>

<svelte:head>
  <title>MCP-Integration - Entscheidungsbaumdiagramme</title>
</svelte:head>

<section class="bg-primary flex-grow p-4 flex items-center justify-center">
  <div
    class="rounded-3xl bg-secondary p-6 sm:p-10 shadow-md w-full max-w-2xl min-w-0 text-black/70"
  >
    <h1 class="text-3xl pb-3">MCP-Integration</h1>

    <h2 class="font-semibold uppercase tracking-wide mt-6 mb-2">
      Server-Adresse
    </h2>
    <CodeBlock text={mcpUrl} wrap />
    <p class="text-sm mt-2 opacity-70">
      Beim ersten Verbinden öffnet sich eine Anmeldung mit deinem Konto für
      diese App.
    </p>

    <h2 class="font-semibold uppercase tracking-wide mt-6 mb-2">Alle fünf</h2>
    <Tabs tabs={clientTabs} name="alle-fuenf" let:active>
      <CodeBlock
        text={active === "claude"
          ? familyClaude
          : active === "claude-code"
            ? familyClaudeCode
            : active === "vscode"
              ? familyVsCode
              : familyOpencode}
      />
    </Tabs>

    <h2 class="font-semibold uppercase tracking-wide mt-6 mb-2">Einrichtung</h2>
    <Tabs tabs={clientTabs} name="einrichtung" let:active>
      {#if active === "claude"}
        <a
          class={linkClass}
          href={docs.claude}
          target="_blank"
          rel="noopener noreferrer"
          >Claude (claude.ai &amp; Claude Desktop, „Custom Connectors“)</a
        >
        <p class="mt-1">
          Einstellungen → Konnektoren → Custom Connector hinzufügen und die
          Server-Adresse als URL eintragen.
        </p>
      {:else if active === "claude-code"}
        <a
          class={linkClass}
          href={docs.claudeCode}
          target="_blank"
          rel="noopener noreferrer">Claude Code (Terminal)</a
        >
        <div class="mt-1"><CodeBlock text={claudeCodeCommand} wrap /></div>
        <p class="text-sm mt-1 opacity-70">
          Danach im Claude-Prompt <code class="font-mono">/mcp</code> öffnen und „Authenticate“
          wählen (öffnet das Login-Fenster).
        </p>
      {:else if active === "vscode"}
        <a
          class={linkClass}
          href={docs.vscode}
          target="_blank"
          rel="noopener noreferrer">GitHub Copilot in VS Code</a
        >
        <p class="text-sm mt-1 opacity-70">
          In <code class="font-mono">.vscode/mcp.json</code> (oder die
          <code class="font-mono">mcp.json</code> des Benutzers) eintragen:
        </p>
        <div class="mt-1"><CodeBlock text={ownVsCode} /></div>
      {:else}
        <a
          class={linkClass}
          href={docs.opencode}
          target="_blank"
          rel="noopener noreferrer">opencode</a
        >
        <p class="text-sm mt-1 opacity-70">
          In deine <code class="font-mono">opencode.json</code> eintragen
          (Repo-Root oder global unter
          <code class="font-mono">~/.config/opencode/opencode.json</code>):
        </p>
        <div class="mt-1"><CodeBlock text={ownOpencode} /></div>
        <p class="text-sm mt-2 opacity-70">Danach einmalig anmelden:</p>
        <div class="mt-1"><CodeBlock text={opencodeAuth} wrap /></div>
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
