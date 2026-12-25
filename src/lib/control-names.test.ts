// @vitest-environment jsdom
// Names and focus marks of the small controls of /ebd. jsdom has no layout, so the focus marks are
// checked by their classes; they were looked at in a browser.
import { flushSync, mount, tick, unmount } from "svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("$app/env", () => ({ browser: true }));
vi.mock("$app/paths", () => ({
  asset: (path: string) => `/${path}`,
  resolve: (path: string) => (path.startsWith("/") ? path : `/${path}`),
}));

let mounted: Record<string, unknown> | undefined;

async function render(path: string, props: Record<string, unknown> = {}) {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      disconnect() {}
    },
  );
  const { default: Component } = (await import(path)) as unknown as {
    default: Parameters<typeof mount>[0];
  };
  mounted = mount(Component, { target: document.body, props });
  flushSync();
  await tick();
}

afterEach(() => {
  if (mounted) unmount(mounted);
  mounted = undefined;
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
});

const element = (selector: string) =>
  document.querySelector<HTMLElement>(selector)!;

const FOCUS_MARK = [
  "focus-visible:outline",
  "focus-visible:outline-2",
  "focus-visible:outline-offset-2",
  "focus-visible:outline-black/70",
];

const expectFocusMark = (target: Element) => {
  for (const name of FOCUS_MARK) {
    expect(target.classList, name).toContain(name);
  }
  expect(target.classList).not.toContain("focus:outline-none");
};

describe("the previous and next EBD arrows", () => {
  it("say what they do", async () => {
    await render("#lib/components/features/ebd-navigation.svelte", {
      onSelect: vi.fn(),
    });

    const names = [...document.querySelectorAll("button")].map((button) =>
      button.getAttribute("aria-label"),
    );
    expect(names).toEqual(["Vorheriges EBD", "Nächstes EBD"]);
  });
});

describe("the zoom reset button", () => {
  const reset = () =>
    [...document.querySelectorAll("button")].find((button) =>
      button.textContent!.includes("%"),
    )!;

  it("has its visible text at the start of its name, also after zooming", async () => {
    await render("#lib/components/features/svg-container.svelte", {
      svgContent: `<svg xmlns="http://www.w3.org/2000/svg"></svg>`,
    });
    const check = () => {
      const text = reset().textContent!.trim();
      expect(reset().getAttribute("aria-label")).toBe(
        `${text} – Zoom zurücksetzen`,
      );
      return text;
    };

    const before = check();
    element('[aria-label="Vergrößern"]').click();
    await tick();

    expect(check()).not.toBe(before);
  });
});

describe.each([
  ["role", { roles: { FV2610: ["LF", "NB"] } }],
  ["chapter", { chapter: { FV2610: ["GPKE", "WiM"] } }],
])("the %s select", (kind, options) => {
  const show = () =>
    render(`#lib/components/features/filter-${kind}-select.svelte`, {
      formatVersion: "FV2610",
      ...options,
      onSelect: vi.fn(),
    });

  it("has a focus mark", async () => {
    await show();

    expectFocusMark(element(`#${kind}-select`));
  });

  it("does not look empty while it has the focus", async () => {
    await show();

    element(`#${kind}-select`).focus();
    await tick();

    expect(element("button").textContent!.trim()).toBe("alle");
  });
});

// the other fields of the header had the same missing mark
describe.each([
  ["format-version-select", "#format-version-select", {}],
  ["ebd-input", "#ebd-input", {}],
  ["filter-section-input", "#section-search", { formatVersion: "FV2610" }],
])("%s", (component, selector, props) => {
  it("has a focus mark", async () => {
    await render(`#lib/components/features/${component}.svelte`, {
      onSelect: vi.fn(),
      ...props,
    });

    expectFocusMark(element(selector));
  });
});

describe.each([
  ["role", "#lib/components/features/filter-role-select.svelte"],
  ["chapter", "#lib/components/features/filter-chapter-select.svelte"],
])("the %s filter with several chips", (name, path) => {
  // the chips push the select out of the box unless it may take the next line
  it("lets the select wrap instead of cutting it off", async () => {
    await render(path, { onSelect: vi.fn(), selected: ["LF", "NB", "MSB"] });

    const box = element(`#${name}-select`).parentElement!;

    expect(box.classList).toContain("flex-wrap");
  });

  // one chip can be wider than the box
  it("lets the text of a long chip wrap", async () => {
    await render(path, { onSelect: vi.fn(), selected: ["LF"] });

    const chip = element(`#${name}-select`).parentElement!.firstElementChild!;

    for (const wanted of [
      "max-w-full",
      "whitespace-normal",
      "[overflow-wrap:anywhere]",
    ]) {
      expect(chip.classList, wanted).toContain(wanted);
    }
  });

  // an empty select would otherwise take a line of its own
  it("asks for little room once all are chosen", async () => {
    const props = {
      onSelect: vi.fn(),
      formatVersion: "FV2610",
      [name === "role" ? "roles" : "chapter"]: { FV2610: ["LF", "NB"] },
    };
    await render(path, { ...props, selected: ["LF", "NB"] });

    const select = element(`#${name}-select`);

    expect(select.classList).toContain("min-w-8");
    expect(select.classList).not.toContain("min-w-[120px]");
  });
});
