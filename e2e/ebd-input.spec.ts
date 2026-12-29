import type { Page } from "@playwright/test";

import { expect, openEbd, test } from "./fixtures.ts";

const box = (page: Page) => page.locator("#ebd-input");
const cross = (page: Page) =>
  page.getByRole("button", { name: "Suche zurücksetzen" });

/** The field is empty and no EBD is selected any more. */
async function expectCleared(page: Page) {
  await expect(box(page)).toHaveValue("");
  await expect(cross(page)).toHaveCount(0);
  await expect(page).not.toHaveURL(/ebd=E_/);
}

test("the cross clears the EBD box by mouse", async ({ page }) => {
  await openEbd(page);
  await cross(page).click();
  await expectCleared(page);
});

for (const key of ["Enter", "Space"]) {
  test(`the cross clears the EBD box by ${key}`, async ({ page }) => {
    await openEbd(page);
    await box(page).click();
    await page.keyboard.type("06");
    await page.keyboard.press("Tab");
    await expect(cross(page)).toBeFocused();
    await page.keyboard.press(key);

    await expectCleared(page);
    await expect(box(page)).toBeFocused();
  });
}

test.describe("on a phone", () => {
  test.use({ hasTouch: true, viewport: { width: 390, height: 844 } });

  test("the cross clears the EBD box by touch", async ({ page }) => {
    await openEbd(page);
    await page.getByRole("button", { name: "Menü" }).tap();
    await box(page).tap();
    await page.keyboard.type("06");
    await cross(page).tap();

    await expectCleared(page);
    await expect(box(page)).toBeFocused();
  });
});
