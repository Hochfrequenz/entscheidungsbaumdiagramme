<script lang="ts">
  import { browser } from "$app/environment";
  import { base } from "$app/paths";

  const PROD_MCP_URL = "https://ebd.hochfrequenz.app/mcp";
  // Prod and stage each serve their own MCP server under /mcp on the app's hostname, so show
  // the one of the host this page is served from. Anywhere else (local dev, Azure previews)
  // has no MCP server: point at prod.
  const onOwnHost =
    browser && window.location.hostname.endsWith(".hochfrequenz.app");
  const mcpUrl = onOwnHost ? `${window.location.origin}/mcp` : PROD_MCP_URL;
  // "ebd" on prod, "ebd-stage" on stage, so both can be registered side by side
  const serverName = onOwnHost ? window.location.hostname.split(".")[0] : "ebd";
  const claudeCodeCommand = `claude mcp add --transport http ${serverName} ${mcpUrl}`;
</script>

<svelte:head>
  <title>MCP-Integration - Entscheidungsbaumdiagramme</title>
</svelte:head>

<section class="bg-primary flex-grow p-4 flex items-center justify-center">
  <div
    class="rounded-3xl bg-secondary p-6 sm:p-10 shadow-md w-full max-w-2xl text-black/70"
  >
    <h1 class="text-3xl pb-3">MCP-Integration</h1>
    <h2 class="text-lg border-b-2 border-primary pb-3 mb-5 uppercase">
      EBDs in deinem KI-Assistenten
    </h2>

    <p class="leading-relaxed mb-4">
      Die Entscheidungsbaumdiagramme stehen zusätzlich als
      <strong>MCP-Server</strong> (Model Context Protocol) bereit. Damit kannst du
      die EBD-Daten direkt in deinem KI-Assistenten, etwa Claude, abfragen, ohne diese
      Website zu öffnen.
    </p>

    <h3 class="font-semibold uppercase tracking-wide mt-6 mb-2">
      Was du damit tun kannst
    </h3>
    <p class="leading-relaxed mb-2">
      Kurz gesagt: <strong
        >alles, was du auf dieser Website nachschlagen kannst, geht auch per MCP</strong
      >, nur eben direkt in deinem KI-Assistenten. Zum Beispiel:
    </p>
    <ul class="list-disc list-outside pl-5 space-y-1 marker:text-primary">
      <li>EBDs per Prüfidentifikator oder Name finden,</li>
      <li>einen Entscheidungsbaum Schritt für Schritt lesen,</li>
      <li>nachsehen, wo ein Ergebnis-Code vorkommt,</li>
      <li>prüfen, ob ein Ergebnis-Code dich in deiner Rolle treffen kann.</li>
    </ul>
    <p class="text-sm mt-2 opacity-70">
      Der MCP-Server ist wie diese Website kostenfrei nutzbar. Du musst dich
      lediglich anmelden.
    </p>

    <h3 class="font-semibold uppercase tracking-wide mt-6 mb-2">
      Server-Adresse
    </h3>
    <p class="leading-relaxed mb-2">
      Trage in deinem KI-Tool die folgende Adresse als Remote- bzw.
      HTTP-MCP-Server ein:
    </p>
    <pre
      class="rounded-xl bg-white border border-primary px-3 py-2 font-mono text-sm overflow-x-auto"><code
        >{mcpUrl}</code
      ></pre>
    <p class="text-sm mt-2 opacity-70">
      Beim ersten Verbinden öffnet sich ein Anmeldefenster. Melde dich dort mit
      deinem gewohnten Hochfrequenz-Konto an (dasselbe Login wie für diese
      Website).
    </p>

    <h3 class="font-semibold uppercase tracking-wide mt-6 mb-2">
      Einrichtung in deinem KI-Tool
    </h3>
    <ul class="space-y-4">
      <li>
        <strong>claude.ai</strong> und Claude Desktop: Einstellungen → Konnektoren
        → Custom Connector hinzufügen und die Server-Adresse als URL eintragen.
      </li>
      <li>
        <strong>Claude Code</strong> (Terminal):
        <pre
          class="mt-1 rounded-xl bg-white border border-primary px-3 py-2 font-mono text-sm overflow-x-auto"><code
            >{claudeCodeCommand}</code
          ></pre>
        <p class="text-sm mt-1 opacity-70">
          Danach im Claude-Prompt <code class="font-mono">/mcp</code> öffnen und „Authenticate“
          wählen (öffnet das Login-Fenster).
        </p>
      </li>
    </ul>

    <h3 class="font-semibold uppercase tracking-wide mt-6 mb-2">
      Weitere MCP-Server
    </h3>
    <p class="leading-relaxed">
      <a
        href="https://ahb-tabellen.hochfrequenz.app/mcp-integration"
        class="underline hover:no-underline"
        target="_blank"
        rel="noopener noreferrer">AHB-Tabellen</a
      >,
      <a
        href="https://bedingungsbaum.hochfrequenz.app/mcp-info"
        class="underline hover:no-underline"
        target="_blank"
        rel="noopener noreferrer">Bedingungsbaum</a
      >
      und
      <a
        href="https://fristenkalender.hochfrequenz.app/mcp-integration/"
        class="underline hover:no-underline"
        target="_blank"
        rel="noopener noreferrer">Fristenkalender</a
      >
      haben eigene MCP-Server. Dort steht jeweils, wie du sie einbindest.
    </p>

    <div class="mt-8 pt-4 border-t-2 border-dashed border-primary">
      <a href="{base}/" class="text-sm hover:underline">
        ← Zurück zur Startseite
      </a>
    </div>
  </div>
</section>
