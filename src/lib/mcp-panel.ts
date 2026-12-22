import { MCP_FAMILY, OWN_SLUG } from "#lib/mcp-family.ts";
import { ownMcpUrl } from "#lib/mcp-own-url.ts";
import { mcpQuestion } from "#lib/mcp-questions.ts";

export type McpPanelFamilyEntry = {
  slug: string;
  label: string;
  infoUrl: string;
  isOwn: boolean;
};

/** The family row of the panel. */
export function mcpPanelFamily(): McpPanelFamilyEntry[] {
  return MCP_FAMILY.map((e) => ({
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
  location: { hostname: string; origin: string };
}): McpPanelContent {
  return {
    url: ownMcpUrl(input.location),
    question: mcpQuestion(input.selectedEbd),
    family: mcpPanelFamily(),
  };
}
