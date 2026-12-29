// @vitest-environment jsdom
// The cross of the EBD box: one clearing per click, by whatever means it comes.
import { flushSync, mount, unmount } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import EbdInput from "#lib/components/features/ebd-input.svelte";

const onSelect = vi.fn();
let mounted: Record<string, unknown>;

const input = () => document.querySelector<HTMLInputElement>("#ebd-input")!;
const cross = () =>
  document.querySelector<HTMLButtonElement>(
    '[aria-label="Suche zurücksetzen"]',
  )!;

beforeEach(() => {
  onSelect.mockReset();
  mounted = mount(EbdInput, {
    target: document.body,
    props: { selectedEbdCode: "E_0003", onSelect },
  });
  flushSync();
});

afterEach(() => {
  unmount(mounted);
  document.body.innerHTML = "";
});

describe("the clear cross", () => {
  // assistive technology can send all of a click before the cross is gone
  it("clears once for a press and its click", () => {
    const press = new MouseEvent("mousedown", {
      bubbles: true,
      cancelable: true,
    });
    const button = cross();

    button.dispatchEvent(press);
    button.click();
    flushSync();

    expect(onSelect.mock.calls).toEqual([[""]]);
    expect(input().value).toBe("");
    // the press must not take the focus from the input
    expect(press.defaultPrevented).toBe(true);
  });

  it("keeps the focus in the input", () => {
    input().focus();
    input().value = "06";
    input().dispatchEvent(new Event("input", { bubbles: true }));
    flushSync();
    cross().focus();

    cross().click();
    flushSync();

    expect(onSelect.mock.calls).toEqual([[""]]);
    expect(document.activeElement).toBe(input());
  });
});
