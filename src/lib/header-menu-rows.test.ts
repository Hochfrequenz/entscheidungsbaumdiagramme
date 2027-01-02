// @vitest-environment jsdom
// The action buttons as rows of the header menu (below xl). jsdom does not lay out, so the words a
// button shows are read from its responsive display classes.
import { flushSync, mount, unmount } from "svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

import { isAuthenticated } from "$src/store";

vi.mock("$app/navigation", () => ({ beforeNavigate: vi.fn() }));
vi.mock("$app/env", () => ({ browser: true }));
vi.mock("$app/paths", () => ({
  asset: (path: string) => `/${path}`,
  resolve: (path: string) => (path.startsWith("/") ? path : `/${path}`),
}));
vi.mock("$src/auth/authService", () => ({
  default: { checkAuth: vi.fn(), logout: vi.fn() },
}));

let mounted: Record<string, unknown> | undefined;

async function render(path: string) {
  const { default: Component } = (await import(path)) as unknown as {
    default: Parameters<typeof mount>[0];
  };
  // the PUML button only appears once a HEAD request found the file
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true }));
  mounted = mount(Component, {
    target: document.body,
    props: { currentFormatVersion: "FV2610", currentEbd: "E_0003" },
  });
  flushSync();
  return vi.waitFor(() => {
    const button = document.querySelector("button");
    expect(button).not.toBeNull();
    return button!;
  });
}

/** Whether a span shows its text at a viewport width, after its Tailwind classes. */
function isShown(element: Element, width: number) {
  const applies: Record<string, boolean> = {
    "": true,
    "max-xl:": width < 1280,
    "xl:": width >= 1280,
    "hdrwords:": width >= 1680,
    "mcpword:": width >= 1880,
  };
  let shown = true;
  // later variants win, as in the generated CSS
  for (const [variant, active] of Object.entries(applies)) {
    if (!active) continue;
    for (const [name, value] of [
      ["hidden", false],
      ["sr-only", false],
      ["inline", true],
      ["not-sr-only", true],
    ] as const) {
      if (element.classList.contains(variant + name)) shown = value;
    }
  }
  return shown;
}

/** Icons and shown words of a button, in DOM order. */
function content(button: Element, width: number) {
  return [...button.children]
    .filter((child) => isShown(child, width))
    .map((child) =>
      child.tagName === "IMG" ? "icon" : child.textContent!.trim(),
    );
}

afterEach(() => {
  if (mounted) unmount(mounted);
  mounted = undefined;
  document.body.innerHTML = "";
  isAuthenticated.set(false);
  vi.unstubAllGlobals();
});

const BUTTONS = [
  {
    word: "Export SVG",
    path: "#lib/components/features/export-svg-button.svelte",
    wide: { 1280: ["icon", "SVG"], 1680: ["icon", "Export SVG"] },
  },
  {
    word: "Export PUML",
    path: "#lib/components/features/export-puml-button.svelte",
    wide: { 1280: ["icon", "PUML"], 1680: ["icon", "Export PUML"] },
  },
  {
    word: "MCP",
    path: "#lib/components/shared/mcp-panel.svelte",
    wide: { 1280: ["icon"], 1880: ["icon", "MCP"] },
  },
  {
    word: "Abmelden",
    path: "#lib/components/shared/auth-button.svelte",
    wide: { 1280: ["icon"], 1680: ["Abmelden", "icon"] },
  },
];

describe.each(BUTTONS)("$word in the header menu", ({ word, path, wide }) => {
  it("is a full-width row: icon, then the word", async () => {
    isAuthenticated.set(true);
    const button = await render(path);
    for (const width of [360, 844, 1279]) {
      expect(content(button, width)).toEqual(["icon", word]);
    }
    expect(button.classList).toContain("max-xl:w-full");
  });

  it("says its shown words in its accessible name (WCAG 2.5.3)", async () => {
    isAuthenticated.set(true);
    const button = await render(path);
    const name = button.getAttribute("aria-label")!;
    for (const width of [360, 844, 1279, 1280, 1680, 1880]) {
      for (const shown of content(button, width)) {
        if (shown !== "icon") expect(name, `${width}px`).toContain(shown);
      }
    }
  });

  it("keeps its content from xl up", async () => {
    isAuthenticated.set(true);
    const button = await render(path);
    for (const [width, expected] of Object.entries(wide)) {
      expect(content(button, Number(width))).toEqual(expected);
    }
  });
});

// Between xl and mcpword only the icon shows, so the name has to say what the button does.
it("names the MCP button speakingly where only its icon shows", async () => {
  const button = await render("#lib/components/shared/mcp-panel.svelte");
  expect(content(button, 1280)).toEqual(["icon"]);
  const name = "MCP: mit KI-Agent verbinden";
  expect(button.getAttribute("aria-label")).toBe(name);
  expect(button.getAttribute("title")).toBe(name);
  // the dialog it opens is called the same
  expect(
    document.querySelector('[role="dialog"]')!.getAttribute("aria-label"),
  ).toBe(name);
});

// The rows are only full width if the containers around the buttons let them stretch.
describe("the containers of the header menu rows", () => {
  it("stretch every action below xl", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true }));
    isAuthenticated.set(true);
    const { default: Page } =
      (await import("../routes/ebd/+page.svelte")) as unknown as {
        default: Parameters<typeof mount>[0];
      };
    mounted = mount(Page, {
      target: document.body,
      props: {
        data: {
          initialState: { formatVersion: "FV2610", ebd: "" },
          formatVersions: [],
          ebds: {},
          metadata: {},
          roles: [],
          chapters: [],
        },
      },
    });
    flushSync();

    const mcpRoot = document.querySelector(
      'button[aria-label="MCP: mit KI-Agent verbinden"]',
    )!.parentElement!;
    expect(mcpRoot.classList).toContain("max-xl:self-stretch");

    const column = mcpRoot.parentElement!;
    expect(column.classList).toContain("max-xl:flex-col");
    // a flex column stretches its items unless another alignment is set
    expect(
      [...column.classList].filter((name) =>
        /(^|:)items-(?!stretch$)/.test(name),
      ),
    ).toEqual([]);
  });
});
