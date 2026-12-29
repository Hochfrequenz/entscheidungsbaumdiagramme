import type { Page } from "@playwright/test";

import { expect, LOCAL, openEbd, test } from "./fixtures.ts";

// A visitor on `localhost` counts as logged in, one on 127.0.0.1 does not: the same build, served
// by the same server.
const APP = LOCAL.replace("localhost", "127.0.0.1");

async function openLoggedOut(page: Page) {
  await page.route(`${APP}/**`, async (route) => {
    const url = route.request().url().replace(APP, LOCAL);
    await route.fulfill({ response: await route.fetch({ url }) });
  });
  await page.goto(`${APP}/`);
}

const block = (page: Page, storage: "localStorage" | "sessionStorage") =>
  page.addInitScript((name) => {
    Object.defineProperty(window, name, {
      get: () => {
        throw new Error("The operation is insecure.");
      },
    });
  }, storage);

test("says that blocked storage keeps the login from starting", async ({
  page,
}) => {
  await block(page, "sessionStorage");
  await openLoggedOut(page);
  await page.getByRole("button", { name: "Jetzt öffnen" }).click();

  await expect(page.getByRole("alert")).toContainText(
    "weil dein Browser das Speichern von Website-Daten blockiert",
  );
});

test("starts the login while the storage works", async ({ page }) => {
  await openLoggedOut(page);
  const login = page.waitForRequest((request) =>
    new URL(request.url()).pathname.endsWith("/authorize"),
  );
  await page.getByRole("button", { name: "Jetzt öffnen" }).click();
  await login;
});

// Without `dvh` (Chrome < 108, Safari < 15.4) the message must stay on the screen all the same.
for (const dvh of ["with", "without"]) {
  test(`the logout message stays on the screen ${dvh} dvh`, async ({
    page,
  }) => {
    let unknown = 0;
    if (dvh === "without") {
      await page.route("**/*.css", async (route) => {
        const response = await route.fetch();
        const body = (await response.text()).replace(
          /(\d)dvh\b/g,
          (_, digit) => {
            unknown++;
            return `${digit}unknown`;
          },
        );
        await route.fulfill({ response, body });
      });
    }
    await block(page, "localStorage");
    // a small phone: the logout button is in the menu
    await page.setViewportSize({ width: 320, height: 400 });
    await openEbd(page);
    await page.getByRole("button", { name: "Menü" }).click();
    await page.getByRole("button", { name: "Abmelden" }).click();
    // enlarged text makes the message taller than the screen
    await page.addStyleTag({ content: "html { font-size: 40px }" });

    if (dvh === "without") expect(unknown).toBeGreaterThan(0);
    const box = (await page.getByRole("alert").boundingBox())!;
    expect(box.y).toBeGreaterThanOrEqual(0);
    expect(box.y + box.height).toBeLessThanOrEqual(400);
  });
}
