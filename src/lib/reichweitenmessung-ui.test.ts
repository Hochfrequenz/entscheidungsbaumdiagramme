// @vitest-environment jsdom
// The Reichweitenmessung UI (footer link and /reichweitenmessung/ page) may only appear when an
// Umami website id is configured at runtime.
import { flushSync, mount, tick, unmount } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const goto = vi.fn();

vi.mock("$app/navigation", () => ({ goto }));
vi.mock("$app/env", () => ({ browser: true }));
vi.mock("$app/paths", () => ({
  asset: (path: string) => `/${path}`,
  resolve: (path: string) => (path.startsWith("/") ? path : `/${path}`),
}));

let mounted: Record<string, unknown> | undefined;

async function render(
  load: () => Promise<{ default: Parameters<typeof mount>[0] }>,
) {
  const { default: Component } = await load();
  mounted = mount(Component, { target: document.body });
  flushSync();
  await tick();
}

function setWebsiteId(umamiWebsiteId: string) {
  window.__APP_CONFIG__ = { umamiWebsiteId };
}

beforeEach(() => {
  goto.mockReset();
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise(() => {})), // version.json never arrives
  );
  window.localStorage.clear();
});

afterEach(() => {
  if (mounted) unmount(mounted);
  mounted = undefined;
  document.body.innerHTML = "";
  delete window.__APP_CONFIG__;
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

function reichweitenmessungLink() {
  return [...document.querySelectorAll("a")].find(
    (a) => a.textContent?.trim() === "Reichweitenmessung",
  );
}

describe("footer", () => {
  const loadFooter = () =>
    import("#lib/components/shared/footer.svelte") as never;

  it("shows the Reichweitenmessung link with a website id", async () => {
    setWebsiteId("0a1b2c3d");
    await render(loadFooter);
    expect(reichweitenmessungLink()?.getAttribute("href")).toBe(
      "/reichweitenmessung/",
    );
  });

  it("has no Reichweitenmessung link without a website id", async () => {
    for (const id of [undefined, "", "  "]) {
      if (id !== undefined) setWebsiteId(id);
      await render(loadFooter);
      expect(reichweitenmessungLink()).toBeUndefined();
      unmount(mounted!);
      mounted = undefined;
    }
  });
});

describe("/reichweitenmessung/", () => {
  const loadPage = () =>
    import("../routes/reichweitenmessung/+page.svelte") as never;

  it("shows the opt-out switch with a website id", async () => {
    setWebsiteId("0a1b2c3d");
    await render(loadPage);
    expect(document.querySelector("h1")?.textContent).toBe(
      "Reichweitenmessung",
    );
    expect(document.querySelector("button")).not.toBeNull();
    expect(goto).not.toHaveBeenCalled();
  });

  it("renders nothing and redirects to the start page without a website id", async () => {
    for (const id of [undefined, "", "  "]) {
      if (id !== undefined) setWebsiteId(id);
      await render(loadPage);
      expect(document.querySelector("h1")).toBeNull();
      expect(document.querySelector("button")).toBeNull();
      expect(goto).toHaveBeenCalledWith("/", { replace: true });
      unmount(mounted!);
      mounted = undefined;
      goto.mockReset();
    }
  });

  it("explains it when localStorage is unavailable", async () => {
    setWebsiteId("0a1b2c3d");
    vi.spyOn(window, "localStorage", "get").mockImplementation(() => {
      throw new Error("blocked");
    });
    await render(loadPage);
    expect(document.body.textContent).toContain("keinen lokalen Speicher");
    expect(document.querySelector("button")).toBeNull();
  });
});
