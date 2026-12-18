// Links from the EBD app to the sibling apps. Production host, also on stage
// (same as footer-tools.svelte and mcp-family.ts). Plain functions, no framework imports.

export const AHB_TABELLEN_HOST = "https://ahb-tabellen.hochfrequenz.app";
export const MAKO_PROZESSE_BASE_URL = "https://mako-prozesse.hochfrequenz.app";

export function ahbUrl(
  formatVersion: string,
  pruefidentifikator: string,
): string {
  return `${AHB_TABELLEN_HOST}/ahb/${encodeURIComponent(formatVersion)}/${encodeURIComponent(pruefidentifikator)}`;
}

// MaKo-Prozesse holds the Formatversionen from FV2510 on (lower bound, not a list).
// Anything that is not `FV` plus four digits (YYMM) gives false.
export function hasProzesseData(formatVersion: string): boolean {
  const match = /^FV(\d{4})$/.exec(formatVersion);
  return match !== null && Number(match[1]) >= 2510;
}

export function prozesseUrl(formatVersion: string, ebdKey: string): string {
  return `${MAKO_PROZESSE_BASE_URL}/${encodeURIComponent(formatVersion)}/prozesse?ebd=${encodeURIComponent(ebdKey)}`;
}
