<script lang="ts">
  import { base } from "$app/paths";

  const mcpUrl = "https://ebd.hochfrequenz.app/mcp";
  const claudeCodeCommand = `claude mcp add --transport http ebd ${mcpUrl}`;

  const tools: { name: string; description: string }[] = [
    {
      name: "list_format_versions",
      description:
        "Alle bekannten Formatversionen (FV); markiert die heute gültige („current“) und die neueste („latest“).",
    },
    {
      name: "list_ebds",
      description:
        "EBDs einer Formatversion kompakt auflisten, filterbar nach Kapitel und Rolle.",
    },
    {
      name: "find_ebds_by_pruefidentifikator",
      description: "Alle EBDs zu einem Prüfidentifikator (z. B. 55003).",
    },
    {
      name: "search_ebds",
      description:
        "Volltextsuche über Name, Prüffragen, Ergebnis-Codes und Hinweise der EBDs.",
    },
    {
      name: "get_result_code",
      description:
        "Wo kommt der Ergebnis-Code A04 in EBD E_0622 vor? Mit Prüffrage und Pfad(en) dorthin.",
    },
    {
      name: "get_ebd",
      description:
        "Ein EBD abrufen: Übersicht, einzelner Prüfschritt oder (auf Wunsch) vollständig.",
    },
    {
      name: "explain_ebd_outcomes",
      description:
        "Was-wäre-wenn: Welche Ergebnis-Codes bleiben erreichbar, wenn Antworten einzelner Prüfschritte feststehen?",
    },
  ];

  const neighbours: { name: string; description: string }[] = [
    {
      name: "ahb-tabellen",
      description: "Anwendungshandbücher (AHB) und Prüfidentifikatoren",
    },
    {
      name: "ahbicht-functions",
      description: "Auswertung von Bedingungen wie [931]",
    },
    {
      name: "fristenkalender-functions",
      description: "Fristen und Fristenkalender",
    },
  ];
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
      Website zu öffnen. Der Server ist nur lesend und wie diese Website kostenfrei
      nutzbar. Du musst dich lediglich anmelden.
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
      Was du damit tun kannst
    </h3>
    <p class="leading-relaxed mb-2">
      Der Server stellt sieben Werkzeuge bereit. Dein KI-Assistent wählt selbst,
      welches er braucht:
    </p>
    <ul class="space-y-2">
      {#each tools as tool}
        <li>
          <code class="font-mono text-sm">{tool.name}</code>
          <span class="block text-sm opacity-80">{tool.description}</span>
        </li>
      {/each}
    </ul>
    <p class="text-sm mt-3 opacity-70">
      Ohne Angabe einer Formatversion gilt die heute gültige, nicht die neueste.
      Jede Antwort nennt die verwendete Formatversion.
    </p>

    <h3 class="font-semibold uppercase tracking-wide mt-6 mb-2">
      Weitere MCP-Server
    </h3>
    <p class="leading-relaxed mb-2">
      Zu den EBDs gehören weitere Informationen, die in eigenen MCP-Servern
      liegen:
    </p>
    <ul class="list-disc list-outside pl-5 space-y-1 marker:text-primary">
      {#each neighbours as neighbour}
        <li>
          <strong>{neighbour.name}</strong>: {neighbour.description}
        </li>
      {/each}
    </ul>

    <div class="mt-8 pt-4 border-t-2 border-dashed border-primary">
      <a href="{base}/" class="text-sm hover:underline">
        ← Zurück zur Startseite
      </a>
    </div>
  </div>
</section>
