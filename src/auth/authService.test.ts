import { createAuth0Client } from "@auth0/auth0-spa-js";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@auth0/auth0-spa-js", () => ({ createAuth0Client: vi.fn() }));

const create = vi.mocked(createAuth0Client);
const redirect = vi.fn();
const client = { loginWithRedirect: redirect } as unknown as Awaited<
  ReturnType<typeof createAuth0Client>
>;
const insecure = new Error("auth0-spa-js must run on a secure origin");

// The service keeps its client in module state, so every test needs a fresh copy.
async function loadAuth() {
  vi.resetModules();
  return (await import("./authService")).default;
}

describe("loginWithRedirect", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.stubGlobal("window", {
      location: { hostname: "example.test", origin: "http://example.test" },
      sessionStorage: { getItem: () => null },
    });
  });

  it("reports failure when the client cannot be created", async () => {
    create.mockRejectedValue(insecure);
    const auth = await loadAuth();

    await expect(auth.loginWithRedirect()).resolves.toBe(false);
    expect(console.error).toHaveBeenCalledWith(insecure);
  });

  it("creates the client again after a failed first attempt", async () => {
    create.mockRejectedValueOnce(insecure).mockResolvedValue(client);
    const auth = await loadAuth();
    await expect(auth.createClient()).rejects.toThrow();

    await expect(auth.loginWithRedirect()).resolves.toBe(true);
    expect(redirect).toHaveBeenCalledOnce();
  });

  it("reports failure when the redirect itself fails", async () => {
    create.mockResolvedValue(client);
    redirect.mockRejectedValue(new Error("no redirect"));
    const auth = await loadAuth();

    await expect(auth.loginWithRedirect()).resolves.toBe(false);
  });
});

describe("handleRedirectCallback", () => {
  const callback = vi.fn();

  beforeEach(() => {
    vi.resetAllMocks();
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.stubGlobal("window", {
      location: { hostname: "example.test", origin: "http://example.test" },
      sessionStorage: { removeItem: () => {} },
      localStorage: { setItem: () => {}, removeItem: () => {} },
    });
    create.mockResolvedValue({
      handleRedirectCallback: callback,
      isAuthenticated: async () => false,
    } as unknown as typeof client);
  });

  async function complete() {
    const auth = await loadAuth();
    await auth.createClient();
    return auth.handleRedirectCallback();
  }

  it("reports failure when the return cannot be completed", async () => {
    callback.mockRejectedValue(new Error("Invalid state"));

    await expect(complete()).resolves.toEqual({ ok: false });
  });

  it("succeeds without a saved target", async () => {
    callback.mockResolvedValue({ appState: {} });

    await expect(complete()).resolves.toStrictEqual({
      ok: true,
      returnTo: undefined,
    });
  });

  it("returns the page the user asked for", async () => {
    callback.mockResolvedValue({
      appState: { returnTo: "/ebd/?pruefi=19204" },
    });

    await expect(complete()).resolves.toEqual({
      ok: true,
      returnTo: "/ebd/?pruefi=19204",
    });
  });
});

// Blocked browser storage throws: already on reading `window.localStorage` (access), or only on
// reading or writing an entry. The login library is mocked here, so these cover our accesses only.
type Area = "sessionStorage" | "localStorage";

const denied = () => {
  throw new Error("The operation is insecure.");
};

const AREAS: [string, Area[]][] = [
  ["sessionStorage", ["sessionStorage"]],
  ["localStorage", ["localStorage"]],
  ["both storages", ["sessionStorage", "localStorage"]],
];
const MODES = ["access", "read", "write"] as const;

function memoryStorage() {
  const entries = new Map<string, string>();
  return {
    getItem: (key: string) => entries.get(key) ?? null,
    setItem: (key: string, value: string) => void entries.set(key, value),
    removeItem: (key: string) => void entries.delete(key),
  };
}

function stubStorage(areas: Area[] = [], mode?: (typeof MODES)[number]) {
  const window = {
    location: { hostname: "example.test", origin: "http://example.test" },
    sessionStorage: memoryStorage(),
    localStorage: memoryStorage(),
  };
  for (const area of areas) {
    if (mode === "access") {
      Object.defineProperty(window, area, { get: denied });
    } else if (mode === "read") {
      window[area].getItem = denied;
    } else {
      window[area].setItem = denied;
      window[area].removeItem = denied;
    }
  }
  vi.stubGlobal("window", window);
  return window;
}

const sdk = {
  loginWithRedirect: vi.fn(),
  handleRedirectCallback: vi.fn(),
  isAuthenticated: vi.fn(),
  getUser: vi.fn(),
  logout: vi.fn(),
};

async function readyAuth() {
  vi.resetAllMocks();
  vi.spyOn(console, "error").mockImplementation(() => {});
  vi.spyOn(console, "warn").mockImplementation(() => {});
  sdk.handleRedirectCallback.mockResolvedValue({
    appState: { returnTo: "/ebd/?pruefi=19204#diagramm" },
  });
  sdk.isAuthenticated.mockResolvedValue(true);
  sdk.getUser.mockResolvedValue({ email: "someone@example.test" });
  create.mockResolvedValue(sdk as unknown as typeof client);
  const auth = await loadAuth();
  await auth.createClient();
  return auth;
}

describe.each(AREAS)("blocked %s", (_, areas) => {
  describe.each(MODES)("on %s", (mode) => {
    it("remembering the return path does not throw", async () => {
      stubStorage(areas, mode);
      const auth = await readyAuth();

      expect(() => auth.rememberReturnTo("/ebd/?a=1#b")).not.toThrow();
    });

    it("still starts the login", async () => {
      stubStorage(areas, mode);
      const auth = await readyAuth();

      await expect(auth.loginWithRedirect()).resolves.toBe(true);
    });

    it("completes a return from the login", async () => {
      stubStorage(areas, mode);
      const auth = await readyAuth();

      await expect(auth.handleRedirectCallback()).resolves.toEqual({
        ok: true,
        returnTo: "/ebd/?pruefi=19204#diagramm",
      });
    });

    it("checks the session without throwing", async () => {
      stubStorage(areas, mode);
      const auth = await readyAuth();

      // Only a readable flag of an earlier login counts; blocked storage never logs anyone in.
      await expect(auth.checkAuth()).resolves.toBe(false);
      expect(sdk.isAuthenticated).not.toHaveBeenCalled();
    });

    it("gets as far as the library's logout", async () => {
      stubStorage(areas, mode);
      const auth = await readyAuth();

      await auth.logout();

      expect(sdk.logout).toHaveBeenCalledOnce();
    });
  });
});

describe("working storage", () => {
  it("hands the remembered deep link to the login", async () => {
    stubStorage();
    const auth = await readyAuth();

    auth.rememberReturnTo("/ebd/?pruefi=19204#diagramm");
    await auth.loginWithRedirect();

    expect(sdk.loginWithRedirect).toHaveBeenCalledWith({
      appState: { returnTo: "/ebd/?pruefi=19204#diagramm" },
    });
  });

  it("forgets the path after the return and keeps the login flag", async () => {
    const window = stubStorage();
    const auth = await readyAuth();

    auth.rememberReturnTo("/ebd/?pruefi=19204");
    await auth.handleRedirectCallback();

    expect(window.sessionStorage.getItem("auth:returnTo")).toBeNull();
    expect(window.localStorage.getItem("isLoggedIn")).toBe("true");
  });
});

describe("an expired session", () => {
  it("is checked although the login flag cannot be removed", async () => {
    const window = stubStorage();
    window.localStorage.setItem("isLoggedIn", "true");
    window.localStorage.removeItem = denied;
    const auth = await readyAuth();
    sdk.isAuthenticated.mockResolvedValue(false);

    await expect(auth.checkAuth()).resolves.toBe(true);
    expect(console.warn).toHaveBeenCalledOnce();
  });
});

describe("canStartLoginWithStorage", () => {
  it.each(["access", "write"] as const)(
    "is false when sessionStorage is blocked on %s",
    async (mode) => {
      stubStorage(["sessionStorage"], mode);
      const auth = await readyAuth();

      expect(auth.canStartLoginWithStorage()).toBe(false);
    },
  );

  // only sessionStorage holds the login's transaction
  it("is true when localStorage alone is blocked, and leaves nothing behind", async () => {
    const window = stubStorage(["localStorage"], "access");
    const auth = await readyAuth();

    expect(auth.canStartLoginWithStorage()).toBe(true);
    expect(window.sessionStorage.getItem("auth:probe")).toBeNull();
  });
});
