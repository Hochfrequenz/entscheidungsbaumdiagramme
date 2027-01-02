import type { Locator, Page } from "@playwright/test";

import {
  EBD_PAGE,
  expect,
  LOCAL,
  noSidewaysScroll,
  openEbd,
  test,
} from "./fixtures.ts";

const NAME = "MCP: mit KI-Agent verbinden";
const PROD = "https://ebd.hochfrequenz.app/mcp";
const question = (key: string) =>
  `Welche Antwortcodes kann ${key} liefern, und wann?`;

const control = (page: Page) => page.getByRole("button", { name: NAME });
const dialog = (page: Page) => page.getByRole("dialog", { name: NAME });

test.describe("the MCP control", () => {
  test("is on /ebd, with its name as tooltip", async ({ page }) => {
    await openEbd(page);

    await expect(control(page)).toBeVisible();
    await expect(control(page)).toHaveAttribute("title", NAME);
  });

  for (const path of ["/", "/mcp-info/"]) {
    test(`is not on ${path}`, async ({ page }) => {
      await page.goto(path);
      await expect(page.locator("h1")).toBeVisible();

      await expect(control(page)).toHaveCount(0);
    });
  }

  for (const [how, open] of [
    ["a click", (button: Locator) => button.click()],
    ["Enter", (button: Locator) => button.press("Enter")],
    ["Space", (button: Locator) => button.press("Space")],
  ] as const) {
    test(`opens and closes with ${how}`, async ({ page }) => {
      await openEbd(page);
      const id = await control(page).getAttribute("aria-controls");
      await expect(control(page)).toHaveAttribute("aria-expanded", "false");
      await expect(dialog(page)).toBeHidden();

      await open(control(page));
      await expect(control(page)).toHaveAttribute("aria-expanded", "true");
      await expect(dialog(page)).toBeVisible();
      await expect(dialog(page)).toHaveAttribute("id", id!);

      await open(control(page));
      await expect(control(page)).toHaveAttribute("aria-expanded", "false");
      await expect(dialog(page)).toBeHidden();
    });
  }

  test("closes on Escape and takes the focus back", async ({ page }) => {
    await openEbd(page);
    await control(page).press("Enter");
    await page.keyboard.press("Tab");
    await expect(
      dialog(page).getByRole("button", { name: "Kopieren" }).first(),
    ).toBeFocused();

    await page.keyboard.press("Escape");

    await expect(dialog(page)).toBeHidden();
    await expect(control(page)).toBeFocused();
  });

  test("closes on a pointer press outside", async ({ page }) => {
    await openEbd(page);
    await control(page).click();
    await expect(dialog(page)).toBeVisible();

    await page.mouse.click(100, 700);

    await expect(dialog(page)).toBeHidden();
  });

  test("closes on a route change that no pointer started", async ({ page }) => {
    await openEbd(page);
    await control(page).click();
    await expect(dialog(page)).toBeVisible();

    // A link clicked by script: no pointer press and no focus change could close the panel
    // here. It stays on /ebd, so the header is not rebuilt either.
    await page.evaluate(() => {
      const link = document.createElement("a");
      link.href = "/ebd/?formatversion=FV2610&ebd=E_0003";
      document.body.append(link);
      link.click();
    });

    await expect(page).toHaveURL(/ebd=E_0003/);
    await expect(control(page)).toHaveAttribute("aria-expanded", "false");
    await expect(dialog(page)).toBeHidden();
  });
});

test.describe("the MCP panel", () => {
  test.beforeEach(async ({ context }) => {
    await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  });

  for (const [url, key] of [
    [EBD_PAGE, "E_0622"],
    ["/ebd/?formatversion=FV2610&ebd=E_0003", "E_0003"],
    // no EBD selected
    ["/ebd/?formatversion=FV2610", "E_0622"],
  ]) {
    test(`has three rows and nothing else on ${url}`, async ({ page }) => {
      await openEbd(page, url);
      await control(page).click();

      await expect(dialog(page).locator(":scope > *")).toHaveCount(3);
      await expect(dialog(page).locator("code")).toHaveText(PROD);
      await expect(dialog(page).locator("div > p")).toHaveText(question(key));
      // text content: the icons of the buttons have none
      const text = await dialog(page).textContent();
      expect(text!.replace(/\s+/g, " ").trim()).toBe(
        `${PROD} ${question(key)} AHB-Tabellen · Fristenkalender · Bedingungsbaum · EBD · MaKo-Prozesse Einrichten →`,
      );
    });
  }

  test("copies exactly the text it shows", async ({ page }) => {
    await openEbd(page);
    await control(page).click();
    const rows = dialog(page).locator(":scope > div");

    for (const [index, expected] of [PROD, question("E_0622")].entries()) {
      const row = rows.nth(index);
      await row.getByRole("button", { name: "Kopieren" }).click();
      await expect(row.getByRole("button", { name: "Kopiert" })).toBeVisible();
      expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(
        expected,
      );
    }
  });

  test("links the other apps and the setup page", async ({ page }) => {
    await openEbd(page);
    await control(page).click();
    const family = dialog(page).getByRole("navigation", {
      name: "MCP-Server der Familie",
    });

    await expect(family.locator('[aria-current="page"]')).toHaveText("EBD");
    await expect(family.getByRole("link", { name: "EBD" })).toHaveCount(0);
    const links = family.locator("p a");
    await expect(links).toHaveCount(4);
    for (const link of await links.all()) {
      await expect(link).toHaveAttribute("href", /\/mcp-info$/);
      await expect(link).toHaveAttribute("target", "_blank");
      await expect(link).toHaveAttribute("rel", "noopener noreferrer");
    }
    // where it leads from /ebd/: a relative href would end up below /ebd/
    const setup = family.getByRole("link", { name: "Einrichten →" });
    expect(
      await setup.evaluate((a) => (a as unknown as { href: string }).href),
    ).toBe(`${LOCAL}/mcp-info/`);
  });

  test("asks nothing from the network to open or copy", async ({ page }) => {
    await openEbd(page);
    await page.waitForLoadState("networkidle");
    const requests: string[] = [];
    page.on("request", (request) => requests.push(request.url()));

    await control(page).click();
    // by row: a clicked button is no longer named "Kopieren"
    const rows = dialog(page).locator(":scope > div");
    await expect(rows).toHaveCount(2);
    for (const row of await rows.all()) {
      await row.getByRole("button").click();
      await expect(row.getByRole("button", { name: "Kopiert" })).toBeVisible();
    }

    expect(requests).toEqual([]);
  });

  test("stays inside a 375 px screen", async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 800 });
    await openEbd(page);
    await page.getByRole("button", { name: "Menü" }).click();
    await control(page).click();

    expect(await noSidewaysScroll(page)).toBe(true);
    const box = (await dialog(page).boundingBox())!;
    expect(box.x).toBeGreaterThanOrEqual(0);
    expect(box.x + box.width).toBeLessThanOrEqual(375);
    expect(box.y).toBeGreaterThanOrEqual(0);
    expect(box.y + box.height).toBeLessThanOrEqual(800);
  });
});
