// @vitest-environment jsdom
// The diagram frame on a phone. jsdom has no layout and no media queries, so this checks the
// classes and the texts; which text shows where was checked in a browser.
import { flushSync, mount, unmount } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

let mounted: Record<string, unknown> | undefined;

beforeEach(async () => {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      observe() {}
      disconnect() {}
    },
  );
  const { default: SvgContainer } =
    (await import("#lib/components/features/svg-container.svelte")) as unknown as {
      default: Parameters<typeof mount>[0];
    };
  mounted = mount(SvgContainer, {
    target: document.body,
    props: { svgContent: `<svg xmlns="http://www.w3.org/2000/svg"></svg>` },
  });
  flushSync();
});

afterEach(() => {
  if (mounted) unmount(mounted);
  mounted = undefined;
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
});

const text = (selector: string) =>
  document.querySelector(selector)?.textContent?.replace(/\s+/g, " ").trim();

describe("diagram frame on a phone", () => {
  it("pads the diagram by 8 px below 640 px and by 80 px from there on", () => {
    const { classList } = document.querySelector(".ebdway-root")!;
    expect(classList).toContain("p-2");
    expect(classList).toContain("sm:p-20");
    expect(classList).not.toContain("p-20");
  });

  it("has a hint for fingers next to the one for the mouse", () => {
    expect(text(".ebdway-hint-touch")).toBe(
      "Ziehen: verschieben. Ergebnis antippen: Weg hervorheben.",
    );
    expect(text(".ebdway-hint-default")).toBe(
      "Strg + Mausrad zum Zoomen, Ziehen zum Verschieben, Ergebnis anklicken: Weg hervorheben",
    );
  });

  it("does not announce the hint as a live message", () => {
    expect(
      document
        .querySelector(".ebdway-hint")!
        .closest("[role='status'], [role='alert'], [aria-live]"),
    ).toBeNull();
  });
});
