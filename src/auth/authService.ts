import type { LogoutOptions } from "@auth0/auth0-spa-js";
import { Auth0Client, createAuth0Client, User } from "@auth0/auth0-spa-js";

import config from "$src/auth/auth_config";
import { isAuthenticated, user } from "$src/store";

let auth0Client: Auth0Client;

// Where a logged-out visitor was headed before the auth guard sent them to the landing page.
// sessionStorage, not appState alone: the guard runs before the user clicks "log in".
const RETURN_TO_KEY = "auth:returnTo";

type AppState = { returnTo?: string };

/** Accepts only in-app paths, so a crafted value cannot redirect off-site. */
function isSafeReturnTo(path: unknown): path is string {
  if (
    typeof path !== "string" ||
    !path.startsWith("/") ||
    path.startsWith("//") ||
    path.startsWith("/\\")
  ) {
    return false;
  }
  // The URL parser drops tabs and newlines, so "/\t/evil.example" would become "//evil.example":
  // only accept paths that really stay on this origin.
  try {
    return (
      new URL(path, window.location.origin).origin === window.location.origin
    );
  } catch {
    return false;
  }
}

// Set once logout starts: the store change makes the guard try to remember the page being left,
// and the next login should not return to it. The page navigates away; only a failed logout resets it.
let isLoggingOut = false;

// For storage accesses the app can do without. A browser that blocks storage throws, already on
// reading `window.localStorage`; that must not stop the guard, the login or the return from it.
function bestEffort<T>(access: () => T): T | undefined {
  try {
    return access();
  } catch (e) {
    console.warn(e);
    return undefined;
  }
}

function rememberReturnTo(path: string): void {
  if (!isLoggingOut && isSafeReturnTo(path)) {
    bestEffort(() => window.sessionStorage.setItem(RETURN_TO_KEY, path));
  }
}

/** The login keeps its transaction in sessionStorage: without it, it cannot be started. */
function canStartLoginWithStorage(): boolean {
  const probe = "auth:probe";
  return (
    bestEffort(() => {
      window.sessionStorage.setItem(probe, probe);
      window.sessionStorage.removeItem(probe);
      return true;
    }) ?? false
  );
}

function isDevelopmentEnvironment(): boolean {
  return import.meta.env.DEV || window.location.hostname === "localhost";
}

async function createClient(): Promise<Auth0Client> {
  // set status = "authenticated" for local development
  if (isDevelopmentEnvironment()) {
    isAuthenticated.set(true);
    user.set({ email: "local@development.com" });
  }

  auth0Client = await createAuth0Client({
    domain: config.domain,
    clientId: config.clientId,
    authorizationParams: {
      redirect_uri: window.location.origin,
    },
    cacheLocation: "localstorage",
    useRefreshTokens: true,
  });

  return auth0Client;
}

/** Redirects to the login provider. Returns false if the login could not be started. */
async function loginWithRedirect(): Promise<boolean> {
  try {
    // The attempt at page load may have failed; try again before giving up.
    if (!auth0Client) {
      await createClient();
    }
    const returnTo =
      bestEffort(() => window.sessionStorage.getItem(RETURN_TO_KEY)) ??
      undefined;
    await auth0Client.loginWithRedirect<AppState>({ appState: { returnTo } });
    return true;
  } catch (e) {
    console.error(e);
    return false;
  }
}

/** returnTo: the in-app path the user originally asked for, if any. */
type CallbackResult = { ok: true; returnTo?: string } | { ok: false };

/** Completes the login. */
async function handleRedirectCallback(): Promise<CallbackResult> {
  try {
    const { appState } = await auth0Client.handleRedirectCallback<AppState>();
    await updateAuthStore();
    bestEffort(() => window.sessionStorage.removeItem(RETURN_TO_KEY));
    const returnTo = appState?.returnTo;
    return {
      ok: true,
      returnTo: isSafeReturnTo(returnTo) ? returnTo : undefined,
    };
  } catch (e) {
    console.error(e);
    return { ok: false };
  }
}

/** Returns false if the logout did not work; the user is then still logged in. */
async function logout(): Promise<boolean> {
  const logoutOptions: LogoutOptions = {
    logoutParams: {
      returnTo: window.location.origin,
    },
  };
  isLoggingOut = true;
  bestEffort(() => window.sessionStorage.removeItem(RETURN_TO_KEY));
  try {
    // The library clears its token cache first and throws if the browser blocks the storage.
    await auth0Client.logout(logoutOptions);
  } catch (e) {
    console.error(e);
    isLoggingOut = false;
    return false;
  }
  user.set({});
  isAuthenticated.set(false);
  return true;
}

async function updateAuthStore(): Promise<void> {
  const authenticated = await auth0Client.isAuthenticated();
  isAuthenticated.set(authenticated);

  if (authenticated) {
    const userData = await auth0Client.getUser();
    user.set(userData as User);
    bestEffort(() => window.localStorage.setItem("isLoggedIn", "true"));
  } else {
    user.set({});
    bestEffort(() => window.localStorage.removeItem("isLoggedIn"));
  }
}

async function checkAuth(): Promise<boolean> {
  const isLoggedIn =
    bestEffort(() => window.localStorage.getItem("isLoggedIn")) === "true";
  if (isLoggedIn) {
    await updateAuthStore();
  }
  return isLoggedIn;
}

const auth = {
  createClient,
  loginWithRedirect,
  canStartLoginWithStorage,
  handleRedirectCallback,
  rememberReturnTo,
  logout,
  updateAuthStore,
  checkAuth,
};

export default auth;
