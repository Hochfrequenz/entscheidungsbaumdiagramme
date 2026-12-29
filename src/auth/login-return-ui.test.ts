// @vitest-environment jsdom
// What the layout, which completes a login, does with the URL of a page load.
import { flushSync, mount, unmount } from "svelte";
import { get } from "svelte/store";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import auth from "$src/auth/authService";
import { isAuthenticated, loginError } from "$src/store";

vi.mock("$app/navigation", () => ({
  beforeNavigate: vi.fn(),
  goto: vi.fn(),
}));
vi.mock("$app/env", () => ({ browser: true }));
vi.mock("$app/paths", () => ({
  asset: (path: string) => `/${path}`,
  resolve: (path: string) => (path.startsWith("/") ? path : `/${path}`),
}));
vi.mock("$app/state", () => ({
  page: {
    get url() {
      return new URL(window.location.href);
    },
  },
}));
vi.mock("$src/auth/authService", () => ({
  default: {
    createClient: vi.fn(),
    handleRedirectCallback: vi.fn(),
    checkAuth: vi.fn(),
    rememberReturnTo: vi.fn(),
    logout: vi.fn(),
  },
}));

const sdk = vi.mocked(auth);
let mounted: Record<string, unknown> | undefined;

// what SvelteKit's router keeps on a history entry; without it, Back and Forward only change the URL
const ROUTER_STATE = { "sveltekit:metadata": { historyIndex: 1 } };

async function open(component: string, url: string) {
  window.history.replaceState(ROUTER_STATE, "", url);
  const { default: Component } = (await import(component)) as unknown as {
    default: Parameters<typeof mount>[0];
  };
  mounted = mount(Component, { target: document.body });
  flushSync();
  await vi.waitFor(() => expect(sdk.checkAuth).toHaveBeenCalled());
  await new Promise((done) => setTimeout(done));
}

const address = () => window.location.pathname + window.location.search;

beforeEach(() => {
  vi.resetAllMocks();
  vi.spyOn(console, "error").mockImplementation(() => {});
  // A return that cannot be completed: a used or bogus code.
  sdk.handleRedirectCallback.mockResolvedValue({ ok: false });
  // the footer asks for the version of the build
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({ ok: false, json: async () => ({}) }),
  );
});

afterEach(() => {
  if (mounted) unmount(mounted);
  mounted = undefined;
  document.body.innerHTML = "";
  isAuthenticated.set(false);
  loginError.set(null);
  vi.unstubAllGlobals();
});

const loggedIn = () =>
  sdk.checkAuth.mockImplementation(async () => {
    isAuthenticated.set(true);
    return true;
  });

const ORDINARY = ["/?postcode=1", "/mcp-info/?utm_code=x", "/?state=xyz"];
const FAILED = ["/?code=abc&state=xyz", "/?error=access_denied&state=xyz"];

describe("layout", () => {
  const component = "../routes/+layout.svelte";

  it.each(ORDINARY)("leaves %s alone", async (url) => {
    await open(component, url);

    expect(sdk.handleRedirectCallback).not.toHaveBeenCalled();
    expect(address()).toBe(url);
    expect(get(loginError)).toBeNull();
  });

  it.each(FAILED)("completes %s and cleans the URL", async (url) => {
    await open(component, url);

    expect(sdk.handleRedirectCallback).toHaveBeenCalledOnce();
    expect(address()).toBe("/");
  });

  it.each(FAILED)("keeps the router's history state for %s", async (url) => {
    await open(component, url);

    expect(window.history.state).toEqual(ROUTER_STATE);
  });
});

// The layout renders the button only after it has cleaned the URL.
describe("auth button", () => {
  it.each(FAILED)("leaves %s to the layout", async (url) => {
    await open("../lib/components/shared/auth-button.svelte", url);

    expect(sdk.handleRedirectCallback).not.toHaveBeenCalled();
    expect(address()).toBe(url);
  });
});

describe("the message after a return", () => {
  const layout = "../routes/+layout.svelte";

  it.each(FAILED)("is shown when %s failed", async (url) => {
    await open(layout, url);

    expect(get(loginError)).toBe("return");
  });

  it("is not shown to someone who is logged in already", async () => {
    loggedIn();

    await open(layout, "/?code=old&state=old");

    expect(get(loginError)).toBeNull();
    expect(address()).toBe("/");
  });

  it("is shown when the login client cannot be created", async () => {
    sdk.createClient.mockRejectedValue(new Error("insecure origin"));
    window.history.replaceState(ROUTER_STATE, "", "/?code=abc&state=xyz");
    const { default: Component } = await import("../routes/+layout.svelte");
    mounted = mount(Component, { target: document.body });

    await vi.waitFor(() => expect(get(loginError)).toBe("return"));
    expect(address()).toBe("/");
    expect(window.history.state).toEqual(ROUTER_STATE);
  });

  it("is shown when checking the session fails after a failed return", async () => {
    sdk.checkAuth.mockRejectedValue(new Error("no session"));

    await open(layout, "/?code=abc&state=xyz");

    expect(get(loginError)).toBe("return");
  });
});
