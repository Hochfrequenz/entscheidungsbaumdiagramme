import { defineConfig, devices } from "@playwright/test";

const PORT = 4173;

// Browser tests of what jsdom cannot do: layout, focus, navigation and the clipboard.
// They run against the built site, so `npm run build` comes first.
export default defineConfig({
  testDir: "./e2e",
  forbidOnly: !!process.env.CI,
  workers: 1,
  reporter: "list",
  use: {
    ...devices["Desktop Chrome"],
    baseURL: `http://localhost:${PORT}`,
  },
  webServer: {
    command: `npm run preview -- --port ${PORT} --strictPort`,
    url: `http://localhost:${PORT}`,
    // never test whatever another server on this port happens to serve
    reuseExistingServer: false,
  },
});
