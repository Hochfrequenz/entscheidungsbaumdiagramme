import { isMakoProzesseLive } from "$lib/mako-prozesse-gate";
import { MCP_FAMILY, OWN_SLUG } from "$lib/mcp-family";
import { ownMcpUrl } from "$lib/mcp-own-url";
import { mcpQuestion } from "$lib/mcp-questions";

export type McpPanelFamilyEntry = {
  slug: string;
  label: string;
  infoUrl: string;
  isOwn: boolean;
};

/** The family row of the panel. Before MaKo-Prozesse goes live it has four entries, not five. */
export function mcpPanelFamily(now: Date): McpPanelFamilyEntry[] {
  return MCP_FAMILY.filter(
    (e) => e.slug !== "mako-prozesse" || isMakoProzesseLive(now),
  ).map((e) => ({
    slug: e.slug,
    label: e.label,
    infoUrl: e.infoUrl,
    isOwn: e.slug === OWN_SLUG,
  }));
}

export type McpPanelContent = {
  url: string;
  question: string;
  family: McpPanelFamilyEntry[];
};

/** Everything the panel shows, apart from the link to the own `/mcp-info` page. */
export function buildMcpPanel(input: {
  selectedEbd: string;
  now: Date;
  location: { hostname: string; origin: string };
}): McpPanelContent {
  return {
    url: ownMcpUrl(input.location),
    question: mcpQuestion(input.selectedEbd),
    family: mcpPanelFamily(input.now),
  };
}
