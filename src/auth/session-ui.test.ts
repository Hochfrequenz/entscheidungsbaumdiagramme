// @vitest-environment jsdom
// What a visitor sees without a session, and when the logout cannot be done.
import { createAuth0Client } from "@auth0/auth0-spa-js";
import { createRawSnippet, flushSync, mount, unmount } from "svelte";
import { get } from "svelte/store";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import auth from "$src/auth/authService";
import { isAuthenticated } from "$src/store";

vi.mock("@auth0/auth0-spa-js", () => ({ createAuth0Client: vi.fn() }));
vi.mock("$app/navigation", () => ({ goto: vi.fn() }));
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

const sdk = {
  isAuthenticated: vi.fn(),
  getUser: vi.fn(),
  logout: vi.fn(),
  handleRedirectCallback: vi.fn(),
};

let mounted: Record<string, unknown> | undefined;

async function open(component: string, props: Record<string, unknown> = {}) {
  const { default: Component } = (await import(component)) as unknown as {
    default: Parameters<typeof mount>[0];
  };
  mounted = mount(Component, { target: document.body, props });
  flushSync();
}

const settle = () => new Promise((done) => setTimeout(done));

beforeEach(async () => {
  vi.resetAllMocks();
  vi.spyOn(console, "error").mockImplementation(() => {});
  sdk.isAuthenticated.mockResolvedValue(true);
  sdk.getUser.mockResolvedValue({ email: "someone@example.test" });
  vi.mocked(createAuth0Client).mockResolvedValue(sdk as never);
  // the footer asks for the version of the build
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue({ ok: false, json: async () => ({}) }),
  );
  window.localStorage.clear();
  window.sessionStorage.clear();
});

afterEach(() => {
  if (mounted) unmount(mounted);
  mounted = undefined;
  document.body.innerHTML = "";
  isAuthenticated.set(false);
  vi.unstubAllGlobals();
});

describe("a page that needs a login", () => {
  const children = createRawSnippet(() => ({
    render: () => `<p id="target">the page</p>`,
  }));

  async function visit(url: string) {
    // dev builds count as logged in: the session is what checkAuth says
    vi.spyOn(auth, "createClient").mockResolvedValue(sdk as never);
    window.history.replaceState({}, "", url);
    await open("../routes/+layout.svelte", { children });
    await settle();
    flushSync();
  }

  const shown = () => document.querySelector("#target") !== null;

  it("is not shown to a visitor on the way to the start page", async () => {
    vi.spyOn(auth, "checkAuth").mockResolvedValue(false);

    await visit("/ebd/?ebd=E_0003");

    expect(shown()).toBe(false);
    expect(document.body.textContent).toContain("Loading...");
  });

  it("is shown to someone who is logged in", async () => {
    vi.spyOn(auth, "checkAuth").mockImplementation(async () => {
      isAuthenticated.set(true);
      return true;
    });

    await visit("/ebd/?ebd=E_0003");

    expect(shown()).toBe(true);
  });

  it.each(["/", "/mcp-info/", "/reichweitenmessung/"])(
    "does not hide the public page %s",
    async (url) => {
      vi.spyOn(auth, "checkAuth").mockResolvedValue(false);

      await visit(url);

      expect(shown()).toBe(true);
    },
  );
});

describe("Abmelden", () => {
  const button = () =>
    document.querySelector<HTMLButtonElement>('[aria-label="Abmelden"]')!;
  const message = () => document.querySelector('[role="alert"]');

  async function press() {
    button().click();
    await settle();
    flushSync();
  }

  beforeEach(async () => {
    await auth.createClient();
    isAuthenticated.set(true);
    await open("../lib/components/shared/auth-button.svelte");
    await settle();
  });

  it("says so when it did not work, and can be tried again", async () => {
    sdk.logout.mockRejectedValueOnce(new Error("The operation is insecure."));

    await press();

    expect(message()?.textContent).toContain("Abmelden hat nicht geklappt");
    expect(get(isAuthenticated)).toBe(true);
    expect(button()).not.toBeNull();

    await press();

    expect(message()).toBeNull();
    expect(get(isAuthenticated)).toBe(false);
  });

  it("lets the message be closed", async () => {
    sdk.logout.mockRejectedValue(new Error("denied"));
    await press();

    message()!.querySelector("button")!.click();
    flushSync();

    expect(message()).toBeNull();
  });

  it("remembers the page again after it did not work", async () => {
    sdk.logout.mockRejectedValue(new Error("denied"));
    await press();

    auth.rememberReturnTo("/ebd/?ebd=E_0003");

    expect(window.sessionStorage.getItem("auth:returnTo")).toBe(
      "/ebd/?ebd=E_0003",
    );
  });

  it("shows no message when it works", async () => {
    await press();

    expect(sdk.logout).toHaveBeenCalledOnce();
    expect(message()).toBeNull();
  });
});
