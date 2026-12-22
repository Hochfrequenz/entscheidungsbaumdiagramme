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
