// @vitest-environment jsdom
// The small controls of /ebd are at least 40 px to tap below xl (rule M6). jsdom has no layout, so
// this checks the classes and that the whole arrow button works; the hit areas were measured with
// elementFromPoint in a browser.
import { flushSync, mount, tick, unmount } from "svelte";
import { afterEach, describe, expect, it, vi } from "vitest";

vi.mock("$app/navigation", () => ({ goto: vi.fn(), beforeNavigate: vi.fn() }));
vi.mock("$app/env", () => ({ browser: true }));
vi.mock("$app/paths", () => ({
  asset: (path: string) => `/${path}`,
  resolve: (path: string) => (path.startsWith("/") ? path : `/${path}`),
}));
vi.mock("$src/auth/authService", () => ({
  default: { checkAuth: vi.fn(), logout: vi.fn() },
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

const expectClasses = (target: Element, classes: string) => {
  for (const name of classes.split(" ")) {
    expect(target.classList, name).toContain(name);
  }
};

const BOX_40 = "max-xl:h-10 max-xl:w-10";
// an invisible area around a 24 px cross: 8 px on every side
const CROSS_AREA =
  "max-xl:relative max-xl:before:absolute max-xl:before:-inset-2";
// an invisible area above and below a 24 px chip
const CHIP_AREA =
  "max-xl:relative max-xl:before:absolute max-xl:before:inset-x-0 max-xl:before:-inset-y-2";

// a filter chip is 32 px high with a 2 px border; the area is measured from inside the border
const FILTER_CHIP_AREA =
  "max-xl:relative max-xl:before:absolute max-xl:before:inset-x-0 max-xl:before:-inset-y-1.5";

const ebds = ["E_0002", "E_0003", "E_0004"].map((ebd_code) => ({
  ebd_code,
  ebd_name: `${ebd_code} Test`,
  pruefidentifikatoren: ["19204"],
}));

describe("tap targets below xl", () => {
  it("navigates from anywhere on the previous and next button, not only from the icon", async () => {
    const onSelect = vi.fn();
    await render("#lib/components/features/ebd-navigation.svelte", {
      currentEbds: ebds,
      selectedEbdCode: "E_0003",
      currentFormatVersion: "FV2610",
      onSelect,
    });
    const [previous, next] = document.querySelectorAll("button");
    previous.click();
    expect(onSelect).toHaveBeenLastCalledWith("E_0002");
    next.click();
    expect(onSelect).toHaveBeenLastCalledWith("E_0004");
  });

  it("puts previous and next side by side as 40 px buttons", async () => {
    await render("#lib/components/features/ebd-navigation.svelte", {
      currentEbds: ebds,
      onSelect: vi.fn(),
    });
    expectClasses(element("div"), "max-xl:flex-row");
    for (const button of document.querySelectorAll("button")) {
      expectClasses(button, BOX_40);
    }
  });

  it("gives the clear cross of the EBD search a 40 px button", async () => {
    await render("#lib/components/features/ebd-input.svelte", {
      ebds,
      selectedEbdCode: "E_0003",
      onSelect: vi.fn(),
    });
    expectClasses(
      element('[aria-label="Suche zurücksetzen"]'),
      `${BOX_40} max-xl:right-0`,
    );
  });

  it("gives the clear cross of the section filter a 40 px button", async () => {
    await render("#lib/components/features/filter-section-input.svelte", {
      formatVersion: "FV2610",
      onSelect: vi.fn(),
    });
    const input = element("#section-search") as HTMLInputElement;
    input.dispatchEvent(new FocusEvent("focus")); // only a focused box is typed into
    input.value = "Lieferbeginn";
    input.dispatchEvent(new Event("input", { bubbles: true }));
    await tick();
    expectClasses(
      element('[aria-label="Prozessfilter zurücksetzen"]'),
      `${BOX_40} max-xl:right-0`,
    );
  });

  it("makes the zoom buttons and the way chip cross 40 px", async () => {
    await render("#lib/components/features/svg-container.svelte", {
      svgContent: `<svg xmlns="http://www.w3.org/2000/svg">
        <g class="node"><title>Start</title></g>
        <g class="node"><title>A01</title><text>result</text></g>
        <g class="edge"><title>Start-&gt;A01</title><path d="M0 0" /></g>
      </svg>`,
    });
    for (const label of [
      "Vergrößern",
      "Verkleinern",
      "100% – Zoom zurücksetzen",
    ]) {
      expectClasses(
        element(`[aria-label="${label}"]`),
        "max-xl:h-10 max-xl:w-10",
      );
    }
    // the graph is read after a timeout
    await vi.waitFor(() => expect(element(".ebdway-clickable")).not.toBeNull());
    element(".ebdway-clickable text").dispatchEvent(
      new MouseEvent("click", { bubbles: true }),
    );
    await tick();
    expectClasses(element('[aria-label="Hervorhebung aufheben"]'), CROSS_AREA);
  });

  it.each([
    ["role", { roles: { FV2610: ["LF", "NB"] } }],
    ["chapter", { chapter: { FV2610: ["GPKE", "WiM"] } }],
  ])(
    "makes the %s select and its filter chips 40 px to tap",
    async (kind, options) => {
      for (const selected of [
        [],
        Object.values(Object.values(options)[0])[0],
      ]) {
        if (mounted) unmount(mounted);
        document.body.innerHTML = "";
        await render(`#lib/components/features/filter-${kind}-select.svelte`, {
          formatVersion: "FV2610",
          ...options,
          selected,
          onSelect: vi.fn(),
        });
        // the select cannot take a ::before; it grows itself, the margin keeps the box as it was
        expectClasses(element(`#${kind}-select`), "max-xl:h-10 max-xl:-my-2");
        const chips = document.querySelectorAll("button");
        expect(chips).toHaveLength(selected.length || 1); // or the "alle" chip
        for (const chip of chips) expectClasses(chip, FILTER_CHIP_AREA);
      }
    },
  );

  it("adds hit areas to the Prüfi chip cross, the Prüfi links and Prozesse, and keeps them apart", async () => {
    window.history.replaceState(
      {},
      "",
      "/ebd/?formatversion=FV2610&ebd=E_0003&pruefi=19204",
    );
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: true, text: async () => "<svg></svg>" }),
    );
    await render("../routes/ebd/+page.svelte", {
      data: {
        ebds: { FV2610: ebds },
        formatVersions: [{ code: "FV2610", detailedFormatVersion: "FV2610" }],
        metadata: {
          FV2610: {
            E_0003: {
              metadata: {
                pruefidentifikatoren: [
                  { format_version: "FV2610", pruefidentifikator: "19204" },
                ],
              },
            },
          },
        },
        roles: {},
        chapters: {},
        initialState: {
          formatVersion: "",
          ebd: "",
          roles: [],
          chapters: [],
          ebdList: [],
        },
      },
    });
    await vi.waitFor(() =>
      expect(element('[data-testid="prozesse-link"]')).not.toBeNull(),
    );

    const cross = element('[aria-label="Filter Prüfidentifikator entfernen"]');
    const link = element('a[title^="AHB 19204"]');
    expectClasses(cross, CROSS_AREA);
    expectClasses(link, CHIP_AREA);
    expectClasses(element('[data-testid="prozesse-link"]'), CHIP_AREA);
    // wrapped rows are 16 px apart, so that the areas of two rows do not overlap
    expectClasses(cross.closest("div")!, "max-xl:pb-4");
    expectClasses(link.parentElement!, "max-xl:gap-y-4");
    expectClasses(link.parentElement!.parentElement!, "max-xl:gap-y-4");
  });
});
