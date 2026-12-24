// @vitest-environment jsdom
// The two search boxes of /ebd (EBD, Prozess) by keyboard, and the mark on the closed filter button.
import { flushSync, mount, tick, unmount } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("$app/navigation", () => ({ goto: vi.fn(), beforeNavigate: vi.fn() }));
vi.mock("$app/env", () => ({ browser: true }));
vi.mock("$app/paths", () => ({
  asset: (path: string) => `/${path}`,
  resolve: (path: string) => (path.startsWith("/") ? path : `/${path}`),
}));

const ebd = (code: string, section: string) => ({
  name: { ebd_code: code, ebd_name: `${code} Test`, pruefidentifikatoren: [] },
  meta: {
    metadata: {
      ebd_code: code,
      role: "LF",
      chapter: "GPKE",
      section,
      pruefidentifikatoren: [],
    },
  },
});
const catalog = [
  ebd("E_0001", "1.1 Lieferbeginn"),
  ebd("E_0002", "1.2 Lieferende"),
  ebd("E_0003", "1.3 Messung"),
];
const perVersion = <T>(value: T) => ({ FV2610: value });
const data = {
  ebds: perVersion(catalog.map((e) => e.name)),
  metadata: perVersion(
    Object.fromEntries(catalog.map((e) => [e.name.ebd_code, e.meta])),
  ),
  roles: perVersion(["LF"]),
  chapters: perVersion(["GPKE"]),
  formatVersions: [{ code: "FV2610", detailedFormatVersion: "FV2610" }],
  initialState: {
    formatVersion: "",
    ebd: "",
    roles: [],
    chapters: [],
    ebdList: [],
  },
};

let mounted: Record<string, unknown> | undefined;

async function settle(ms = 0) {
  await new Promise((done) => setTimeout(done, ms));
  flushSync();
}

async function open(query = "?formatversion=FV2610") {
  window.history.replaceState(null, "", `/ebd/${query}`);
  const { default: Page } =
    (await import("../routes/ebd/+page.svelte")) as unknown as {
      default: Parameters<typeof mount>[0];
    };
  mounted = mount(Page, { target: document.body, props: { data } });
  flushSync();
  await settle();
}

const one = <T extends Element = HTMLElement>(selector: string) =>
  document.querySelector<T>(selector)!;

async function act(action: () => void) {
  action();
  await tick();
  flushSync();
}
async function press(element: Element, key: string, init = {}) {
  const event = new KeyboardEvent("keydown", {
    key,
    bubbles: true,
    cancelable: true,
    ...init,
  });
  await act(() => element.dispatchEvent(event));
  return event;
}
const click = (element: HTMLElement) => act(() => element.click());
const focus = (element: HTMLElement) => act(() => element.focus());
async function type(input: HTMLInputElement, text: string) {
  input.value = text;
  await act(() => input.dispatchEvent(new Event("input", { bubbles: true })));
}

const filterButton = () => one("div.pr-4 > button");
const menuButton = () => one('[aria-label^="Menü"]');
const ebdBox = () => one<HTMLInputElement>("#ebd-input");
const sectionBox = () => one<HTMLInputElement>("#section-search");
const sectionCross = () =>
  one('button[aria-label="Prozessfilter zurücksetzen"]');
const options = (input: HTMLInputElement) => {
  const list = document.getElementById(
    input.getAttribute("aria-controls") ?? "",
  );
  return [...(list?.querySelectorAll<HTMLElement>('[role="option"]') ?? [])];
};
const active = (input: HTMLInputElement) =>
  document.getElementById(input.getAttribute("aria-activedescendant") ?? "");
const text = (element: Element | null) =>
  element?.textContent?.trim().split(/\s+/)[0];

async function openSection(query?: string) {
  await open(query);
  await click(filterButton());
}

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false }));
});

afterEach(() => {
  if (mounted) unmount(mounted);
  mounted = undefined;
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
});

describe.each([
  ["Prozess", sectionBox, "Lieferbeginn", "Lieferende", "Messung"],
  ["EBD", ebdBox, "E_0001", "E_0002", "E_0003"],
])("%s box by keyboard", (_, box, first, second, last) => {
  it("is a combobox with a listbox of options that are no tab stops", async () => {
    await openSection();
    expect(box().getAttribute("role")).toBe("combobox");
    expect(box().getAttribute("aria-expanded")).toBe("false");
    await focus(box());
    expect(box().getAttribute("aria-expanded")).toBe("true");
    expect(options(box()).map(text)).toEqual([first, second, last]);
    for (const option of options(box())) {
      expect(option.getAttribute("tabindex")).toBe("-1");
    }
  });

  it("moves through the options with the arrow keys and takes one with Enter", async () => {
    await openSection();
    await focus(box());
    expect(active(box())).toBeNull();
    await press(box(), "ArrowDown");
    await press(box(), "ArrowDown");
    expect(text(active(box()))).toBe(second);
    expect(active(box())!.getAttribute("aria-selected")).toBe("true");
    await press(box(), "ArrowUp");
    await press(box(), "ArrowUp");
    expect(text(active(box()))).toBe(last);
    await press(box(), "Enter");
    expect(box().getAttribute("aria-expanded")).toBe("false");
    expect(box().value).toContain(last);
    expect(document.activeElement).toBe(box());
    // typing on replaces the value instead of adding to it
    expect([box().selectionStart, box().selectionEnd]).toEqual([
      0,
      box().value.length,
    ]);
  });

  it("closes the list on Escape, once, and opens it again with an arrow key", async () => {
    await openSection();
    await focus(box());
    const closing = await press(box(), "Escape");
    expect(closing.defaultPrevented).toBe(true);
    expect(box().getAttribute("aria-expanded")).toBe("false");
    expect((await press(box(), "Escape")).defaultPrevented).toBe(false);
    await press(box(), "ArrowDown");
    expect(text(active(box()))).toBe(first);
  });

  it("is a layer of its own above the header menu", async () => {
    await openSection();
    await click(menuButton());
    await focus(box());
    await press(box(), "Escape");
    expect(box().getAttribute("aria-expanded")).toBe("false");
    expect(menuButton().getAttribute("aria-expanded")).toBe("true");
    await press(box(), "Escape");
    expect(menuButton().getAttribute("aria-expanded")).toBe("false");
  });

  it("keeps the typed text and its clear cross while Tab moves onto the cross", async () => {
    await openSection();
    await focus(box());
    await type(box(), "zzz");
    const cross = box().parentElement!.querySelector("button")!;
    await focus(cross);
    await settle(250);
    expect(document.activeElement).toBe(cross);
    expect(box().value).toBe("zzz");
    expect(box().getAttribute("aria-expanded")).toBe("false");
    await focus(menuButton());
    await settle(250);
    expect(box().value).toBe("");
  });

  it("empties with the cross and keeps the focus in the box", async () => {
    await openSection();
    await focus(box());
    await press(box(), "ArrowDown");
    await press(box(), "Enter");
    const cross = box().parentElement!.querySelector("button")!;
    await focus(cross);
    await click(cross); // Enter and Space on a button arrive as a click
    expect(box().value).toBe("");
    expect(box().placeholder).not.toContain(first);
    expect(document.activeElement).toBe(box());
  });
});

describe("Prozess box: deleting", () => {
  it("removes the applied section with Backspace in the empty box, not by holding the key", async () => {
    await openSection();
    await focus(sectionBox());
    await press(sectionBox(), "ArrowDown");
    await press(sectionBox(), "Enter");
    await focus(menuButton());
    await focus(sectionBox());
    await press(sectionBox(), "Backspace", { repeat: true });
    expect(sectionBox().placeholder).toBe("Lieferbeginn");
    await press(sectionBox(), "Backspace");
    expect(sectionBox().placeholder).toBe("");
    expect(sectionCross()).toBeNull();
  });
});

describe("closed filter button", () => {
  const mark = () => document.querySelector('[data-testid="filter-active"]');
  const name = () => filterButton().getAttribute("aria-label");

  it("carries no mark without a filter", async () => {
    await open();
    expect(mark()).toBeNull();
    expect(name()).toBe("Filter");
  });

  it.each(["rolle=LF", "chapter=GPKE"])(
    "is marked for a deep link with %s, until the panel opens",
    async (filter) => {
      await open(`?formatversion=FV2610&${filter}`);
      expect(mark()).not.toBeNull();
      expect(name()).toBe("Filter (aktiv)");
      await click(filterButton());
      expect(mark()).toBeNull();
      expect(name()).toBe("Filter");
    },
  );

  it("is marked for an applied section after the panel closes", async () => {
    await openSection();
    await focus(sectionBox());
    await press(sectionBox(), "ArrowDown");
    await press(sectionBox(), "Enter");
    await click(filterButton());
    expect(mark()).not.toBeNull();
    expect(name()).toBe("Filter (aktiv)");
  });
});

// the focus reaches the input from outside, in every way there is
const waysIn: [string, (box: HTMLInputElement) => Promise<void>][] = [
  ["Tab, touch or focus()", (box) => focus(box)],
  [
    "a click",
    async (box) => {
      await focus(box);
      await click(box);
    },
  ],
  [
    "Shift+Tab through the clear cross",
    async (box) => {
      await focus(box.parentElement!.querySelector("button")!);
      await focus(box);
    },
  ],
];

describe.each(waysIn)("coming back by %s", (_, enter) => {
  it("shows the applied Prozess, not an old search", async () => {
    await openSection();
    await focus(sectionBox());
    await press(sectionBox(), "ArrowDown");
    await press(sectionBox(), "Enter");
    await focus(menuButton());
    await focus(sectionBox());
    await type(sectionBox(), "Mess");
    await focus(menuButton());
    await enter(sectionBox());
    expect(sectionBox().value).toBe("");
    expect(sectionBox().placeholder).toBe("Lieferbeginn");
    expect(options(sectionBox())).toHaveLength(3);
  });

  it("opens the EBD list", async () => {
    await openSection();
    await focus(ebdBox());
    await press(ebdBox(), "ArrowDown");
    await press(ebdBox(), "Enter");
    await focus(menuButton());
    await enter(ebdBox());
    expect(ebdBox().getAttribute("aria-expanded")).toBe("true");
    expect(options(ebdBox())).toHaveLength(3);
  });
});

describe("Prozess box after a choice with Enter", () => {
  async function choose() {
    await openSection();
    await focus(sectionBox());
    await press(sectionBox(), "ArrowDown");
    await press(sectionBox(), "Enter");
  }

  it("offers all Prozesse again, also after typing to the choice", async () => {
    await openSection();
    await focus(sectionBox());
    await type(sectionBox(), "Mess");
    await press(sectionBox(), "ArrowDown");
    await press(sectionBox(), "Enter");
    expect(sectionBox().value).toBe("Messung");
    await press(sectionBox(), "ArrowDown");
    expect(options(sectionBox()).map(text)).toEqual([
      "Lieferbeginn",
      "Lieferende",
      "Messung",
    ]);
  });

  it("removes the Prozess with one Backspace", async () => {
    await choose();
    const event = await press(sectionBox(), "Backspace");
    expect(event.defaultPrevented).toBe(true);
    expect(sectionBox().value).toBe("");
    expect(sectionBox().placeholder).toBe("");
    expect(sectionCross()).toBeNull();
  });
});

const notACommand = [
  { shiftKey: true },
  { altKey: true },
  { ctrlKey: true },
  { metaKey: true },
  { isComposing: true },
  { keyCode: 229 }, // composing, as Safari reports the key that ends it
];

describe.each(notACommand)("a key with %o", (init) => {
  it.each([
    ["Prozess", sectionBox],
    ["EBD", ebdBox],
  ])("is no command of the %s list", async (_, box) => {
    await openSection();
    await focus(box());
    const arrow = await press(box(), "ArrowDown", init);
    expect(arrow.defaultPrevented).toBe(false);
    expect(active(box())).toBeNull();
    await press(box(), "ArrowDown");
    expect((await press(box(), "Enter", init)).defaultPrevented).toBe(false);
    expect((await press(box(), "Escape", init)).defaultPrevented).toBe(false);
    expect(box().getAttribute("aria-expanded")).toBe("true");
  });

  it("does not remove the applied Prozess", async () => {
    await openSection();
    await focus(sectionBox());
    await press(sectionBox(), "ArrowDown");
    await press(sectionBox(), "Enter");
    await focus(menuButton());
    await focus(sectionBox());
    await press(sectionBox(), "Backspace", init);
    expect(sectionBox().placeholder).toBe("Lieferbeginn");
  });
});

describe.each([
  ["Prozess", sectionBox],
  ["EBD", ebdBox],
])("%s box without a hit", (_, box) => {
  // the live region of this box; it is there before it says something, or nothing is announced
  const status = () =>
    box().parentElement!.parentElement!.querySelector('[role="status"]')!;

  it("says so in a live region while the list is open", async () => {
    await openSection();
    await focus(box());
    const region = status();
    expect(region.textContent!.trim()).toBe("");
    await type(box(), "zzz");
    expect(status()).toBe(region);
    expect(region.textContent!.trim()).toBe("Keine Treffer");
    expect(options(box())).toHaveLength(0);
    // no empty frame under the message
    const list = document.getElementById(box().getAttribute("aria-controls")!);
    expect(list!.classList).toContain("hidden");
    await press(box(), "Escape");
    expect(region.textContent!.trim()).toBe("");
  });

  it("keeps the focus and the typed text when the message is pressed", async () => {
    await openSection();
    await focus(box());
    await type(box(), "zzz");
    const pressed = new MouseEvent("mousedown", {
      bubbles: true,
      cancelable: true,
    });
    await act(() => status().querySelector("p")!.dispatchEvent(pressed));
    // a prevented mousedown moves no focus (jsdom moves none anyway)
    expect(pressed.defaultPrevented).toBe(true);
  });

  it("says nothing with a hit", async () => {
    await openSection();
    await focus(box());
    await type(box(), "zzz");
    await type(box(), "");
    expect(status().textContent!.trim()).toBe("");
    const list = document.getElementById(box().getAttribute("aria-controls")!);
    expect(list!.classList).not.toContain("hidden");
  });
});

describe("EBD box with a list the filters left empty", () => {
  it("says so before anything is typed", async () => {
    await open("?formatversion=FV2610&rolle=NB");
    await focus(ebdBox());
    expect(ebdBox().value).toBe("");
    const region =
      ebdBox().parentElement!.parentElement!.querySelector('[role="status"]')!;
    expect(region.textContent!.trim()).toBe("Keine Treffer");
  });
});
