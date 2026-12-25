import {
  expect,
  fontsLoaded,
  LOCAL,
  noSidewaysScroll,
  test,
} from "./fixtures.ts";

// The stage host, answered by the local server: the app sees a visitor without a session there.
const STAGE = "http://ebd-stage.hochfrequenz.app";

test.describe("without a login", () => {
  test.beforeEach(async ({ context }) => {
    // registered after the fixture's block, so it wins for this host
    await context.route(`${STAGE}/**`, async (route) => {
      const url = route.request().url().replace(STAGE, LOCAL);
      await route.fulfill({ response: await route.fetch({ url }) });
    });
  });

  test("shows /mcp-info with the URL of its own host", async ({ page }) => {
    await page.goto(`${STAGE}/mcp-info/`);

    await expect(
      page.getByRole("heading", { level: 1, name: "MCP-Integration" }),
    ).toBeVisible();
    await expect(page.locator("pre").first()).toHaveText(`${STAGE}/mcp`);
    await expect(page).toHaveURL(`${STAGE}/mcp-info/`);
  });

  // the control for the test above: this visitor really is logged out
  test("sends the same visitor away from /ebd", async ({ page }) => {
    await page.goto(`${STAGE}/ebd/`);

    await expect(page).toHaveURL(`${STAGE}/`);
    await expect(
      page.getByRole("button", { name: "Jetzt öffnen" }),
    ).toBeVisible();
  });
});

for (const width of [375, 1280]) {
  test(`the example questions fit at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await page.goto("/mcp-info/");
    await fontsLoaded(page);

    expect(await noSidewaysScroll(page)).toBe(true);
    const card = (await page.locator("section > div").boundingBox())!;
    const rows = page.getByTestId("fragen").locator("li");
    await expect(rows).toHaveCount(3);
    for (const row of await rows.all()) {
      const box = (await row.boundingBox())!;
      const text = (await row.locator("span").boundingBox())!;
      const button = (await row.getByRole("button").boundingBox())!;
      expect(box.x).toBeGreaterThanOrEqual(card.x);
      expect(box.x + box.width).toBeLessThanOrEqual(card.x + card.width);
      // beside the text, not under or over it
      expect(text.x + text.width).toBeLessThanOrEqual(button.x);
      expect(button.y).toBeLessThan(text.y + text.height);
      expect(button.y + button.height).toBeGreaterThan(text.y);
      expect(button.x + button.width).toBeLessThanOrEqual(box.x + box.width);
      await expect(row.locator("span")).not.toHaveCSS("font-family", /mono/i);
    }
  });
}

test("a question row puts its text on the clipboard", async ({
  context,
  page,
}) => {
  await context.grantPermissions(["clipboard-read", "clipboard-write"]);
  await page.goto("/mcp-info/");

  const row = page.getByTestId("fragen").locator("li").nth(1);
  await row.getByRole("button", { name: "Kopieren" }).click();

  await expect(row.getByRole("button", { name: "Kopiert" })).toBeVisible();
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(
    "Welche EBDs gehören zum Prüfidentifikator 55001?",
  );
});
