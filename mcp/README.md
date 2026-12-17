# EBD MCP Server

Nur lesender [MCP](https://modelcontextprotocol.io)-Server für die maschinenlesbaren Entscheidungsbaumdiagramme (EBD) des BDEW.
Er liefert dieselben Daten wie die Website [ebd.hochfrequenz.app](https://ebd.hochfrequenz.app), aber direkt für KI-Assistenten.
Es gibt keine schreibenden Tools. Transport: Streamable HTTP unter `/mcp`, Authentifizierung per OAuth 2.1 (Resource Server) mit Auth0 für Kunden und/oder Microsoft Entra ID für Kollegen (Hochfrequenz-SSO), wie `ahb-tabellen`.

Eine Kurzanleitung für Endnutzer steht auf der Website unter `/mcp-info` (ohne Anmeldung lesbar).

## Tools

Ohne `format_version` gilt die heute (Europe/Berlin) gültige Formatversion (`current`), nicht die neueste. Jede Antwort nennt die verwendete FV.
`format_version` akzeptiert `FVxxxx`, `current`, `latest` (neueste bekannte, ggf. noch nicht in Kraft) oder ein Datum `YYYY-MM-DD`; leer heißt `current`.

| Tool                              | Zweck                                                                                                                                                                                     |
| --------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `list_format_versions`            | Alle bekannten Formatversionen mit `valid_from`; markiert `current` und `latest`.                                                                                                         |
| `list_ebds`                       | EBDs einer FV kompakt auflisten, filterbar nach Kapitel und Rolle, paginiert.                                                                                                             |
| `find_ebds_by_pruefidentifikator` | Alle EBDs zu einem Prüfidentifikator (z. B. `55003`).                                                                                                                                     |
| `search_ebds`                     | Volltextsuche über Name, Prüffragen, Ergebnis-Codes, Hinweise und Mehrschritt-Anweisungen.                                                                                                |
| `get_result_code`                 | Alle Wege zu einem Code: Vorkommen eines Ergebnis-Codes mit Prüffrage und Pfad(en) vom Start dorthin.                                                                                     |
| `get_ebd`                         | Der Baum: `view=summary` (Default), `view=questions` (alle Prüffragen, Einstieg für Annahmen), `view=step` (ein Schritt) oder `view=full` (groß, nur auf Wunsch); mit `assume` gefiltert. |
| `explain_ebd_outcomes`            | Gezielte Was-wäre-wenn-Frage zu bestimmten Ergebnis-Codes (`result_codes` Pflicht, 1-10): bleiben sie unter `assume` erreichbar?                                                          |

`list_ebds` und `search_ebds` liefern höchstens 100 Einträge je Aufruf.
Die Eingabegrenzen stehen im JSON-Schema der Tools (`limit` 0–100, `offset` ≥ 0, `max_routes` 0–20, Codes und Formatversion höchstens 10 Zeichen, `query` höchstens 500, Prüfidentifikator 5 Ziffern); FastMCP lehnt Verstöße ab, bevor das Tool läuft.

### Was-wäre-wenn (`assume`)

`assume` ordnet Entscheidungsschritten eine feste Antwort zu (`true` = Ja, `false` = Nein). Der Agent leitet sie aus dem fachlichen Kontext ab: nur feststehende Rahmenbedingungen (Art der Marktlokation, Rolle, Anlagentyp), nie nachrichtenabhängige Prüfungen (Fristen, Datum, Vollständigkeit); Unklares fragt er beim Nutzer nach.
Einstieg ist `get_ebd(view="questions")`; steht dieselbe Prüffrage an mehreren Schritten (Unterschiede nur in `, . ; : ! ?`, Leerraum oder Groß-/Kleinschreibung zählen nicht), nennt ein Hinweis alle Schrittnummern.
Werden solche Schritte mit unterschiedlichen Antworten angenommen, nennt ein Hinweis den Widerspruch (`get_ebd` und `explain_ebd_outcomes`); ein Fehler ist das nicht, weil derselbe Fragetext in verschiedenen Zweigen stehen kann.

Beispiel E_0622 (FV2610), Anmeldung durch einen Einspeiser: `get_ebd(ebd_code="E_0622", assume={"10": false})` (Schritt 10 „verbrauchende oder ruhende Marktlokation?“ = Nein) lässt die Schritte 15-70 entfallen; erreichbar bleiben A21, A24, A25, A27-A32, A34, A35, A44, A45, es entfallen A02, A04-A09, A37, A46, A47.
Ist es zusätzlich eine EEG-Anlage, kommen `"405": false, "605": false, "805": false` hinzu (gleiche Prüffrage „Nicht-EEG-/-KWKG-Marktlokation?“), dann entfallen auch A30, A34 und A35.
`explain_ebd_outcomes(ebd_code="E_0622", result_codes=["A04"], assume={"10": false})` beantwortet gezielt: A04 ist für den Einspeiser unerreichbar.
In `view=full` behalten angenommene Schritte beide Zeilen (gültige rebdhuhn-Zeilen); ein Hinweis nennt je angenommenem Schritt die nicht genommene Zeile, `view=step` markiert sie mit `excluded_by_assumption`.

Ohne `assume` liest der Server die Ergebnisse aus den vorberechneten `*.outcomes.json` der Daten (ab FV2510, im Image enthalten); ein Test prüft, dass sie mit dem installierten rebdhuhn übereinstimmen. Berechnet wird nur für ältere Formatversionen und für `assume`.

Die Berechnungen laufen gecacht; höchstens zwei Graph-/Was-wäre-wenn-Berechnungen gleichzeitig. Ein weiterer Aufruf wartet bis zu 30 s auf einen freien Platz und belegt dabei einen Worker-Thread; danach kommt der Fehler `busy` ("retry later").

Welche PID ein Prozess hat bzw. was eine PID enthält, beantwortet AHB-Tabellen (get_ahb, https://ahb-tabellen.hochfrequenz.app/mcp).

### Links in den Antworten

Antworten, die etwas benennen, das eine andere App anzeigen kann, tragen fertige URLs im Feld `links` (der Server baut sie aus vorhandenen Daten, ohne Abfrage; Fehler und Listen haben keine):

- `links.app`: dieses EBD in der Web-App, `{Ursprung}/ebd/?formatversion=FVxxxx&ebd=E_xxxx` (kanonischer Schlüssel und aufgelöste FV der Antwort, nie die Eingabe). In `get_ebd` (alle Views), `get_result_code` und `explain_ebd_outcomes`; sonst `null`. Der Ursprung ist die Umgebung des Servers (Host von `MCP_RESOURCE`/Audience, lokal ohne Auth `https://ebd.hochfrequenz.app`).
- `links.ahb`: Prüfidentifikator → AHB in AHB-Tabellen, `https://ahb-tabellen.hochfrequenz.app/ahb/FVxxxx/{PID}` (immer Produktion). In `get_ebd` `view=summary` je Element von `pruefidentifikatoren` (leer ohne PID oder ohne PID-Zuordnung) und in `find_ebds_by_pruefidentifikator` für die gefragte PID; sonst `{}`.
- `source.link` (Ursprungsdokument des EBD) bleibt unverändert.

Sprachkonvention: Tool- und Parameterbeschreibungen sowie Laufzeittexte (Hinweise, Fehlermeldungen in `hints`/`message`) sind englisch; fachliche Begriffe (z.B. Prüfidentifikator, Ergebnis-Code, Prüffrage), Rollenkürzel, Texte aus den Daten und deutsche Beispielanfragen bleiben deutsch.
Erwartete Fehler (unbekanntes EBD, unbekannte FV, ...) kommen als MCP-Fehlerergebnis (`isError: true`) mit `error`, `message`, `hints` und `candidates` zurück.

## Konfiguration (Umgebungsvariablen)

Kein Präfix; jeder Feldname ist die Umgebungsvariable (Groß-/Kleinschreibung egal). Siehe `src/ebd_mcp/settings.py`.

| Variable                    | Bedeutung                                                                                                            | Default        |
| --------------------------- | -------------------------------------------------------------------------------------------------------------------- | -------------- |
| `MCP_AUTH0_ISSUER_BASE_URL` | Auth0-Tenant, z. B. `https://auth.hochfrequenz.de/`                                                                  | -              |
| `MCP_AUTH0_AUDIENCE`        | Auth0-API-Identifier = kanonische MCP-URL, z. B. `https://ebd.hochfrequenz.app/mcp` (Pfad exakt `/mcp`)              | -              |
| `MCP_ENTRA_TENANT_ID`       | Entra-Tenant-GUID; daraus der Issuer `https://login.microsoftonline.com/<tenant>/v2.0`                               | -              |
| `MCP_ENTRA_AUDIENCE`        | `aud` der Entra-Access-Tokens: Client-ID (GUID) der API-App-Registrierung, nicht die `api://`-URI                    | -              |
| `MCP_ENTRA_ISSUER`          | optional: Issuer statt des aus der Tenant-ID abgeleiteten, genau `https://<host>/<Tenant-GUID>/v2.0`                 | abgeleitet     |
| `MCP_AUTH_DISABLED`         | `true`: `/mcp` ohne Authentifizierung (nur lokal; zusammen mit einer Auth0- oder Entra-Konfiguration ein Fehler)     | `false`        |
| `MCP_RESOURCE`              | RFC-9728-Resource-Wert = kanonische MCP-URL (Pfad exakt `/mcp`); Pflicht, wenn nur Entra konfiguriert ist            | Auth0-Audience |
| `MCP_ENABLE`                | `false`: nur `/healthz`, kein `/mcp`                                                                                 | `true`         |
| `EBD_DATA_DIR`              | Verzeichnis der maschinenlesbaren EBD-Daten (`FVxxxx/E_xxxx.json`; welche Formatversionen es gibt, weiß efoli)       | `/app/data`    |
| `EBD_DATA_COMMIT`           | Commit der Daten; Provenienz in jeder Tool-Antwort (`source.data_commit`) und in `/healthz` (im Image per Build-Arg) | leer           |
| `EBD_DATA_DATE`             | Datum der Daten; Provenienz in jeder Tool-Antwort (`source.data_date`) und in `/healthz` (im Image per Build-Arg)    | leer           |
| `EBD_MCP_VERSION`           | Server-Version in `serverInfo.version` (im Image per Build-Arg `VERSION` gesetzt)                                    | Paketversion   |

Auth ist Pflicht: Es muss mindestens ein Anbieter vollständig konfiguriert sein, Auth0 (`MCP_AUTH0_ISSUER_BASE_URL` und `MCP_AUTH0_AUDIENCE`), Entra (`MCP_ENTRA_TENANT_ID` oder `MCP_ENTRA_ISSUER`, dazu `MCP_ENTRA_AUDIENCE`) oder beide.
Ohne Auth startet der Server nur mit `MCP_AUTH_DISABLED=true` (nur lokal!). Der Server startet nicht, wenn

- weder ein Anbieter noch `MCP_AUTH_DISABLED=true` gesetzt ist,
- ein Anbieter nur teilweise konfiguriert ist (z. B. nur `MCP_ENTRA_TENANT_ID`),
- ein Anbieter zusammen mit `MCP_AUTH_DISABLED=true` gesetzt ist,
- nur Entra konfiguriert ist und `MCP_RESOURCE` fehlt (die Entra-Audience ist keine abrufbare URL),
- `MCP_ENTRA_TENANT_ID` keine GUID ist, der Entra-Issuer kein v2.0-Issuer `https://<host>/<Tenant-GUID>/v2.0` ist oder `MCP_ENTRA_TENANT_ID` und `MCP_ENTRA_ISSUER` verschiedene Tenants nennen,
- `MCP_ENTRA_AUDIENCE` keine GUID ist (v2-Tokens tragen als `aud` immer die Client-ID der API-App, nie die `api://`-URI oder eine Liste),
- `MCP_RESOURCE` (bzw. die Audience, aus der sie folgt) keine http(s)-URL mit dem Pfad `/mcp` ist oder, wenn Auth0 konfiguriert ist, von `MCP_AUTH0_AUDIENCE` abweicht.

Werte werden um Leerzeichen gekürzt, ein leerer Wert gilt als nicht gesetzt. Tenant- und Client-GUID sowie der Host des Issuers werden kleingeschrieben, wie Entra sie in die Tokens schreibt.

Das weicht bewusst von `ahbicht-functions` und `ahb-tabellen` ab, wo eine fehlende Auth-Konfiguration Auth stillschweigend abschaltet: Eine vergessene Variable soll den Endpunkt nicht öffnen.
Das gilt auch für `MCP_ENABLE=false` (nur `/healthz`): Auch dann ist eine Auth-Konfiguration oder `MCP_AUTH_DISABLED=true` nötig.

Ein Token wird anhand seines `iss` dem passenden Anbieter zugeordnet und dort vollständig geprüft: Signatur (JWKS des Anbieters), `iss`, `aud`, `exp` (ein Token ohne `exp` wird abgelehnt). Ein unbekannter Issuer oder eine fehlgeschlagene Prüfung ergibt 401 `invalid_token`.
Die Protected-Resource-Metadaten (RFC 9728) nennen alle konfigurierten Issuer in `authorization_servers`, Auth0 zuerst.
Ein Scope (`scp`) wird nicht verlangt, auch nicht bei Entra (wie bei `ahb-tabellen`): Issuer und Audience binden das Token an den Hochfrequenz-Tenant und diese API, und die Tools lesen nur BDEW-Daten. Wer den Zugriff auf zugewiesene Nutzer und Apps begrenzen will, aktiviert an der Enterprise-App der API "Zuweisung erforderlich".

`MCP_RESOURCE` (Default: die Auth0-Audience) bestimmt zusätzlich die erlaubte Host-Angabe für `/mcp` (Host-/Origin-Guard) und die `resource` in den Protected-Resource-Metadaten.
Sie muss deshalb je Umgebung die kanonische URL der Umgebung sein (Stage ungleich Prod).

## Lokal starten

Voraussetzung: [uv](https://docs.astral.sh/uv/) und das Daten-Submodule (`git submodule update --init mcp/data`).
`.python-version` pinnt für Entwicklung und CI Python 3.15, dieselbe Version wie im Image.

```sh
cd mcp
MCP_AUTH_DISABLED=true EBD_DATA_DIR=./data uv run uvicorn ebd_mcp.server:create_app --factory --port 8000
# MCP unter http://localhost:8000/mcp (ohne Auth), Health unter http://localhost:8000/healthz
```

Statt der Variablen auf der Kommandozeile geht auch eine `.env` im Verzeichnis `mcp/`; Vorlage: `.env.example`.

Als Container (Build-Kontext ist `mcp/`):

```sh
docker build mcp -t ebd-mcp --build-arg VERSION=0.0.0-dev
docker run --rm -p 8000:8000 -e MCP_AUTH_DISABLED=true ebd-mcp
```

## Tests und Qualität

```sh
cd mcp
uv run --group tests pytest
uv run --group linting ruff check
uv run --group linting ruff format --check
uv run --group type_check mypy src
```

Ein laufendes Deployment prüft `scripts/verify-mcp.sh`:

```sh
mcp/scripts/verify-mcp.sh https://ebd-stage.hochfrequenz.app
EXPECT_AUTH=1 mcp/scripts/verify-mcp.sh https://ebd.hochfrequenz.app  # schlägt fehl, wenn Auth aus ist
EXPECT_AUTH=1 EXPECT_ENTRA=1 mcp/scripts/verify-mcp.sh https://ebd.hochfrequenz.app  # zusätzlich: Entra-Issuer in den Metadaten
```

## Daten aktualisieren

Die Daten stammen aus dem Submodule `mcp/data` ([machine-readable_entscheidungsbaumdiagramme](https://github.com/Hochfrequenz/machine-readable_entscheidungsbaumdiagramme)) und sind im Image eingebacken.

1. Submodule-Bump von `mcp/data` (kommt per Dependabot) in `main` mergen.
2. GitHub-Release mit Tag `mcp-vX.Y.Z` veröffentlichen. Der Workflow `publish-mcp-image.yml` führt die MCP-CI aus und baut das Image `ghcr.io/hochfrequenz/entscheidungsbaumdiagramme-mcp:X.Y.Z` (ohne `mcp-v`-Prefix).
   Das Web-Image wird davon getrennt von `publish-image.yml` gebaut, das `mcp-*`-Releases überspringt.
3. Den Deploy stößt der Workflow selbst an: Er bittet _Deploy image_ in [hf-apps-collection](https://github.com/Hochfrequenz/hf-apps-collection) um einen PR mit Tag und Digest, der sich selbst merged – Pre-Release nur Stage, Release Stage und Prod. Dockhand rollt binnen fünf Minuten aus. Details, Zurückhalten und Rollback: [Releasing an app](https://github.com/Hochfrequenz/hf-apps-collection/blob/main/docs/RELEASING.md).

## Einrichtung für Nutzer

URLs: Produktion `https://ebd.hochfrequenz.app/mcp`, Stage `https://ebd-stage.hochfrequenz.app/mcp`.

- **claude.ai:** Einstellungen → Konnektoren → Custom Connector hinzufügen, URL `https://ebd.hochfrequenz.app/mcp`.
- **Claude Code:** `claude mcp add --transport http ebd https://ebd.hochfrequenz.app/mcp`, danach im Prompt `/mcp` öffnen und "Authenticate" wählen.
- **Codex:** `codex mcp add ebd --url https://ebd.hochfrequenz.app/mcp`, danach `codex mcp login ebd`.
- **Cursor:** in `~/.cursor/mcp.json` eintragen: `{"mcpServers": {"ebd": {"url": "https://ebd.hochfrequenz.app/mcp", "auth": {"CLIENT_ID": "tpc_4u7VWpmW1MvEzjj9TcddvJ"}}}}`, danach in den Cursor-Einstellungen unter MCP anmelden.
- **Gemini CLI:** in `~/.gemini/settings.json` eintragen: `{"mcpServers": {"ebd": {"httpUrl": "https://ebd.hochfrequenz.app/mcp", "oauth": {"enabled": true, "clientId": "tpc_nghn67UJpqKMKyipVULuX3", "redirectUri": "http://localhost:7777/oauth/callback"}}}}`, danach in Gemini CLI mit `/mcp auth ebd` anmelden (der Login muss innerhalb von 5 Minuten abgeschlossen sein). Zeigt Gemini CLI den Server als "Disabled", kann das daran liegen, dass der aktuelle Ordner nicht als vertrauenswürdig gilt: Gemini CLI dann in einem vertrauenswürdigen Ordner starten. Mit `/permissions` nur Ordner freigeben, deren Inhalt und Konfiguration bekannt sind. Geprüft mit Gemini CLI 0.74.0 gegen AHB-Tabellen (Produktion) am 2026-12-17: Anmeldung, Einwilligungsseite, Tool-Liste, ein Tool-Aufruf und die Erneuerung eines abgelaufenen Access-Tokens mit rotiertem Refresh-Token. Das Sprachmodell war dabei durch einen lokalen Ersatz für den Tool-Aufruf ersetzt, die Tool-Wahl eines echten Gemini-Modells ist nicht getestet. Bericht: Hochfrequenz/hf-apps-collection#110.

Die Anmeldung erfolgt mit dem Hochfrequenz-Konto. claude.ai, Claude Code und Codex identifizieren sich bei Auth0 per Client ID Metadata Document (CIMD). Cursor und Gemini CLI nutzen die vorregistrierte öffentliche Client-ID aus ihrem Eintrag oben (kein Secret). Dynamic Client Registration ist im Tenant deaktiviert.
Kollegen können sich stattdessen per Microsoft Entra ID (Hochfrequenz-SSO) anmelden, z. B. über Griddy (M365 Copilot / Teams), sobald `MCP_ENTRA_*` gesetzt ist.

## Deployment-Hinweise (hf-apps-collection)

Container `ghcr.io/hochfrequenz/entscheidungsbaumdiagramme-mcp`, Port `8000`, je Umgebung (Stacks `ebd` und `ebd-stage`) ein eigener Container neben dem Web-Container.

**Traefik-Routing (Variante A):** gleicher Host wie die Website, Pfad-basierte Regel auf den MCP-Container:

```
Host(`ebd.hochfrequenz.app`) && (Path(`/mcp`) || PathPrefix(`/mcp/`) || PathPrefix(`/.well-known/oauth-protected-resource`))
```

``PathPrefix(`/mcp`)`` wäre zu breit: es ist ein reines String-Präfix und würde auch `/mcp-info` (Seite des Web-Containers) auf den MCP-Container routen. `/mcp-info` muss auf dem Web-Container bleiben. Ziel ist der MCP-Container auf Port 8000. Für Stage analog mit `ebd-stage.hochfrequenz.app`.
Der Host-Header muss unverändert durchgereicht werden (Traefik-Default `passHostHeader`), weil der Host-Guard darauf prüft.

**Umgebungsvariablen je Umgebung**, anders als bei AHB-Tabellen (dort aus der `.env` des Hosts) fest in `compose.yaml` eingetragen: Keiner der Werte ist geheim, sie gehören ohnehin zur Umgebung, und ein fehlender `.env`-Eintrag soll nicht den ganzen Stack samt Web-Container blockieren.

- `MCP_AUTH0_ISSUER_BASE_URL=https://auth.hochfrequenz.de/`
- `MCP_AUTH0_AUDIENCE` = kanonische MCP-URL der jeweiligen Umgebung (Prod: `https://ebd.hochfrequenz.app/mcp`, Stage: `https://ebd-stage.hochfrequenz.app/mcp`). Er muss dem Identifier der Auth0-API entsprechen, sonst gibt es 401; weicht er von `MCP_RESOURCE` ab, startet der Server nicht.
- `MCP_RESOURCE` = dieselbe URL (eine abweichende lehnt der Server beim Start ab). Der Default wäre ohnehin die Audience; explizit gesetzt wie bei AHB-Tabellen. Der Host-Guard und die Protected-Resource-Metadaten werden aus `MCP_RESOURCE` abgeleitet; sind beide Werte gleich, aber für die falsche Umgebung, antwortet `/mcp` auf jede Anfrage mit 421 (der Host-Header passt nicht zu `MCP_RESOURCE`), noch vor der Token-Prüfung; die Protected-Resource-Metadaten antworten weiter mit 200, nennen aber die falsche URL.
- `MCP_ENABLE` ist standardmäßig `true`; mit `MCP_ENABLE=false` in der `.env` des Hosts und anschließendem `docker compose up -d` des Stacks ist `/mcp` abgeschaltet (nur `/healthz` bleibt).
- für Kollegen-SSO zusätzlich `MCP_ENTRA_TENANT_ID` = Hochfrequenz-Tenant-GUID und `MCP_ENTRA_AUDIENCE` = Client-ID der Entra-API-App der Umgebung (wie bei `ahb-tabellen`).

**Hinweis:** Deployments ohne Auth-Variablen starten nicht, außer mit `MCP_AUTH_DISABLED=true`.

**Härtung:** `read_only: true` (der Server schreibt nicht ins Dateisystem), non-root (das Image läuft als UID 10001), `cap_drop: [ALL]`, Limits für Speicher, CPU und PIDs, Healthcheck. Das Image bringt bereits einen `HEALTHCHECK` (`/healthz`, 20 s Start-Period) mit.

## Auth0

Je Umgebung eine Auth0-API im Tenant `auth.hochfrequenz.de`, nach dem Vorbild der AHB-Tabellen-MCP-APIs: "EBD MCP (stage, hochfrequenz.app)" und "EBD MCP (prod, hochfrequenz.app)". Der Identifier ist die kanonische MCP-URL der Umgebung (`https://ebd-stage.hochfrequenz.app/mcp` bzw. `https://ebd.hochfrequenz.app/mcp`), identisch zu `MCP_AUTH0_AUDIENCE` und `MCP_RESOURCE`, und lässt sich nachträglich nicht ändern. Third-Party-Default-Permissions stehen auf "Authorized", "Allow Offline Access" ist an, MCP-Clients kommen per CIMD (Client ID Metadata Document, keine DCR); Cursor und Gemini CLI nutzen stattdessen die vorregistrierte Client-ID. Hintergrund zu CIMD: [`docs/auth0-mcp-client-registration.md`](https://github.com/Hochfrequenz/ahbicht-functions/blob/main/docs/auth0-mcp-client-registration.md) in `ahbicht-functions`.

Die einmaligen Schritte bis zum Go-live (APIs anlegen, Deployment, Prüfung) stehen in [hf-apps-collection#31](https://github.com/Hochfrequenz/hf-apps-collection/issues/31).

## Entra

Je Umgebung eine API-App-Registrierung im Hochfrequenz-Tenant, wie bei `ahb-tabellen` (vgl. ADR 0002 in `agent_griddy`): mit einem delegierten Scope (z. B. `mcp.read`) und `requestedAccessTokenVersion: 2` im Manifest, denn der Server nimmt nur v2-Tokens an (Issuer `https://login.microsoftonline.com/<tenant>/v2.0`, `aud` = Client-ID); v1-Tokens (`https://sts.windows.net/<tenant>/`) lehnt er ab. Client-Apps (z. B. Griddy) bekommen die Berechtigung auf den Scope mit tenantweitem Admin-Consent. Die Stacks setzen `MCP_ENTRA_TENANT_ID` und `MCP_ENTRA_AUDIENCE` (Client-ID der API-App); `EXPECT_ENTRA=1 mcp/scripts/verify-mcp.sh <url>` prüft, dass die Metadaten beide Issuer nennen.

Die einmaligen Schritte bis zum Go-live stehen in [hf-apps-collection#31](https://github.com/Hochfrequenz/hf-apps-collection/issues/31).
