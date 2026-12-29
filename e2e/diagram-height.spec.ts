import { expect, openEbd, test } from "./fixtures.ts";

// Below 1280 px the page scrolls and the frame needs a height of its own, also in a browser
// without `svh` (Chrome < 108, Safari < 15.4; the CSS target is chrome107).
for (const [width, height] of [
  [390, 844],
  [768, 1024],
  [1279, 720],
]) {
  test(`the diagram has a height without svh at ${width}x${height}`, async ({
    page,
  }) => {
    let unknown = 0;
    // an unknown unit drops the declaration, as `svh` does in such a browser
    await page.route("**/*.css", async (route) => {
      const response = await route.fetch();
      const body = (await response.text()).replace(/(\d)svh\b/g, (_, digit) => {
        unknown++;
        return `${digit}unknown`;
      });
      await route.fulfill({ response, body });
    });
    await page.setViewportSize({ width, height });
    await openEbd(page);

    expect(unknown).toBeGreaterThan(0);
    const frame = (await page.getByTestId("diagram-frame").boundingBox())!;
    expect(frame.height).toBeGreaterThan(200);
  });
}
