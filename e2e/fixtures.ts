import { expect, type Page, test as base } from "@playwright/test";

export const LOCAL = "http://localhost:4173";

// Nothing leaves the machine, and the date does not depend on the day the tests run.
// No login is involved: the app counts a visitor on `localhost` as logged in
// (`authService.ts`), and on any other host as logged out.
export const test = base.extend({
  context: async ({ context }, use) => {
    await context.route(
      (url) => url.hostname !== "localhost",
      (route) => route.abort(),
    );
    await context.clock.setFixedTime(new Date("2026-12-25T12:00:00+01:00"));
    await use(context);
    // a route handler may still be fetching when a test ends
    await context.unrouteAll({ behavior: "ignoreErrors" });
  },
});

export { expect };

export const EBD_PAGE = "/ebd/?formatversion=FV2610&ebd=E_0622";

/** Opens the /ebd page and waits until the diagram and the web fonts are there. */
export async function openEbd(page: Page, url = EBD_PAGE) {
  await page.goto(url);
  // by attribute: below 1280 px the buttons are in the closed menu, hidden to `getByRole`
  const exportButton = (name: string) =>
    page.locator(`button[aria-label="Export ${name}"]`);
  await exportButton("SVG").waitFor({ state: "attached" });
  if (url.includes("ebd=")) {
    await page.locator('[data-testid="diagram-frame"] svg').first().waitFor();
    // the PUML button shows up once the file was found
    await exportButton("PUML").waitFor({ state: "attached" });
  }
  await fontsLoaded(page);
}

/** Layout checks mean nothing with fallback fonts or none at all. */
export async function fontsLoaded(page: Page) {
  await expect
    .poll(() =>
      page.evaluate(async () => {
        await document.fonts.ready;
        return [...document.fonts].some(
          (font) => font.family.includes("Roboto") && font.status === "loaded",
        );
      }),
    )
    .toBe(true);
}

export const noSidewaysScroll = (page: Page) =>
  page.evaluate(
    () => document.documentElement.scrollWidth <= window.innerWidth,
  );
