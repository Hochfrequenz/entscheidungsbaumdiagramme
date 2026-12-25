# Entscheidungsbaumdiagramme (EBD)

![Linting status badge](https://github.com/Hochfrequenz/entscheidungsbaumdiagramme/actions/workflows/linting.yml/badge.svg)
![Formatting status badge](https://github.com/Hochfrequenz/entscheidungsbaumdiagramme/actions/workflows/formatting.yml/badge.svg)
![Building status badge](https://github.com/Hochfrequenz/entscheidungsbaumdiagramme/actions/workflows/building.yml/badge.svg)

Production: [`ebd.hochfrequenz.app`](https://ebd.hochfrequenz.app) · Staging: [`ebd-stage.hochfrequenz.app`](https://ebd-stage.hochfrequenz.app) · MCP server: `https://ebd.hochfrequenz.app/mcp` ([details](#-mcp-server))

### ⚙️ Setting up development environment

Make sure you have the latest version of [node](https://nodejs.org/en) installed (recommended via node version manager [nvm](https://github.com/nvm-sh/nvm)).

```sh
$ npm install
```

```sh
$ npm run start # starts local dev server (including hot reload)
$ npm run lint # lints the whole project (eslint)
$ npm run format # formats the whole project (prettier)
```

To serve the built site locally, run

```sh
$ npm run serve
```

```sh
$ npm run build && npx http-server ./build
```

This starts an HTTP server at http://127.0.0.1:8080, providing a local view roughly equivalent to how Azure will render the project.

### 🧪 Tests

```sh
$ npm test # unit and component tests (vitest, jsdom)
$ npm run build && npm run test:e2e # layout, focus and clipboard in Chromium (Playwright)
```

Once per machine, `npx playwright install chromium` fetches the browser.

### 🏷️ Semantic commit messages

To meet the pull request title convention [requirements](https://github.com/Hochfrequenz/entscheidungsbaumdiagramm/blob/main/.github/workflows/conventional-commit-validation.yml) enforced by Github Actions, here is a brief guide to help choosing the appropriate tag for each purpose:

- `build:` - changes that affect the build system or external dependencies
- `chore:` - miscellaneous commits and routine tasks
- `ci:` - changes to the CI/CD configuration
- `docs:` - updating the documentation
- `feat:` - adding or removing a feature feature
- `fix:` - bug fixes
- `perf:` - performance improvement
- `refactor:` - improve code structure, readability, or maintainability
- `revert:` - reverts a previous commit
- `style:` - code formatting and styling that do not affect functionality
- `test:` - adding or updating tests

### 🏛 Architecture

```mermaid
flowchart TD
    A("edi-energy-mirror:
    raw documents (PDF, docx)") -->|ebdamame 🫛
    & rebdhuhn 🐥| B("machine-readable-
    entscheidungsbaumdiagramme")
    B -->|synced submodules 🔄| C("entscheidungsbaumdiagramm frontend 🌳
    + MCP server (mcp/)")
    C -->|GitHub release vX.Y.Z| G("ghcr.io/hochfrequenz/
    entscheidungsbaumdiagramme 🐳")
    C -->|GitHub release mcp-vX.Y.Z| M("ghcr.io/hochfrequenz/
    entscheidungsbaumdiagramme-mcp 🐳")
    G -->|stack ebd-stage in
    hf-apps-collection| S("ebd-stage.hochfrequenz.app")
    G -->|stack ebd in
    hf-apps-collection| H("ebd.hochfrequenz.app")
    M -.->|/mcp, rolling out| S
    M -.->|/mcp, rolling out| H
```

> The app runs as a container on the self-hosted
> [hf-apps-collection](https://github.com/Hochfrequenz/hf-apps-collection) platform (stacks `ebd` and
> `ebd-stage`); image updates are pull requests there. The hostname
> `ebd.hochfrequenz.de` redirects to `ebd.hochfrequenz.app`.

### 🔐 Auth0 authentication

> [!NOTE]
> During local development, authentication is currently not required. Instead, a dummy account `local@development.com` will be already logged in at both local dev server startup as well as build preview.

To get past the landing page when navigating through the staging environment [`https://ebd-stage.hochfrequenz.app`](https://ebd-stage.hochfrequenz.app) and production environment [`https://ebd.hochfrequenz.app`](https://ebd.hochfrequenz.app), users need to authenticate using their Hochfrequenz login credentials.

### 🔗 Links

[Marktgut](https://hochfrequenz-marktplatz.atlassian.net/browse/HFMP-67)<br>
[Azure](https://portal.azure.com/#@hochfrequenz.net/resource/subscriptions/1cdc65f0-62d2-4770-be11-9ec1da950c81/resourceGroups/entscheidungsbaumdiagramm/providers/Microsoft.Web/staticSites/entscheidungsbaumdiagramm-frontend-stage/staticsite)

[ebdamame](https://github.com/Hochfrequenz/ebdamame)<br>
[rebdhuhn](https://github.com/Hochfrequenz/rebdhuhn)<br>
[EBD toolchain](https://github.com/Hochfrequenz/ebd_toolchain)<br>
[machine-readable EBDs](https://github.com/Hochfrequenz/machine-readable_entscheidungsbaumdiagramme/)

[BDEW](https://www.edi-energy.de/index.php?id=38&tx_bdew_bdew%5Bview%5D=future&tx_bdew_bdew%5Baction%5D=list&tx_bdew_bdew%5Bcontroller%5D=Dokument&cHash=325de212fe24061e83e018a2223e6185)

### 🐳 Container image

This app is deployed as a container on the self-hosted
[hf-apps-collection](https://github.com/Hochfrequenz/hf-apps-collection) platform: stack `ebd`
(`ebd.hochfrequenz.app`) and stack `ebd-stage` (`ebd-stage.hochfrequenz.app`).

**Releases are cut by publishing a GitHub release**, not by pushing a bare tag. The release's
_pre-release_ checkbox decides the channel: ticked means a staging image, unticked means production
and moves `latest`. The formatting, linting and build/e2e workflows must pass first — a release cut
from an unprotected branch cannot skip them. The workflow then **deploys it by itself**: it asks
hf-apps-collection's _Deploy image_ to pin the new tag and digest — the stage stack for a
pre-release, stage and production for a release — in a PR that merges itself, and Dockhand rolls it
out within five minutes. The MCP server (`mcp-vX.Y.Z` releases) does the same for its own image. How
that works, how to hold a release back and how to roll back:
[Releasing an app](https://github.com/Hochfrequenz/hf-apps-collection/blob/main/docs/RELEASING.md).

Image: `ghcr.io/hochfrequenz/entscheidungsbaumdiagramme`.

```sh
$ gh release create v1.2.3 --generate-notes      # release (add --prerelease for staging)
$ git submodule update --init --recursive        # needed before building locally
$ docker build -t ebd .
$ docker run --rm -p 8080:8080 \
    -e APP_AUTH0_CLIENT_ID=<client-id> ebd
```

**Configuration is injected at runtime**, not baked into the bundle: the entrypoint writes
`/config.js` from `APP_*` environment variables and the app reads `window.__APP_CONFIG__`, falling
back to the build-time `VITE_AUTH0_CLIENT_ID` value. That is why one image serves both staging and
production, and why `npm run dev` and Cloudflare Pages previews keep working unchanged.

> Note: the image is built **without** `VITE_AUTH0_CLIENT_ID`, so inside the container there is no
> build-time fallback — if `APP_AUTH0_CLIENT_ID` is missing, login is simply broken. The compose
> stack declares it as required, so a real deployment fails before starting.
>
> When testing locally on `localhost`, `auth_config.ts` treats the app as being in dev mode and
> forces an empty client ID, so the runtime value cannot be exercised through a plain
> `localhost:8080` — reach the container under a non-localhost hostname to test it.

**Reichweitenmessung (Umami).** `APP_UMAMI_WEBSITE_ID` is the website id (a UUID) of the app in the
self-hosted Umami (`https://analytics.hochfrequenz.app`). It is read at runtime only — there is no
build-time fallback. Empty, unset (the default, also in `static/config.js`) or not a UUID (e.g. a
placeholder like `changeme`) means the tracker script is not loaded at all. Set it in the stack in
hf-apps-collection only after the data protection officer has approved the measurement. The hook in
`src/lib/analytics.ts` drops screen resolution and language, strips every query parameter except
`formatversion`, `ebd`, `rolle`, `chapter` and `pruefi`, and keeps those only if their value is one
the app knows (an `EdifactFormatVersion` or `current`, an EBD key like `E_0453`, known roles and
chapters, a five-digit Prüfidentifikator). An external referrer is reduced to its origin, and a
pageview whose cleaned url equals the previous one is not sent twice. Users can opt out on
`/reichweitenmessung/`. The footer link "Reichweitenmessung" and that page only exist while a valid
id is set: without one the link is hidden and the page sends visitors to the start page.

| File                           | Purpose                                                |
| ------------------------------ | ------------------------------------------------------ |
| `Dockerfile`                   | two-stage build: node 20 → nginx                       |
| `docker/nginx.conf`            | serving rules                                          |
| `docker/entrypoint.sh`         | renders `/config.js` from the environment              |
| `docker/security-headers.conf` | headers included into every location that sets its own |

### 🤖 MCP-Server

Neben der Website gibt es einen nur lesenden [MCP](https://modelcontextprotocol.io)-Server, der die EBDs direkt in KI-Assistenten (z. B. Claude) verfügbar macht.
Er liegt in [`mcp/`](mcp/README.md) (Tools, Konfiguration, Datenupdate, Deployment) und wird als eigenes Image `ghcr.io/hochfrequenz/entscheidungsbaumdiagramme-mcp` per Release mit Tag `mcp-v*` veröffentlicht.
Eine Anleitung für Nutzer steht auf der Seite [`/mcp-info`](https://ebd.hochfrequenz.app/mcp-info/) (ohne Anmeldung lesbar); Server-Adresse: `https://ebd.hochfrequenz.app/mcp`.
