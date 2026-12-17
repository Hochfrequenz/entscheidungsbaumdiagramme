// The five MCP-enabled apps of the family. Same names in all five frontends; no runtime fetch.
// All URLs are production URLs, also on stage.
export type McpFamilyEntry = {
  slug: string;
  displayName: string;
  label: string;
  mcpUrl: string;
  webUrl: string;
  infoUrl: string;
};

function entry(
  slug: string,
  displayName: string,
  label: string,
  mcpUrl: string,
  webUrl: string,
): McpFamilyEntry {
  return {
    slug,
    displayName,
    label,
    mcpUrl,
    webUrl,
    infoUrl: `${webUrl}/mcp-info`,
  };
}

// Public client id of the Auth0 application "Cursor", ADR-0030 in hf-apps-collection.
export const CURSOR_CLIENT_ID = "tpc_4u7VWpmW1MvEzjj9TcddvJ";

// Public client id of the Auth0 application "Gemini CLI", ADR-0030 in hf-apps-collection.
export const GEMINI_CLIENT_ID = "tpc_nghn67UJpqKMKyipVULuX3";
// Callback registered for the application "Gemini CLI"; Gemini CLI honours it as `redirectUri`.
export const GEMINI_REDIRECT_URI = "http://localhost:7777/oauth/callback";

export const OWN_SLUG = "ebd";

export const MCP_FAMILY: McpFamilyEntry[] = [
  entry(
    "ahb-tabellen",
    "AHB-Tabellen",
    "AHB-Tabellen",
    "https://ahb-tabellen.hochfrequenz.app/mcp",
    "https://ahb-tabellen.hochfrequenz.app",
  ),
  entry(
    "fristenkalender",
    "Fristenkalender",
    "Fristenkalender",
    "https://fristenkalender-api.hochfrequenz.app/mcp",
    "https://fristenkalender.hochfrequenz.app",
  ),
  entry(
    "bedingungsbaum",
    "Bedingungsbaum",
    "Bedingungsbaum",
    "https://ahbicht.hochfrequenz.app/mcp",
    "https://bedingungsbaum.hochfrequenz.app",
  ),
  entry(
    "ebd",
    "Entscheidungsbaumdiagramme",
    "EBD",
    "https://ebd.hochfrequenz.app/mcp",
    "https://ebd.hochfrequenz.app",
  ),
  entry(
    "mako-prozesse",
    "MaKo-Prozesse",
    "MaKo-Prozesse",
    "https://mako-prozesse.hochfrequenz.app/mcp",
    "https://mako-prozesse.hochfrequenz.app",
  ),
];
