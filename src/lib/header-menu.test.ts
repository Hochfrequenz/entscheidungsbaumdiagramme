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

  it("leaves Escape to an open dialog first", async () => {
    await render();
    await press(button());
    const dialog = document.createElement("div");
    dialog.setAttribute("role", "dialog");
    document.getElementById("header-menu-actions")!.append(dialog);
    await escape();
    expect(isOpen()).toBe(true);
    dialog.hidden = true;
    await escape();
    expect(isOpen()).toBe(false);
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
