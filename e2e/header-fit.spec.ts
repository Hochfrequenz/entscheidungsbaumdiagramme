import type { Locator, Page } from "@playwright/test";

import { expect, noSidewaysScroll, openEbd, test } from "./fixtures.ts";

const NAME = "MCP: mit KI-Agent verbinden";

const actions = (page: Page) => ({
  mcp: page.getByRole("button", { name: NAME }),
  svg: page.getByRole("button", { name: "Export SVG" }),
  puml: page.getByRole("button", { name: "Export PUML" }),
  logout: page.getByRole("button", { name: "Abmelden" }),
});

/** Inside the viewport, and a press in the middle reaches it. */
async function expectReachable(target: Locator, name: string) {
  const reachable = await target.evaluate((element) => {
    const box = element.getBoundingClientRect();
    const hit = document.elementFromPoint(
      box.x + box.width / 2,
      box.y + box.height / 2,
    );
    return (
      box.width > 0 &&
      box.left >= 0 &&
      box.top >= 0 &&
      box.right <= window.innerWidth &&
      box.bottom <= window.innerHeight &&
      element.contains(hit)
    );
  });
  expect(reachable, name).toBe(true);
}

// Export and Abmelden show their words from 1680 px, the MCP button from 1880 px.
for (const width of [1280, 1440, 1600, 1679, 1680, 1728, 1879, 1880, 1920]) {
  test(`the header fits at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await openEbd(page);
    const { mcp, svg, puml, logout } = actions(page);

    expect(await noSidewaysScroll(page)).toBe(true);
    for (const [name, target] of [
      ["brand", page.locator("header").getByText("Entscheidungsbaumdiagramme")],
      ["Formatversion", page.locator("#format-version-select")],
      ["EBD", page.locator("#ebd-input")],
      ["result", page.locator("#result-select")],
      ["MCP", mcp],
      ["SVG", svg],
      ["PUML", puml],
      ["Abmelden", logout],
    ] as const) {
      await expectReachable(target, name);
    }

    const words = width >= 1680;
    const mcpWord = width >= 1880;
    for (const [button, short, long] of [
      [svg, "SVG", "Export SVG"],
      [puml, "PUML", "Export PUML"],
    ] as const) {
      // innerText: what is shown, unlike the accessible name
      expect((await button.innerText()).trim()).toBe(words ? long : short);
      await expect(button).toHaveAttribute("title", long);
    }
    expect((await logout.innerText()).trim()).toBe(words ? "Abmelden" : "");

    for (const [name, button] of Object.entries({ mcp, svg, puml, logout })) {
      expect((await button.boundingBox())!.height, name).toBe(48);
    }
    const widthOf = async (button: Locator) =>
      (await button.boundingBox())!.width;
    if (!words) expect(await widthOf(logout)).toBe(48);
    else expect(await widthOf(logout)).toBeGreaterThan(48);
    // the word "MCP" is in the DOM for screen readers either way, so measure the button
    if (!mcpWord) expect(await widthOf(mcp)).toBe(48);
    else expect(await widthOf(mcp)).toBeGreaterThan(48);

    for (const select of ["#format-version-select", "#result-select"]) {
      await expect(page.locator(select)).toHaveCSS("text-overflow", "ellipsis");
    }

    await mcp.click();
    const panel = (await page
      .getByRole("dialog", { name: NAME })
      .boundingBox())!;
    const button = (await mcp.boundingBox())!;
    expect(panel.y).toBeGreaterThanOrEqual(button.y + button.height);
    expect(
      Math.abs(panel.x + panel.width - (button.x + button.width)),
    ).toBeLessThan(1);
    expect(panel.x).toBeGreaterThanOrEqual(0);
    expect(panel.x + panel.width).toBeLessThanOrEqual(width);
    expect(panel.y + panel.height).toBeLessThanOrEqual(900);
  });
}
