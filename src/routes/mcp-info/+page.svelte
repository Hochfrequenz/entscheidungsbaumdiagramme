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
        "Alle Wege zu einem Code: Wo kommt der Ergebnis-Code A04 in EBD E_0622 vor? Mit Prüffrage und Pfad(en) dorthin.",
    },
    {
      name: "get_ebd",
      description:
        "Der Entscheidungsbaum: Übersicht, alle Prüffragen, einzelner Prüfschritt oder (auf Wunsch) vollständig – auf Wunsch gefiltert nach feststehenden Antworten (z. B. „Einspeiser“).",
    },
    {
      name: "explain_ebd_outcomes",
      description:
        "Gezielte Was-wäre-wenn-Frage: Kann mich der Ergebnis-Code A04 überhaupt treffen, wenn ich Einspeiser bin?",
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
    <p class="leading-relaxed mt-3">
      Beispiel: „Ich bin Einspeiser – welche Ablehnungsgründe von E_0622 können
      mich treffen?“ Der Assistent setzt dann die feststehende Antwort „Nein“
      auf die Frage nach einer verbrauchenden oder ruhenden Marktlokation und
      bekommt nur den Teil des Baums, der für dich gilt. Annahmen trifft er nur
      für feststehende Rahmenbedingungen (Art der Marktlokation, Rolle,
      Anlagentyp), nie für Fristen oder Prüfungen der einzelnen Nachricht; im
      Zweifel fragt er nach.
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
