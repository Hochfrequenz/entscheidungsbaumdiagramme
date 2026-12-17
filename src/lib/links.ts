// Links from the EBD app to the sibling apps. Production host, also on stage
// (same as footer-tools.svelte and mcp-family.ts). Plain functions, no framework imports.

export const AHB_TABELLEN_HOST = "https://ahb-tabellen.hochfrequenz.app";

export function ahbUrl(
  formatVersion: string,
  pruefidentifikator: string,
): string {
  return `${AHB_TABELLEN_HOST}/ahb/${encodeURIComponent(formatVersion)}/${encodeURIComponent(pruefidentifikator)}`;
}
