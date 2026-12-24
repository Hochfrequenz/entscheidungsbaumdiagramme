// @vitest-environment jsdom
// The tabs of /mcp-info by keyboard.
import { flushSync, mount, unmount } from "svelte";
import { afterEach, beforeEach, describe, expect, it } from "vitest";

import Tabs from "#lib/components/shared/tabs.svelte";

let mounted: Record<string, unknown> | undefined;

const tabs = () => [...document.querySelectorAll<HTMLElement>('[role="tab"]')];
const selected = () =>
  tabs().findIndex((tab) => tab.getAttribute("aria-selected") === "true");

// from the middle tab, so that every key has somewhere to go
function press(key: string, init: Partial<Record<string, boolean>> = {}) {
  const event = new KeyboardEvent("keydown", {
    key,
    bubbles: true,
    cancelable: true,
    ...init,
  });
  tabs()[1].dispatchEvent(event);
  flushSync();
  return event;
}

beforeEach(() => {
  mounted = mount(Tabs as unknown as Parameters<typeof mount>[0], {
    target: document.body,
    props: {
      tabs: ["a", "b", "c"].map((id) => ({ id, label: id })),
      name: "test",
      label: "Test",
    },
  });
  flushSync();
  tabs()[1].click();
  flushSync();
});

afterEach(() => {
  if (mounted) unmount(mounted);
  mounted = undefined;
  document.body.innerHTML = "";
});

describe.each([
  ["ArrowLeft", 0],
  ["ArrowRight", 2],
  ["Home", 0],
  ["End", 2],
])("%s on a tab", (key, target) => {
  it("moves to the tab", () => {
    expect(press(key).defaultPrevented).toBe(true);
    expect(selected()).toBe(target);
  });

  it.each([
    { altKey: true },
    { ctrlKey: true },
    { metaKey: true },
    { shiftKey: true },
  ])("is left to the browser with %o", (modifier) => {
    expect(press(key, modifier).defaultPrevented).toBe(false);
    expect(selected()).toBe(1);
  });
});
