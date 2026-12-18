import adapter from "@sveltejs/adapter-static";
import { vitePreprocess } from "@sveltejs/vite-plugin-svelte";
import { sveltekit } from "@sveltejs/kit/vite";
import { defineConfig } from "vitest/config";
import path from "path";

export default defineConfig({
  plugins: [
    sveltekit({
      preprocess: vitePreprocess(),
      adapter: adapter({
        pages: "build",
        assets: "build",
        fallback: "404.html",
        precompress: true,
        strict: true,
      }),
      // kit 3 checks _app/version.json hourly by default; nothing here uses the "updated" signal.
      version: { pollInterval: 0 },
    }),
  ],
  build: {
    // vite 8 minifies CSS with Lightning CSS and would emit range media queries
    // (`@media (width>=…)`), which Safari/iOS < 16.4 ignore. Keep the vite 7 CSS baseline.
    cssTarget: ["chrome107", "edge107", "firefox104", "safari16"],
  },
  resolve: {
    alias: {
      $server: path.resolve("./src/server"),
      $src: path.resolve("./src"),
    },
    // Component tests mount Svelte components in jsdom, so vitest needs Svelte's client build.
    ...(process.env.VITEST ? { conditions: ["browser"] } : {}),
  },
  test: {
    // mcp/ is a separate package with its own tests.
    include: ["src/**/*.test.ts"],
    environment: "node",
  },
  server: {
    fs: {
      allow: ["./static"],
    },
  },
});
