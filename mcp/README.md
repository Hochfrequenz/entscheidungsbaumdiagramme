# EBD MCP Server

Nur lesender [MCP](https://modelcontextprotocol.io)-Server für die maschinenlesbaren Entscheidungsbaumdiagramme (EBD) des BDEW.
Er liefert dieselben Daten wie die Website [ebd.hochfrequenz.app](https://ebd.hochfrequenz.app), aber direkt für KI-Assistenten.
Es gibt keine schreibenden Tools. Transport: Streamable HTTP unter `/mcp`, Authentifizierung per Auth0 (OAuth 2.1 Resource Server, wie `ahbicht-functions`).

Eine Kurzanleitung für Endnutzer steht auf der Website unter `/mcp-info` (setzt wie die ganze Website eine Anmeldung voraus).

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
Einstieg ist `get_ebd(view="questions")`; steht dieselbe Prüffrage an mehreren Schritten, nennt ein Hinweis alle Schrittnummern.

Beispiel E_0622 (FV2610), Anmeldung durch einen Einspeiser: `get_ebd(ebd_code="E_0622", assume={"10": false})` (Schritt 10 „verbrauchende oder ruhende Marktlokation?“ = Nein) lässt die Schritte 15-70 entfallen; erreichbar bleiben A21, A24, A25, A27-A32, A34, A35, A44, A45, es entfallen A02, A04-A09, A37, A46, A47.
Ist es zusätzlich eine EEG-Anlage, kommen `"405": false, "605": false, "805": false` hinzu (gleiche Prüffrage „Nicht-EEG-/-KWKG-Marktlokation?“), dann entfallen auch A30, A34 und A35.
`explain_ebd_outcomes(ebd_code="E_0622", result_codes=["A04"], assume={"10": false})` beantwortet gezielt: A04 ist für den Einspeiser unerreichbar.
In `view=full` behalten angenommene Schritte beide Zeilen (gültige rebdhuhn-Zeilen); ein Hinweis nennt je angenommenem Schritt die nicht genommene Zeile, `view=step` markiert sie mit `excluded_by_assumption`.

Ohne `assume` liest der Server die Ergebnisse aus den vorberechneten `*.outcomes.json` der Daten (ab FV2510, im Image enthalten); ein Test prüft, dass sie mit dem installierten rebdhuhn übereinstimmen. Berechnet wird nur für ältere Formatversionen und für `assume`.

Die Berechnungen laufen gecacht; höchstens zwei Graph-/Was-wäre-wenn-Berechnungen gleichzeitig. Ein weiterer Aufruf wartet bis zu 30 s auf einen freien Platz und belegt dabei einen Worker-Thread; danach kommt der Fehler `busy` ("retry later").

Welche PID ein Prozess hat bzw. was eine PID enthält, beantwortet der ahb-tabellen MCP.

Sprachkonvention: Tool- und Parameterbeschreibungen sind deutsch, Laufzeittexte (Hinweise, Fehlermeldungen in `hints`/`message`) englisch.
Erwartete Fehler (unbekanntes EBD, unbekannte FV, ...) kommen als MCP-Fehlerergebnis (`isError: true`) mit `error`, `message`, `hints` und `candidates` zurück.

## Konfiguration (Umgebungsvariablen)

Kein Präfix; jeder Feldname ist die Umgebungsvariable (Groß-/Kleinschreibung egal). Siehe `src/ebd_mcp/settings.py`.

| Variable                    | Bedeutung                                                                                                            | Default      |
| --------------------------- | -------------------------------------------------------------------------------------------------------------------- | ------------ |
| `MCP_AUTH0_ISSUER_BASE_URL` | Auth0-Tenant, z. B. `https://auth.hochfrequenz.de/`                                                                  | -            |
| `MCP_AUTH0_AUDIENCE`        | Auth0-API-Identifier = kanonische MCP-URL, z. B. `https://ebd.hochfrequenz.app/mcp` (Pfad exakt `/mcp`)              | -            |
| `MCP_AUTH_DISABLED`         | `true`: `/mcp` ohne Authentifizierung (nur lokal; zusammen mit der Auth0-Konfiguration ein Fehler)                   | `false`      |
| `MCP_RESOURCE`              | RFC-9728-Resource-Wert                                                                                               | Audience     |
| `MCP_ENABLE`                | `false`: nur `/healthz`, kein `/mcp`                                                                                 | `true`       |
| `EBD_DATA_DIR`              | Verzeichnis der maschinenlesbaren EBD-Daten (`FVxxxx/E_xxxx.json`; welche Formatversionen es gibt, weiß efoli)       | `/app/data`  |
| `EBD_DATA_COMMIT`           | Commit der Daten; Provenienz in jeder Tool-Antwort (`source.data_commit`) und in `/healthz` (im Image per Build-Arg) | leer         |
| `EBD_DATA_DATE`             | Datum der Daten; Provenienz in jeder Tool-Antwort (`source.data_date`) und in `/healthz` (im Image per Build-Arg)    | leer         |
| `EBD_MCP_VERSION`           | Server-Version in `serverInfo.version` (im Image per Build-Arg `VERSION` gesetzt)                                    | Paketversion |

Auth ist Pflicht: Es müssen **beide** Variablen `MCP_AUTH0_ISSUER_BASE_URL` und `MCP_AUTH0_AUDIENCE` gesetzt sein.
Ohne Auth startet der Server nur mit `MCP_AUTH_DISABLED=true` (nur lokal!). Fehlt beides, ist genau eine der beiden Auth0-Variablen gesetzt oder ist die Auth0-Konfiguration zusammen mit `MCP_AUTH_DISABLED=true` gesetzt, startet der Server nicht.
Das weicht bewusst von `ahbicht-functions` ab, wo eine fehlende Auth-Konfiguration Auth stillschweigend abschaltet: Eine vergessene Variable soll den Endpunkt nicht öffnen.
Das gilt auch für `MCP_ENABLE=false` (nur `/healthz`): Auch dann sind die Auth0-Variablen oder `MCP_AUTH_DISABLED=true` nötig.

Die Audience bestimmt zusätzlich die erlaubte Host-Angabe für `/mcp` (Host-/Origin-Guard) und die `resource` in den Protected-Resource-Metadaten.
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
```

## Daten aktualisieren

Die Daten stammen aus dem Submodule `mcp/data` ([machine-readable_entscheidungsbaumdiagramme](https://github.com/Hochfrequenz/machine-readable_entscheidungsbaumdiagramme)) und sind im Image eingebacken.

1. Submodule-Bump von `mcp/data` (kommt per Dependabot) in `main` mergen.
2. GitHub-Release mit Tag `mcp-vX.Y.Z` veröffentlichen. Der Workflow `publish-mcp-image.yml` führt die MCP-CI aus und baut das Image `ghcr.io/hochfrequenz/entscheidungsbaumdiagramme-mcp:X.Y.Z` (ohne `mcp-v`-Prefix).
   Das Web-Image wird davon getrennt von `publish-image.yml` gebaut, das `mcp-*`-Releases überspringt.
3. Digest-PR in [hf-apps-collection](https://github.com/Hochfrequenz/hf-apps-collection) mit dem vom Workflow ausgegebenen Image-Digest.

## Einrichtung für Nutzer

URLs: Produktion `https://ebd.hochfrequenz.app/mcp`, Stage `https://ebd-stage.hochfrequenz.app/mcp`.

- **claude.ai:** Einstellungen → Konnektoren → Custom Connector hinzufügen, URL `https://ebd.hochfrequenz.app/mcp`.
- **Claude Code:** `claude mcp add --transport http ebd https://ebd.hochfrequenz.app/mcp`, danach im Prompt `/mcp` öffnen und "Authenticate" wählen.

Die Anmeldung erfolgt mit dem Hochfrequenz-Konto. MCP-Clients identifizieren sich per Client ID Metadata Document (CIMD); Dynamic Client Registration ist im Tenant deaktiviert.

## Deployment-Hinweise (hf-apps-collection)

Container `ghcr.io/hochfrequenz/entscheidungsbaumdiagramme-mcp`, Port `8000`, je Umgebung (Stacks `ebd` und `ebd-stage`) ein eigener Container neben dem Web-Container.

**Traefik-Routing (Variante A):** gleicher Host wie die Website, Pfad-basierte Regel auf den MCP-Container:

```
Host(`ebd.hochfrequenz.app`) && (Path(`/mcp`) || PathPrefix(`/mcp/`) || PathPrefix(`/.well-known/oauth-protected-resource`))
```

``PathPrefix(`/mcp`)`` wäre zu breit: es ist ein reines String-Präfix und würde auch `/mcp-info` (Seite des Web-Containers) auf den MCP-Container routen. `/mcp-info` muss auf dem Web-Container bleiben. Ziel ist der MCP-Container auf Port 8000. Für Stage analog mit `ebd-stage.hochfrequenz.app`.
Der Host-Header muss unverändert durchgereicht werden (Traefik-Default `passHostHeader`), weil der Host-Guard darauf prüft.

**Umgebungsvariablen je Umgebung:**

- `MCP_AUTH0_ISSUER_BASE_URL=https://auth.hochfrequenz.de/`
- `MCP_AUTH0_AUDIENCE` = kanonische MCP-URL der jeweiligen Umgebung (Prod: `https://ebd.hochfrequenz.app/mcp`, Stage: `https://ebd-stage.hochfrequenz.app/mcp`). Der Host-Guard und die Protected-Resource-Metadaten werden daraus abgeleitet, ein falscher Wert führt zu 403 bzw. 401.

**Hinweis:** Deployments ohne Auth0-Variablen starten nicht mehr, außer mit `MCP_AUTH_DISABLED=true`.

**Härtung:** `read_only: true` (der Server schreibt nicht ins Dateisystem), non-root (das Image läuft als UID 10001), `cap_drop: [ALL]`, Limits für Speicher, CPU und PIDs, Healthcheck. Das Image bringt bereits einen `HEALTHCHECK` (`/healthz`, 20 s Start-Period) mit.

## Auth0-Übergabe-Checkliste

Einmalig je Umgebung im Auth0-Tenant (`auth.hochfrequenz.de`) anzulegen, wie bei `ahbicht-functions`. Details:
[`docs/auth0-mcp-client-registration.md`](https://github.com/Hochfrequenz/ahbicht-functions/blob/main/docs/auth0-mcp-client-registration.md).

- [ ] Auth0-API je Umgebung (Stage und Prod) anlegen.
- [ ] Identifier der API = kanonische MCP-URL der Umgebung (`https://ebd.hochfrequenz.app/mcp` bzw. `https://ebd-stage.hochfrequenz.app/mcp`); identisch zu `MCP_AUTH0_AUDIENCE`.
- [ ] Third-Party-Default-Permissions der API auf "Authorized" setzen.
- [ ] "Allow Offline Access" an der API aktivieren.
- [ ] MCP-Clients per CIMD importieren (Client ID Metadata Document, keine DCR).
