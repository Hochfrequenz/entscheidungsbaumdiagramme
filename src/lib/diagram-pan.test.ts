// @vitest-environment jsdom
// Panning the diagram with a pointer (mouse, pen, finger). jsdom has no layout and no touch-action.
import { flushSync, mount, unmount } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const SVG = `<svg xmlns="http://www.w3.org/2000/svg">
  <g class="node"><title>1</title><text>box</text></g>
</svg>`;

let mounted: Record<string, unknown> | undefined;
let wrapper: HTMLElement;
let capture: ReturnType<typeof vi.fn>;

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
    props: { svgContent: SVG },
  });
  flushSync();
  wrapper = document.querySelector<HTMLElement>(".cursor-grab")!;
  capture = vi.fn();
  wrapper.setPointerCapture = capture as (id: number) => void;
});

afterEach(() => {
  if (mounted) unmount(mounted);
  mounted = undefined;
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
});

function pointer(
  type: string,
  x: number,
  y: number,
  init: ConstructorParameters<typeof PointerEvent>[1] = {},
) {
  wrapper.dispatchEvent(
    new PointerEvent(type, {
      bubbles: true,
      clientX: x,
      clientY: y,
      pointerId: 1,
      pointerType: "touch",
      isPrimary: true,
      button: 0,
      buttons: 1,
      ...init,
    }),
  );
  flushSync();
}

const translate = () =>
  /translate\(([^)]*)\)/.exec(
    document.querySelector(".ebdway-root")!.getAttribute("style")!,
  )![1];

describe("panning the diagram", () => {
  it("follows one finger, in both directions", () => {
    pointer("pointerdown", 100, 100);
    pointer("pointermove", 130, 60);
    expect(translate()).toBe("30px, -40px");
    pointer("pointerup", 130, 60, { buttons: 0 });
    pointer("pointermove", 200, 200);
    expect(translate()).toBe("30px, -40px");
  });

  it("ignores a second finger", () => {
    pointer("pointerdown", 100, 100);
    const second = { pointerId: 2, isPrimary: false };
    pointer("pointerdown", 300, 300, second);
    pointer("pointermove", 400, 400, second);
    pointer("pointerup", 400, 400, second);
    expect(translate()).toBe("0px");
    pointer("pointermove", 120, 100);
    expect(translate()).toBe("20px");
  });

  it("stops when the browser cancels the pointer", () => {
    pointer("pointerdown", 100, 100);
    pointer("pointercancel", 100, 100);
    pointer("pointermove", 150, 150);
    expect(translate()).toBe("0px");
  });

  it("stops when the button was released unnoticed", () => {
    pointer("pointerdown", 100, 100, { pointerType: "mouse" });
    pointer("pointermove", 150, 150, { pointerType: "mouse", buttons: 0 });
    expect(translate()).toBe("0px");
  });

  it("does not pan with another mouse button", () => {
    pointer("pointerdown", 100, 100, { pointerType: "mouse", button: 2 });
    pointer("pointermove", 150, 150, { pointerType: "mouse", buttons: 2 });
    expect(translate()).toBe("0px");
  });

  it.each([
    ["mouse", 4],
    ["pen", 4],
    ["touch", 8],
  ])("captures a %s pointer only beyond %i px", (pointerType, tolerance) => {
    pointer("pointerdown", 100, 100, { pointerType });
    pointer("pointermove", 100 + tolerance, 100, { pointerType });
    expect(capture).not.toHaveBeenCalled();
    pointer("pointermove", 101 + tolerance, 100, { pointerType });
    expect(capture).toHaveBeenCalledExactlyOnceWith(1);
  });

  it("keeps the browser from scrolling the page, but not from pinch zoom", () => {
    expect(wrapper.classList).toContain("touch-none");
    expect(wrapper.classList).toContain(
      "supports-[touch-action:pinch-zoom]:touch-pinch-zoom",
    );
  });
});
