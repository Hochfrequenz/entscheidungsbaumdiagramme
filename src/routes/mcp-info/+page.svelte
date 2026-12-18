<script lang="ts">
  import { CodeBlock, CopyButton, Tabs } from "#lib/components/index.ts";
  import {
    CURSOR_CLIENT_ID,
    GEMINI_CLIENT_ID,
    GEMINI_REDIRECT_URI,
    MCP_FAMILY,
    OWN_SLUG,
  } from "#lib/mcp-family.ts";
  import { ownMcpUrl, PROD_MCP_URL } from "#lib/mcp-own-url.ts";
  import { MCP_INFO_QUESTIONS } from "#lib/mcp-questions.ts";
  import { browser } from "$app/env";
  import { resolve } from "$app/paths";

  // The URL of the host this page is served from, see `ownMcpUrl` (prod outside *.hochfrequenz.app).
  const mcpUrl = browser ? ownMcpUrl(window.location) : PROD_MCP_URL;

  // Only clients verified with the real client against our Auth0 tenant are listed (ADR-0030,
  // Hochfrequenz/hf-apps-collection); one server is enough.
  // Add one only after verifying it.
  // Codex verified on 2026-12-15 with Codex 0.177.4, Hochfrequenz/ahbicht-functions#818.
  // Cursor: verified on 2026-12-16 with Cursor 3.35.4 against AHB-Tabellen, Hochfrequenz/hf-apps-collection#111.
  // Gemini CLI: verified on 2026-12-17 with Gemini CLI 0.74.0 against AHB-Tabellen, Hochfrequenz/hf-apps-collection#110.
  const linkClass = "font-medium underline hover:no-underline";
  const docs: Record<string, string> = {
    claude:
      "https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp",
    "claude-code": "https://code.claude.com/docs/en/mcp",
    vscode: "https://code.visualstudio.com/docs/copilot/chat/mcp-servers",
    opencode: "https://opencode.ai/docs/mcp-servers/",
    codex: "https://developers.openai.com/codex/mcp",
    cursor: "https://cursor.com/docs/mcp",
    gemini: "https://geminicli.com/docs/tools/mcp-server/",
  };
  const clientTabs = [
    { id: "claude", label: "Claude" },
    { id: "claude-code", label: "Claude Code" },
    { id: "vscode", label: "VS Code" },
    { id: "opencode", label: "opencode" },
    { id: "codex", label: "Codex" },
    { id: "cursor", label: "Cursor" },
    { id: "gemini", label: "Gemini CLI" },
  ];

  const claudeCodeCommand = `claude mcp add --transport http ${OWN_SLUG} ${mcpUrl}`;
  const familyClaudeCode = MCP_FAMILY.map(
    (e) => `claude mcp add --transport http ${e.slug} ${e.mcpUrl}`,
  ).join("\n");
  // Codex differs: its client identification is tied to the exact URL and only the production
  // URL is registered, so this block shows PROD_MCP_URL on every environment.
  const codexCommands = `codex mcp add ${OWN_SLUG} --url ${PROD_MCP_URL}\ncodex mcp login ${OWN_SLUG}`;
  const familyCodex = MCP_FAMILY.map(
    (e) => `codex mcp add ${e.slug} --url ${e.mcpUrl}`,
  ).join("\n");
  // Cursor, like Codex, always gets the production URLs (also on stage and preview): the client
  // id is only confirmed for the production servers.
  const cursorAuth = { CLIENT_ID: CURSOR_CLIENT_ID };
  const ownCursor = JSON.stringify(
    { mcpServers: { [OWN_SLUG]: { url: PROD_MCP_URL, auth: cursorAuth } } },
    null,
    2,
  );
  const familyCursor = JSON.stringify(
    {
      mcpServers: Object.fromEntries(
        MCP_FAMILY.map((e) => [e.slug, { url: e.mcpUrl, auth: cursorAuth }]),
      ),
    },
    null,
    2,
  );
  // Gemini CLI, like Cursor, always gets the production URLs (also on stage and preview).
  const geminiOauth = {
    enabled: true,
    clientId: GEMINI_CLIENT_ID,
    redirectUri: GEMINI_REDIRECT_URI,
  };
  const ownGemini = JSON.stringify(
    {
      mcpServers: {
        [OWN_SLUG]: { httpUrl: PROD_MCP_URL, oauth: geminiOauth },
      },
    },
    null,
    2,
  );
  const familyGemini = JSON.stringify(
    {
      mcpServers: Object.fromEntries(
        MCP_FAMILY.map((e) => [
          e.slug,
          { httpUrl: e.mcpUrl, oauth: geminiOauth },
        ]),
      ),
    },
    null,
    2,
  );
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

    <h2 class="font-semibold uppercase tracking-wide mt-6 mb-2">Fragen</h2>
    <ul class="space-y-2" data-testid="fragen">
      {#each MCP_INFO_QUESTIONS as q (q)}
        <li
          class="flex items-center gap-2 rounded-xl bg-white border border-primary px-3 py-1"
        >
          <span class="flex-1 min-w-0 text-sm break-words">{q}</span>
          <div class="flex-none"><CopyButton text={q} /></div>
        </li>
      {/each}
    </ul>

    <h2 class="font-semibold uppercase tracking-wide mt-6 mb-2">
      Server-Adresse
    </h2>
    <CodeBlock text={mcpUrl} wrap />
    <p class="text-sm mt-2 opacity-70">
      Beim ersten Verbinden öffnet sich eine Anmeldung mit deinem Konto für
      diese App.
    </p>

    <h2 class="font-semibold uppercase tracking-wide mt-6 mb-2">Einrichtung</h2>
    <Tabs tabs={clientTabs} name="einrichtung" label="Einrichtung" let:active>
      {#if active === "claude"}
        <p>
          In Claude (claude.ai oder Claude Desktop) unter Einstellungen →
          Konnektoren einen benutzerdefinierten Konnektor hinzufügen und diese
          Adresse eintragen:
        </p>
        <div
          class="mt-2 flex items-center gap-2 rounded-xl bg-white border border-primary px-3 py-1"
        >
          <code class="flex-1 min-w-0 font-mono text-sm break-all">
            {mcpUrl}
          </code>
          <div class="flex-none"><CopyButton text={mcpUrl} /></div>
        </div>
      {:else if active === "claude-code"}
        <CodeBlock text={claudeCodeCommand} wrap />
        <p class="text-sm mt-1 opacity-70">
          Danach im Claude-Prompt <code class="font-mono">/mcp</code> öffnen und „Authenticate“
          wählen (öffnet das Login-Fenster).
        </p>
      {:else if active === "vscode"}
        <p class="text-sm mb-1 opacity-70">
          In <code class="font-mono">.vscode/mcp.json</code> eintragen:
        </p>
        <CodeBlock text={ownVsCode} />
      {:else if active === "codex"}
        <CodeBlock text={codexCommands} />
        <p class="text-sm mt-1 opacity-70">
          Die Adresse genau so eingeben, wie angezeigt, ohne abschließenden
          Schrägstrich: Codex leitet daraus seine Client-Kennung ab.
        </p>
      {:else if active === "cursor"}
        <p class="text-sm mb-1 opacity-70">
          In <code class="font-mono">~/.cursor/mcp.json</code> eintragen:
        </p>
        <CodeBlock text={ownCursor} />
        <p class="text-sm mt-1 opacity-70">
          Danach in den Cursor-Einstellungen unter MCP anmelden. Meldet der Chat
          trotzdem, dass die Anmeldung fehlt, dort noch einmal anmelden. Die
          Konfiguration verbindet Cursor mit dem Produktivserver.
        </p>
      {:else if active === "gemini"}
        <p class="text-sm mb-1 opacity-70">
          In <code class="font-mono">~/.gemini/settings.json</code> eintragen:
        </p>
        <CodeBlock text={ownGemini} />
        <p class="text-sm mt-1 opacity-70">
          Die Konfiguration verbindet Gemini CLI mit dem Produktivserver. Danach
          in Gemini CLI mit
          <code class="font-mono">/mcp auth {OWN_SLUG}</code> anmelden. Der
          Login muss innerhalb von 5 Minuten abgeschlossen sein. Zeigt Gemini
          CLI den Server als „Disabled“, kann das daran liegen, dass der
          aktuelle Ordner nicht als vertrauenswürdig gilt: Gemini CLI dann in
          einem vertrauenswürdigen Ordner starten. Mit
          <code class="font-mono">/permissions</code> nur Ordner freigeben, deren
          Inhalt und Konfiguration bekannt sind.
        </p>
      {:else}
        <p class="text-sm mb-1 opacity-70">
          In deine <code class="font-mono">opencode.json</code> eintragen
          (Repo-Root oder global unter
          <code class="font-mono">~/.config/opencode/opencode.json</code>):
        </p>
        <CodeBlock text={ownOpencode} />
        <p class="text-sm mt-2 mb-1 opacity-70">Danach einmalig anmelden:</p>
        <CodeBlock text={opencodeAuth} wrap />
      {/if}
      <p class="mt-3">
        <a
          class={linkClass}
          href={docs[active]}
          target="_blank"
          rel="noopener noreferrer"
        >
          Anleitung
        </a>
      </p>
    </Tabs>

    <h2 class="font-semibold uppercase tracking-wide mt-6 mb-2">Alle fünf</h2>
    <Tabs tabs={clientTabs} name="alle-fuenf" label="Alle fünf" let:active>
      {#if active === "claude"}
        <ul class="space-y-2">
          {#each MCP_FAMILY as e (e.slug)}
            <li>
              <strong>{e.displayName}</strong>
              <div
                class="flex items-center gap-2 rounded-xl bg-white border border-primary px-3 py-1"
              >
                <code class="flex-1 min-w-0 font-mono text-sm break-all">
                  {e.mcpUrl}
                </code>
                <div class="flex-none"><CopyButton text={e.mcpUrl} /></div>
              </div>
            </li>
          {/each}
        </ul>
      {:else if active === "claude-code"}
        <CodeBlock text={familyClaudeCode} />
      {:else if active === "vscode"}
        <p class="text-sm mb-1 opacity-70">
          <code class="font-mono">.vscode/mcp.json</code>
        </p>
        <CodeBlock text={familyVsCode} />
      {:else if active === "codex"}
        <CodeBlock text={familyCodex} />
      {:else if active === "cursor"}
        <p class="text-sm mb-1 opacity-70">
          <code class="font-mono">~/.cursor/mcp.json</code> für die fünf Produktivserver.
        </p>
        <CodeBlock text={familyCursor} />
      {:else if active === "gemini"}
        <p class="text-sm mb-1 opacity-70">
          <code class="font-mono">~/.gemini/settings.json</code> für die fünf Produktivserver.
        </p>
        <CodeBlock text={familyGemini} />
      {:else}
        <p class="text-sm mb-1 opacity-70">
          <code class="font-mono">opencode.json</code>
        </p>
        <CodeBlock text={familyOpencode} />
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
            rel="noopener noreferrer"
          >
            {e.label}
          </a>
        {/if}
      {/each}
    </p>

    <div class="mt-4 pt-4 border-t-2 border-dashed border-primary">
      <a href={resolve("/")} class="text-sm hover:underline">
        ← Zurück zur Startseite
      </a>
    </div>
  </div>
</section>
