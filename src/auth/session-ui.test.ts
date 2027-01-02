// @vitest-environment jsdom
// What a visitor sees without a session, and when the logout cannot be done.
import { createAuth0Client } from "@auth0/auth0-spa-js";
import { createRawSnippet, flushSync, mount, unmount } from "svelte";
import { get } from "svelte/store";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import auth from "$src/auth/authService";
import { isAuthenticated, loginError } from "$src/store";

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
  loginWithRedirect: vi.fn(),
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
  loginError.set(null);
  vi.restoreAllMocks();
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

  // a new route, or one that only looks like a public one, stays private
  const routes = Object.keys(import.meta.glob("../routes/**/+page.svelte")).map(
    (file) => file.slice("../routes".length, -"+page.svelte".length),
  );
  const PUBLIC = ["/", "/mcp-info/", "/reichweitenmessung/"];

  it.each([
    ...routes.filter((route) => !PUBLIC.includes(route)),
    "/mcp-info/mehr/",
    "/mcp-infos/",
  ])("is what %s is", async (url) => {
    vi.spyOn(auth, "checkAuth").mockResolvedValue(false);

    await visit(url);

    expect(shown()).toBe(false);
  });
});

// The login keeps its transaction in sessionStorage: without it, it cannot be started.
describe("when the login cannot be started", () => {
  async function start() {
    // jsdom has no layout
    Element.prototype.scrollIntoView = vi.fn();
    sdk.loginWithRedirect.mockRejectedValue(new Error("failed"));
    await open("../routes/+page.svelte");
    document.querySelector("button")!.click();
    await settle();
    flushSync();
    return document.querySelector('[role="alert"]')!.textContent!.trim();
  }
  const button = () => document.querySelector("button")!.textContent!.trim();

  it("names blocked browser storage where that is the cause", async () => {
    vi.spyOn(window, "sessionStorage", "get").mockImplementation(() => {
      throw new Error("The operation is insecure.");
    });
    vi.spyOn(console, "warn").mockImplementation(() => {});

    const message = await start();

    expect(message.replace(/\s+/g, " ")).toBe(
      "Die Anmeldung konnte nicht gestartet werden, weil dein Browser das Speichern von Website-Daten blockiert. Bitte erlaube Cookies und Website-Daten für diese Seite und versuche es noch einmal.",
    );
    expect(button()).toBe("Erneut versuchen");
  });

  it("keeps the other text while the storage works", async () => {
    const message = await start();

    expect(message).toContain("über eine sichere Verbindung (https)");
    expect(button()).toBe("Erneut versuchen");
  });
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

  // jsdom has no layout: the position was measured in a browser, this holds what keeps it on screen
  it("keeps a tall message on the screen and scrollable", async () => {
    sdk.logout.mockRejectedValue(new Error("denied"));
    await press();

    const box = message()!;

    // `vh` for a browser without `dvh` (Chrome < 108, Safari < 15.4), as for the diagram frame
    expect(box.classList).toContain("max-h-[calc(100vh-2rem)]");
    expect(box.classList).toContain(
      "supports-[height:1dvh]:max-h-[calc(100dvh-2rem)]",
    );
    expect(box.classList).toContain("overflow-y-auto");
    // the close button stays in view while the text is scrolled
    expect(box.querySelector("button")!.classList).toContain("sticky");
  });

  it("lets the message be closed", async () => {
    sdk.logout.mockRejectedValue(new Error("denied"));
    await press();

    message()!.querySelector("button")!.click();
    flushSync();

    expect(message()).toBeNull();
  });

  it("says that deleting the website data may not reach the login service", async () => {
    sdk.logout.mockRejectedValue(new Error("denied"));
    await press();

    const text = message()?.textContent?.replace(/\s+/g, " ");

    expect(text).toContain("vielleicht nicht beim Anmeldedienst");
    expect(text).toContain("gemeinsam genutzten Rechnern");
  });

  it("gives the focus back to Abmelden when the message is closed", async () => {
    sdk.logout.mockRejectedValue(new Error("denied"));
    await press();
    const close = message()!.querySelector("button")!;
    close.focus();

    close.click();
    flushSync();

    expect(document.activeElement).toBe(button());
  });

  it("leaves the focus alone when Abmelden is gone", async () => {
    sdk.logout.mockRejectedValue(new Error("denied"));
    await press();
    isAuthenticated.set(false);
    flushSync();
    const elsewhere = document.body.appendChild(
      document.createElement("input"),
    );
    elsewhere.focus();

    message()!.querySelector("button")!.click();
    flushSync();

    expect(message()).toBeNull();
    expect(document.activeElement).toBe(elsewhere);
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

describe("Abmelden in the header menu (below xl)", () => {
  const menu = () =>
    document.querySelector<HTMLButtonElement>('button[aria-label="Menü"]')!;
  const message = () => document.querySelector('[role="alert"]');

  async function click(element: HTMLElement) {
    element.click();
    await settle();
    flushSync();
  }

  const logout = () =>
    click(document.querySelector<HTMLElement>('[aria-label="Abmelden"]')!);

  beforeEach(async () => {
    sdk.logout.mockRejectedValue(new Error("denied"));
    await auth.createClient();
    isAuthenticated.set(true);
    await open("./header-logout-fixture.svelte");
    await settle();
  });

  it("drops the message for good when the menu is closed", async () => {
    await click(menu());
    await logout();
    expect(message()).not.toBeNull();

    await click(menu());
    expect(message()).toBeNull();
    await click(menu());
    expect(message()).toBeNull();

    await logout();
    expect(message()).not.toBeNull();
  });

  // jsdom applies no CSS: the menu button is shown unless hidden here, as from xl
  async function cross(to: "wide" | "narrow") {
    menu().style.display = to === "wide" ? "none" : "";
    window.dispatchEvent(new Event("resize"));
    await settle();
    flushSync();
  }

  it("keeps an unread message when the window crosses xl, menu closed", async () => {
    await cross("wide");
    await logout();

    await cross("narrow");
    await click(menu());
    expect(message()).not.toBeNull();

    await click(menu());
    await cross("wide");
    expect(message()).toBeNull();
  });

  it("keeps an unread message when the window crosses xl, menu open", async () => {
    await click(menu());
    await logout();

    await cross("wide");
    expect(message()).not.toBeNull();

    await cross("narrow");
    expect(message()).not.toBeNull();
  });

  it.each(["its button", "the menu"])(
    "does not bring back a message closed with %s",
    async (way) => {
      await click(menu());
      await logout();
      await click(
        way === "the menu" ? menu() : message()!.querySelector("button")!,
      );

      await cross("wide");
      expect(message()).toBeNull();
      await cross("narrow");
      if (way !== "the menu") await click(menu());
      await click(menu());
      expect(message()).toBeNull();
    },
  );

  // the menu stays "open" when the window is widened, where nothing shows that
  it("keeps the message when an EBD is picked from xl", async () => {
    await click(menu());
    await logout();
    await cross("wide");

    await click(
      document.querySelector<HTMLElement>('[aria-label="Nächstes EBD"]')!,
    );

    expect(message()).not.toBeNull();
  });

  it("drops the message when picking an EBD closes the menu", async () => {
    await click(menu());
    await logout();

    await click(
      document.querySelector<HTMLElement>('[aria-label="Nächstes EBD"]')!,
    );

    expect(message()).toBeNull();
  });

  it("shows the message where there is no menu to open", async () => {
    await logout();

    expect(message()).not.toBeNull();
  });
});
