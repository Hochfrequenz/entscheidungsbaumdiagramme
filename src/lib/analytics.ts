// Umami-Reichweitenmessung (HAPPS-10).
//
// Self-hosted Umami on the hf-apps platform. The tracker is only loaded when the container sets
// APP_UMAMI_WEBSITE_ID, which docker/entrypoint.sh renders into window.__APP_CONFIG__.umamiWebsiteId.
// There is deliberately NO build-time fallback: an empty or missing id is the off switch, so
// production stays untracked until the data protection officer has approved it.

export const UMAMI_SCRIPT_URL = "https://analytics.hochfrequenz.app/script.js";

/** localStorage key the Umami tracker itself checks; "1" disables tracking in this browser. */
export const UMAMI_DISABLED_KEY = "umami.disabled";

/**
 * Query parameters kept in tracked URLs. These are the ones the /ebd page reads and writes
 * (see src/routes/ebd/+page.svelte): they say which format version, EBD and filters are used,
 * and contain no personal data. Everything else — in particular Auth0's code/state — is dropped.
 */
export const QUERY_ALLOWLIST: readonly string[] = [
  "formatversion",
  "ebd",
  "rolle",
  "chapter",
];

const MAX_VALUE_LENGTH = 100;

// Checked on the NORMALISED value (see below), and without \b: a word boundary does not exist
// between a letter and a digit, so "malo51238696781" would slip through a \b-based pattern.
const SENSITIVE_PATTERNS: readonly RegExp[] = [
  /(?:^|\D)\d{11}(?!\d)/, // MaLo-ID
  /DE[0-9A-Z]{31}/i, // Zählpunktbezeichnung / MeLo-ID
  /(?:^|[^0-9A-Z])[ECD]\d{10}(?!\d)/i, // NeLo-, TR- and SR-IDs
  /\d{10,}/, // any long run of digits (IDs, phone numbers, ...)
];

/**
 * Strips the separators people use to write IDs in groups ("512 386 967 81", "512.3869.6781"),
 * so the patterns above see the bare ID. Commas are stripped too, because rolle and chapter are
 * comma-separated lists. Only used for checking; the kept value is not changed.
 */
function normalise(value: string): string {
  return value.replace(/[\s.\-_/,]/g, "");
}

const MAX_DECODE_ROUNDS = 3;

/**
 * Decodes a value that URLSearchParams has already decoded once, again, until no percent sign is
 * left (at most MAX_DECODE_ROUNDS times). Returns null — fail closed — if decoding throws or the
 * result still contains a percent escape: "%2540" or "%2535%2531..." would otherwise slip past
 * the "@" and digit checks.
 */
function fullyDecode(value: string): string | null {
  let decoded = value;
  for (
    let round = 0;
    round < MAX_DECODE_ROUNDS && decoded.includes("%");
    round++
  ) {
    try {
      decoded = decodeURIComponent(decoded);
    } catch {
      return null;
    }
  }
  return /%[0-9A-F]{2}/i.test(decoded) ? null : decoded;
}

function isSafeValue(raw: string): boolean {
  if (raw.length > MAX_VALUE_LENGTH) return false;
  const value = fullyDecode(raw);
  if (value === null) return false;
  if (value.includes("@")) return false; // e-mail address
  const normalised = normalise(value);
  return !SENSITIVE_PATTERNS.some((pattern) => pattern.test(normalised));
}

/**
 * Removes the hash and every query parameter that is not allowlisted or whose value looks like
 * personal data. Relative URLs stay relative, absolute ones absolute. If anything goes wrong the
 * whole query is dropped.
 */
export function sanitizeUrl(url: string): string {
  if (!url) return url;
  const withoutHash = url.split("#")[0];
  const queryStart = withoutHash.indexOf("?");
  if (queryStart === -1) return withoutHash;

  const path = withoutHash.slice(0, queryStart);
  try {
    const params = new URLSearchParams(withoutHash.slice(queryStart + 1));
    const kept = new URLSearchParams();
    for (const [key, value] of params) {
      if (QUERY_ALLOWLIST.includes(key) && isSafeValue(value)) {
        kept.append(key, value);
      }
    }
    const query = kept.toString();
    return query ? `${path}?${query}` : path;
  } catch {
    return path;
  }
}

type UmamiPayload = Record<string, unknown> & {
  url?: unknown;
  referrer?: unknown;
};

/**
 * Umami's data-before-send hook. Drops screen resolution and language (DSB requirement) and
 * cleans url and referrer. Never throws: on error it strips the query from both URLs.
 */
export function beforeSend(_type: string, payload: UmamiPayload): UmamiPayload {
  if (!payload || typeof payload !== "object") return payload;
  delete payload.screen;
  delete payload.language;
  for (const field of ["url", "referrer"] as const) {
    const value = payload[field];
    if (typeof value !== "string") continue;
    try {
      payload[field] = sanitizeUrl(value);
    } catch {
      payload[field] = value.split(/[?#]/)[0];
    }
  }
  return payload;
}

type AnalyticsWindow = {
  __APP_CONFIG__?: { umamiWebsiteId?: string };
  umamiBeforeSend?: typeof beforeSend;
};

/**
 * The Umami website id configured at runtime, trimmed, or undefined if it is missing or blank.
 * Single source of truth for "is the measurement switched on": the loader, the footer link and
 * the /reichweitenmessung/ page all use it.
 */
export function getUmamiWebsiteId(
  win: AnalyticsWindow = window as unknown as AnalyticsWindow,
): string | undefined {
  const websiteId = win.__APP_CONFIG__?.umamiWebsiteId;
  if (typeof websiteId !== "string") return undefined;
  return websiteId.trim() || undefined;
}

/**
 * Adds the Umami tracker if a website id is configured at runtime. Without one nothing happens.
 * The hook is registered before the script is inserted, because the tracker looks it up by name.
 */
export function initAnalytics(
  win: AnalyticsWindow = window as unknown as AnalyticsWindow,
  doc: Document = document,
): void {
  const websiteId = getUmamiWebsiteId(win);
  if (!websiteId) return;
  if (doc.querySelector(`script[src="${UMAMI_SCRIPT_URL}"]`)) return;

  win.umamiBeforeSend = beforeSend;

  const script = doc.createElement("script");
  script.defer = true;
  script.src = UMAMI_SCRIPT_URL;
  script.setAttribute("data-website-id", websiteId);
  script.setAttribute("data-before-send", "umamiBeforeSend");
  script.setAttribute("data-do-not-track", "true");
  script.setAttribute("data-exclude-hash", "true");
  doc.head.appendChild(script);
}

type KeyValueStorage = Pick<Storage, "getItem" | "setItem" | "removeItem">;

/** Whether tracking is switched off in this browser (localStorage "umami.disabled"). */
export function isTrackingDisabled(storage: KeyValueStorage): boolean {
  try {
    // Same check as the tracker: any non-empty value disables it.
    return Boolean(storage.getItem(UMAMI_DISABLED_KEY));
  } catch {
    return false;
  }
}

/** Switches tracking off (sets "umami.disabled") or back on (removes it) in this browser. */
export function setTrackingDisabled(
  storage: KeyValueStorage,
  disabled: boolean,
): void {
  if (disabled) {
    storage.setItem(UMAMI_DISABLED_KEY, "1");
  } else {
    storage.removeItem(UMAMI_DISABLED_KEY);
  }
}
