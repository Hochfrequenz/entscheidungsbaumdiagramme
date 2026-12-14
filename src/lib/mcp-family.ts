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
    // Moves to a hochfrequenz.app host (Hochfrequenz/fristenkalender-functions#318); update then.
    "https://fristenkalender-api.happyfield-64ecc075.westeurope.azurecontainerapps.io/mcp",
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
