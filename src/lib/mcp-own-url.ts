export const PROD_MCP_URL = "https://ebd.hochfrequenz.app/mcp";

/**
 * The MCP URL of the environment the user is on. Prod and stage each serve their own MCP server
 * under /mcp on the app's hostname, so use the one of the host the page is served from. Anywhere
 * else (local dev, Azure previews) has no MCP server: point at prod. Same logic as `/mcp-info`.
 */
export function ownMcpUrl(location: {
  hostname: string;
  origin: string;
}): string {
  return location.hostname.endsWith(".hochfrequenz.app")
    ? `${location.origin}/mcp`
    : PROD_MCP_URL;
}
