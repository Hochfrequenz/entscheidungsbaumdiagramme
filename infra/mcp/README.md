# Identity of the EBD MCP server (Pulumi)

Own Pulumi project (`ebd-mcp`), modelled on `Hochfrequenz/mako_prozesse` (`infra/mcp`). It creates the
Entra app registration the MCP server (`mcp/`) trusts, per stack (`staging`, `prod`), so that colleagues
can sign in with their Microsoft 365 account (e.g. from the Griddy agents in Microsoft 365 Copilot).
Only `@pulumi/azuread` is used.

The server's other identity provider, the Auth0 API, is **not** created here: it is made by hand in the
Auth0 dashboard, one per environment (hf-apps-collection#31).

## Flag

One flag per stack in the committed `Pulumi.<stack>.yaml`. It defaults to `"false"`, and a stack with it off
creates and changes nothing (`prod` is off; `staging` is on since 2026-12-17):

| Flag       | Creates                                                                                                                                                         | Needs                                                                                           |
| ---------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| `mcpEntra` | `azuread.Application` `ebd-mcp-<stack>` (single tenant, v2 access tokens, scope `access_as_user`, identifier URI `api://<clientId>`) and its `ServicePrincipal` | the `azuread` provider authenticated with Directory-write rights (`az login` as an Entra admin) |

No user assignment is required on the enterprise application: the tools only read public BDEW data, and
the single-tenant app already limits tokens to the Hochfrequenz tenant. Since the server checks neither
`scp` nor `roles` (`mcp/src/ebd_mcp/auth.py`), this also means that an app-only token (client credentials)
of any service principal in the tenant is accepted, not only delegated user tokens. That is deliberate for
public, read-only data; if that changes, set `appRoleAssignmentRequired: true` and assign users as in
`Hochfrequenz/mako_prozesse` (`infra/mcp`).

## Usage

```bash
cd infra/mcp
npm ci
pulumi stack select Hochfrequenz/ebd-mcp/staging   # or: pulumi stack init … once
pulumi config set mcpEntra true                      # writes Pulumi.staging.yaml: commit it
pulumi preview && pulumi up
pulumi stack output --json
```

## Outputs

Present only when `mcpEntra` is on, named after the env vars of `mcp/src/ebd_mcp/settings.py`:

| Output                                                                  | Goes to                      |
| ----------------------------------------------------------------------- | ---------------------------- |
| `MCP_ENTRA_TENANT_ID`                                                   | `MCP_ENTRA_TENANT_ID`        |
| `MCP_ENTRA_AUDIENCE` (the app's client-id GUID, the `aud` of v2 tokens) | `MCP_ENTRA_AUDIENCE`         |
| `MCP_RESOURCE`                                                          | `MCP_RESOURCE` (already set) |

Write them into the `environment` of the MCP service in `compose.yaml` (not into the host `.env`) of the app's stack in hf-apps-collection
(`stacks/ebd-stage/compose.yaml`, service `ebd-stage-mcp`; `stacks/ebd/compose.yaml` for prod).

Clients such as the Griddy agents get access through a delegated grant on `access_as_user`; that grant
lives with the client (agent_griddy, `infra/`), not here.
