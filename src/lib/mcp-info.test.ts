// @vitest-environment jsdom
// The page /mcp-info and the texts it shares with the MCP panel of the header. What needs a
// real browser (layout, focus, the panel) is in e2e/.
import { readFileSync } from "node:fs";

import { flushSync, mount, unmount } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ownMcpUrl } from "#lib/mcp-own-url.ts";
import { mcpPanelFamily } from "#lib/mcp-panel.ts";
import { MCP_INFO_QUESTIONS, mcpQuestion } from "#lib/mcp-questions.ts";

import Page from "../routes/mcp-info/+page.svelte";

vi.mock("$app/env", () => ({ browser: true }));
vi.mock("$app/paths", () => ({
  asset: (path: string) => `/${path}`,
  resolve: (path: string) => (path.startsWith("/") ? path : `/${path}`),
}));

const PROD = "https://ebd.hochfrequenz.app/mcp";
const QUESTIONS = [
  "Welche Antwortcodes kann E_0622 liefern, und wann?",
  "Welche EBDs gehören zum Prüfidentifikator 55001?",
  "Wie komme ich in E_0622 zum Antwortcode A05?",
];
const CLIENTS = [
  "Claude",
  "Claude Code",
  "VS Code",
  "opencode",
  "Codex",
  "Cursor",
  "Gemini CLI",
];
const LISTS = ["Einrichtung", "Alle fünf"];

describe("mcpQuestion", () => {
  it("asks about the given EBD", () => {
    expect(mcpQuestion("E_0210")).toBe(
      "Welche Antwortcodes kann E_0210 liefern, und wann?",
    );
  });

  it.each(["", "E_0210' x", '"E_0210"', "E_", "e_0210", "E_0210\nmore"])(
    "asks about E_0622 for %j",
    (value) => {
      expect(mcpQuestion(value)).toBe(QUESTIONS[0]);
    },
  );

  it("is the first of the page's questions without an EBD", () => {
    expect(MCP_INFO_QUESTIONS[0]).toBe(mcpQuestion("E_0622"));
  });
});

describe("ownMcpUrl", () => {
  it.each(["ebd.hochfrequenz.app", "ebd-stage.hochfrequenz.app"])(
    "is the server of %s",
    (hostname) => {
      const origin = `https://${hostname}`;
      expect(ownMcpUrl({ hostname, origin })).toBe(`${origin}/mcp`);
    },
  );

  it.each([
    "localhost",
    "lively-sea-0a1b2c3.5.azurestaticapps.net",
    "evilhochfrequenz.app",
    "ebd.hochfrequenz.app.example.com",
  ])("is the production server on %s", (hostname) => {
    expect(ownMcpUrl({ hostname, origin: `https://${hostname}` })).toBe(PROD);
  });
});

it("the family of the panel is the five apps, only EBD being this one", () => {
  const family = mcpPanelFamily();

  expect(family.map((e) => e.label)).toEqual([
    "AHB-Tabellen",
    "Fristenkalender",
    "Bedingungsbaum",
    "EBD",
    "MaKo-Prozesse",
  ]);
  expect(family.filter((e) => e.isOwn).map((e) => e.slug)).toEqual(["ebd"]);
  for (const e of family) expect(e.infoUrl).toMatch(/\/mcp-info$/);
});

describe("the page /mcp-info", () => {
  let mounted: Record<string, unknown>;
  const writeText = vi.fn();

  const all = (selector: string, root: Element | Document = document) => [
    ...root.querySelectorAll<HTMLElement>(selector),
  ];
  const texts = (elements: Element[]) =>
    elements.map((element) => element.textContent!.trim());
  const copyButtons = (root: Element | Document) =>
    all("button[aria-label]", root);
  const tabs = (list: string) =>
    all(`[role="tablist"][aria-label="${list}"] [role="tab"]`);
  /** Selects the tab and returns its panel. */
  function select(list: string, client: string) {
    const tab = tabs(list).find((t) => t.textContent!.trim() === client)!;
    tab.click();
    flushSync();
    return document.getElementById(tab.getAttribute("aria-controls")!)!;
  }

  beforeEach(() => {
    writeText.mockReset().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    mounted = mount(Page as unknown as Parameters<typeof mount>[0], {
      target: document.body,
    });
    flushSync();
  });

  afterEach(() => {
    unmount(mounted);
    document.body.innerHTML = "";
    vi.useRealTimers();
  });

  it("has its headings in order", () => {
    expect(texts(all("h1"))).toEqual(["MCP-Integration"]);
    expect(texts(all("h2"))).toEqual([
      "Fragen",
      "Server-Adresse",
      "Einrichtung",
      "Alle fünf",
    ]);
  });

  it.each(LISTS)("offers every client under %s", (list) => {
    expect(texts(tabs(list))).toEqual(CLIENTS);
  });

  it("shows the three questions, each with one copy button", () => {
    const rows = all('[data-testid="fragen"] li');

    expect(texts(rows)).toEqual(QUESTIONS);
    for (const row of rows) {
      expect(copyButtons(row).map((b) => b.getAttribute("aria-label"))).toEqual(
        ["Kopieren"],
      );
    }
  });

  it("copies the question of the row and says so for two seconds", async () => {
    vi.useFakeTimers();
    const rows = all('[data-testid="fragen"] li');

    for (const [index, row] of rows.entries()) {
      const [button] = copyButtons(row);
      writeText.mockClear();
      button.click();
      await vi.advanceTimersByTimeAsync(0);
      flushSync();

      expect(writeText.mock.calls).toEqual([[QUESTIONS[index]]]);
      expect(button.getAttribute("aria-label")).toBe("Kopiert");

      await vi.advanceTimersByTimeAsync(1999);
      flushSync();
      expect(button.getAttribute("aria-label")).toBe("Kopiert");
      await vi.advanceTimersByTimeAsync(1);
      flushSync();
      expect(button.getAttribute("aria-label")).toBe("Kopieren");
    }
  });

  it("says that the first connection asks for a login", () => {
    expect(document.body.textContent!.replace(/\s+/g, " ")).toContain(
      "Beim ersten Verbinden öffnet sich eine Anmeldung mit deinem Konto für diese App.",
    );
  });

  it("lists the five servers for Claude, each with a copy button", () => {
    const rows = all("li", select("Alle fünf", "Claude"));

    expect(rows).toHaveLength(5);
    for (const row of rows) expect(copyButtons(row)).toHaveLength(1);
  });

  // Claude gets an address to type instead of a code block
  it.each(LISTS.flatMap((list) => CLIENTS.map((client) => [list, client])))(
    "has one copy button per code block (%s, %s)",
    (list, client) => {
      const panel = select(list, client);
      const blocks = all("pre", panel);

      if (client !== "Claude") expect(blocks.length).toBeGreaterThan(0);
      for (const block of blocks) {
        expect(copyButtons(block.parentElement!)).toHaveLength(1);
      }
      expect(copyButtons(panel)).toHaveLength(
        client === "Claude" ? (list === "Alle fünf" ? 5 : 1) : blocks.length,
      );
    },
  );

  it("links one Anleitung per client, for the setup only", () => {
    const links = () => all("a").filter((a) => texts([a])[0] === "Anleitung");
    const targets = CLIENTS.map((client) => {
      const panel = select("Einrichtung", client);
      expect(links()).toHaveLength(1);
      expect(panel.contains(links()[0])).toBe(true);
      expect(links()[0].getAttribute("rel")).toBe("noopener noreferrer");
      return links()[0].getAttribute("href");
    });

    expect(new Set(targets).size).toBe(CLIENTS.length);
  });

  it("names none of the server's tools", () => {
    const tools = [
      ...readFileSync("mcp/src/ebd_mcp/server.py", "utf8").matchAll(
        /@mcp\.tool\(\s*name="(\w+)"/g,
      ),
    ].map((match) => match[1]);
    expect(tools).toContain("get_ebd");

    for (const list of LISTS) {
      for (const client of CLIENTS) {
        select(list, client);
        for (const tool of tools) {
          expect(document.body.textContent).not.toContain(tool);
        }
      }
    }
  });
});
