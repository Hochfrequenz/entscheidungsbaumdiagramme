// Entra identity of the EBD MCP server (mcp/, served at /mcp on the app's host,
// ebd[-stage].hochfrequenz.app). The server accepts tokens from two identity providers
// (mcp/src/ebd_mcp/auth.py); this program creates the Entra app registration it trusts, for
// colleagues' SSO (e.g. the Griddy agents in Microsoft 365 Copilot). The Auth0 API is created by
// hand in the Auth0 dashboard (hf-apps-collection#31). Modelled on Hochfrequenz/mako_prozesse
// (infra/mcp). The flag mcpEntra defaults to false, so a `pulumi up` without it creates and
// changes nothing; it needs the azuread provider authenticated.
// The outputs are named after the env vars of mcp/src/ebd_mcp/settings.py they feed.
import * as azuread from "@pulumi/azuread";
import * as pulumi from "@pulumi/pulumi";

const cfg = new pulumi.Config();
const stack = pulumi.getStack();
if (stack !== "staging" && stack !== "prod") {
  // the host names the RFC 9728 resource, which is also the Auth0 API's immutable identifier
  throw new Error(`unknown stack "${stack}": expected "staging" or "prod"`);
}

// the MCP server shares the app's host; Traefik routes /mcp to it (hf-apps-collection, stacks/ebd*)
const mcpHost =
  stack === "prod" ? "ebd.hochfrequenz.app" : "ebd-stage.hochfrequenz.app";
const mcpResource = `https://${mcpHost}/mcp`;

let mcpEntraTenantId: pulumi.Output<string> | undefined;
let mcpEntraAudience: pulumi.Output<string> | undefined;
if (cfg.getBoolean("mcpEntra")) {
  // Stable id of the exposed delegated scope; must not change across deploys.
  const accessAsUserScopeId = "1aaa8383-5b39-41fd-9404-50ff9531ed2b";
  const mcpApp = new azuread.Application(`ebd-mcp-${stack}`, {
    displayName: `ebd-mcp-${stack}`,
    signInAudience: "AzureADMyOrg", // single tenant
    api: {
      // v2 access tokens: their `aud` is the app's client-id GUID (not the identifier URI);
      // the server accepts only v2 tokens.
      requestedAccessTokenVersion: 2,
      oauth2PermissionScopes: [
        {
          id: accessAsUserScopeId,
          value: "access_as_user",
          type: "User",
          enabled: true,
          adminConsentDisplayName: "Access EBD MCP",
          adminConsentDescription:
            "Allow the app to access the EBD MCP tools as the signed-in user.",
          userConsentDisplayName: "Access EBD MCP",
          userConsentDescription:
            "Allow the app to access the EBD MCP tools on your behalf.",
        },
      ],
    },
  });
  // Clients request the scope api://<clientId>/access_as_user. A separate resource avoids a
  // self-cycle on the application's own clientId.
  new azuread.ApplicationIdentifierUri(`ebd-mcp-${stack}-uri`, {
    applicationId: mcpApp.id,
    identifierUri: pulumi.interpolate`api://${mcpApp.clientId}`,
  });
  // No user assignment required: the tools only read public BDEW data, and the single-tenant
  // app already limits tokens to accounts of the Hochfrequenz tenant. (Assigning groups would
  // need Entra ID P1, which the tenant does not have.) As the server checks neither `scp` nor
  // `roles`, app-only tokens of any service principal in the tenant are accepted as well.
  new azuread.ServicePrincipal(`ebd-mcp-${stack}-sp`, {
    clientId: mcpApp.clientId,
    appRoleAssignmentRequired: false,
  });
  // The tenant the azuread provider is authenticated in is the one that issues the tokens.
  mcpEntraTenantId = azuread.getClientConfigOutput().tenantId;
  mcpEntraAudience = mcpApp.clientId;
}

// Set only when mcpEntra is on, else undefined (no output).
export const MCP_ENTRA_TENANT_ID = mcpEntraTenantId;
export const MCP_ENTRA_AUDIENCE = mcpEntraAudience;
export const MCP_RESOURCE = mcpEntraTenantId ? mcpResource : undefined;
