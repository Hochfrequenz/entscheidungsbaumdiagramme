// @vitest-environment jsdom
// Closing rules of the header menu (below xl). Layout and visibility are CSS, which jsdom lacks.
import { flushSync, mount, tick, unmount } from "svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("$app/navigation", () => ({ goto: vi.fn(), beforeNavigate: vi.fn() }));
vi.mock("$app/env", () => ({ browser: true }));
vi.mock("$app/paths", () => ({
  asset: (path: string) => `/${path}`,
  resolve: (path: string) => (path.startsWith("/") ? path : `/${path}`),
}));

const onEbdSelect = vi.fn();
let mounted: Record<string, unknown> | undefined;

async function render(props: Record<string, unknown> = {}) {
  const { default: Header } =
    (await import("#lib/components/shared/header.svelte")) as unknown as {
      default: Parameters<typeof mount>[0];
    };
  mounted = mount(Header, {
    target: document.body,
    props: {
      selectedFormatVersion: "FV2610",
      ebdList: [{ ebd_code: "E_0003", ebd_name: "E_0003 Test" }],
      onEbdSelect,
      onFormatVersionSelect: vi.fn(),
      onRoleSelect: vi.fn(),
      onChapterSelect: vi.fn(),
      onSectionSelect: vi.fn(),
      ...props,
    },
  });
  flushSync();
  await tick();
}

async function renderPage(diagramFirst: boolean) {
  const { default: Page } =
    (await import("./header-menu-fixture.svelte")) as unknown as {
      default: Parameters<typeof mount>[0];
    };
  const onHighlight = vi.fn();
  mounted = mount(Page, {
    target: document.body,
    props: { diagramFirst, onHighlight },
  });
  flushSync();
  await tick();
  return () => onHighlight.mock.lastCall?.[0] as string;
}

const mcpButton = () =>
  document.querySelector<HTMLButtonElement>(
    'button[aria-label="MCP: mit KI-Agent verbinden"]',
  )!;
const dialog = () => document.querySelector<HTMLDivElement>("#mcp-panel")!;

const button = () =>
  document.querySelector<HTMLButtonElement>('button[aria-label="Menü"]')!;
const isOpen = () => button().getAttribute("aria-expanded") === "true";

async function press(element: Element, type = "click") {
  element.dispatchEvent(new MouseEvent(type, { bubbles: true }));
  await tick();
}

async function escape() {
  const event = new KeyboardEvent("keydown", {
    key: "Escape",
    bubbles: true,
    cancelable: true,
  });
  document.body.dispatchEvent(event);
  await tick();
  return event;
}

afterEach(() => {
  if (mounted) unmount(mounted);
  mounted = undefined;
  document.body.innerHTML = "";
  onEbdSelect.mockReset();
});

describe("header menu", () => {
  it("opens and closes with its button", async () => {
    await render();
    expect(isOpen()).toBe(false);
    await press(button());
    expect(isOpen()).toBe(true);
    await press(button());
    expect(isOpen()).toBe(false);
  });

  it("closes on Escape and gives the focus back to the button", async () => {
    await render();
    await press(button());
    const event = await escape();
    expect(isOpen()).toBe(false);
    expect(event.defaultPrevented).toBe(true);
    expect(document.activeElement).toBe(button());
  });

  it.each([
    ["header", false],
    ["diagram", true],
  ])(
    "takes one layer per Escape: MCP dialog, menu, highlight (%s mounted first)",
    async (_, diagramFirst) => {
      const highlight = await renderPage(diagramFirst);
      await press(button());
      await press(mcpButton());
      expect(dialog().hidden).toBe(false);

      await escape();
      expect(dialog().hidden).toBe(true);
      expect(isOpen()).toBe(true);
      expect(highlight()).toBe("A01");

      await escape();
      expect(isOpen()).toBe(false);
      expect(highlight()).toBe("A01");

      await escape();
      expect(highlight()).toBe("");
    },
  );

  it("closes only the MCP dialog on Escape without the menu (wide header)", async () => {
    const highlight = await renderPage(false);
    await press(mcpButton());
    await escape();
    expect(dialog().hidden).toBe(true);
    expect(highlight()).toBe("A01");
    await escape();
    expect(highlight()).toBe("");
  });

  it("closes after previous and next", async () => {
    await render({
      selectedEbd: "E_0003",
      ebdList: [
        { ebd_code: "E_0002", ebd_name: "E_0002 Test" },
        { ebd_code: "E_0003", ebd_name: "E_0003 Test" },
        { ebd_code: "E_0004", ebd_name: "E_0004 Test" },
      ],
    });
    for (const [arrow, ebd] of [
      ["#previousEbd", "E_0002"],
      ["#nextEbd", "E_0004"],
    ]) {
      await press(button());
      await press(document.querySelector(arrow)!);
      expect(onEbdSelect).toHaveBeenLastCalledWith(ebd);
      expect(isOpen()).toBe(false);
    }
  });

  it("closes after an EBD was picked, not after the search was cleared", async () => {
    await render();
    await press(button());
    const input = document.querySelector<HTMLInputElement>("#ebd-input")!;
    input.value = "E_00";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    await tick();
    await press(
      document.querySelector('button[aria-label="Suche zurücksetzen"]')!,
    );
    expect(onEbdSelect).toHaveBeenLastCalledWith("");
    expect(isOpen()).toBe(true);

    input.dispatchEvent(new FocusEvent("focus"));
    await tick();
    const suggestion = [...document.querySelectorAll("button")].find((b) =>
      b.textContent?.includes("E_0003 Test"),
    )!;
    await press(suggestion, "mousedown");
    expect(onEbdSelect).toHaveBeenLastCalledWith("E_0003");
    expect(isOpen()).toBe(false);
  });
});

// jsdom scrolls nothing: scrollIntoView and the scroll position are stand-ins.
describe("MCP dialog scrolling", () => {
  let scrollY = 0;
  const scrollIntoView = vi.fn(() => {
    scrollY = 71;
  });

  async function openPanel(isWide: boolean) {
    scrollY = 0;
    scrollIntoView.mockClear();
    Element.prototype.scrollIntoView = scrollIntoView;
    vi.stubGlobal("matchMedia", (query: string) => ({
      matches: isWide && query === "(min-width: 1280px)",
    }));
    vi.spyOn(window, "scrollY", "get").mockImplementation(() => scrollY);
    vi.spyOn(window, "scrollTo").mockImplementation(((_: number, y: number) => {
      scrollY = y;
    }) as typeof window.scrollTo);
    await renderPage(false);
    await press(mcpButton());
  }

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    delete (Element.prototype as Partial<Element>).scrollIntoView;
  });

  it("does not scroll from 1280 px", async () => {
    await openPanel(true);
    expect(scrollIntoView).not.toHaveBeenCalled();
  });

  it.each([
    ["Escape", () => escape()],
    ["its button", () => press(mcpButton())],
  ])("scrolls back below 1280 px when closed by %s", async (_, close) => {
    await openPanel(false);
    expect(scrollY).toBe(71);
    await close();
    expect(dialog().hidden).toBe(true);
    expect(scrollY).toBe(0);
  });

  it("keeps the position the user scrolled to afterwards", async () => {
    await openPanel(false);
    scrollY = 200;
    await escape();
    expect(scrollY).toBe(200);
  });
});

// below xl the filter button is inside the closed menu, so its mark cannot be seen there
describe("menu button with active filters", () => {
  const menu = () =>
    document.querySelector<HTMLButtonElement>(
      'button[aria-controls^="header-menu-fields"]',
    )!;
  const mark = () => menu().querySelector('[data-testid="menu-filter-active"]');

  it("carries no mark without a filter", async () => {
    await render();
    expect(menu().getAttribute("aria-label")).toBe("Menü");
    expect(mark()).toBeNull();
  });

  it.each([
    ["role", { selectedRoles: ["LF"] }],
    ["chapter", { selectedChapters: ["GPKE"] }],
    ["Prozess", { selectedSection: "Lieferbeginn" }],
  ])("is marked and named for an active %s filter", async (_, props) => {
    await render(props);
    expect(menu().getAttribute("aria-label")).toBe("Menü (Filter aktiv)");
    expect(mark()).not.toBeNull();
  });

  it("drops the mark while the menu is open, where the filters are in view", async () => {
    await render({ selectedRoles: ["LF"] });
    await press(menu());
    expect(menu().getAttribute("aria-label")).toBe("Menü");
    expect(mark()).toBeNull();
    await press(menu());
    expect(mark()).not.toBeNull();
  });
});
