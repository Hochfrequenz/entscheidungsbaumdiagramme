// Umami-Reichweitenmessung (HAPPS-10).
//
// Self-hosted Umami on the hf-apps platform. The tracker is only loaded when the container sets
// APP_UMAMI_WEBSITE_ID to a UUID, which docker/entrypoint.sh renders into
// window.__APP_CONFIG__.umamiWebsiteId. There is deliberately NO build-time fallback: an empty,
// missing or malformed id is the off switch, so production stays untracked until the data
// protection officer has approved it.

import { EdifactFormatVersion } from "@hochfrequenz/efoli";

import { PRUEFI_PATTERN } from "#lib/pruefi-lookup.ts";

export const UMAMI_SCRIPT_URL = "https://analytics.hochfrequenz.app/script.js";

/** localStorage key the Umami tracker itself checks; "1" disables tracking in this browser. */
export const UMAMI_DISABLED_KEY = "umami.disabled";

/**
 * Values of metadata.role in static/ebd (all format versions, checked 2026-12-18). The /ebd page
 * offers exactly these as role filter. Update the list when a new role shows up there; until then
 * a URL with that role is tracked without the rolle parameter.
 */
export const KNOWN_ROLES: readonly string[] = [
  "BIKO",
  "BKV",
  "BTR",
  "ESA",
  "LF",
  "MGV",
  "MSB",
  "N/A",
  "NB",
  "ÜNB",
];

/**
 * Non-empty values of metadata.chapter in static/ebd (all format versions, checked 2026-12-18).
 * Same rule as KNOWN_ROLES. None of them contains a comma, so the comma list is unambiguous.
 */
export const KNOWN_CHAPTERS: readonly string[] = [
  "GPKE",
  "GeLi Gas",
  "MPES",
  "MaBiS",
  "Prozesse zur Ermittlung und Abrechnung von Mehr-/Mindermengen Strom und Gas",
  "Prozesse zur Änderung der Technik an Lokationen",
  "Redispatch 2.0",
  "Sperrprozesse Gas",
  "WiM Gas",
  "WiM Strom",
  "Zum Modell 2 zur ladevorgangscharfen bilanziellen Energiemengenzuordnungsmöglichkeit",
];

const FORMAT_VERSIONS: ReadonlySet<string> = new Set(
  Object.values(EdifactFormatVersion),
);

/** EBD keys as used in static/ebd file names and in the ebd parameter, e.g. "E_0453". */
const EBD_KEY_PATTERN = /^E_\d{4}$/;

/** A comma-separated list (as the /ebd page writes it) whose every entry is a known value. */
function isListOf(known: readonly string[]): (value: string) => boolean {
  return (value) => value.split(",").every((entry) => known.includes(entry));
}

/**
 * The query parameters kept in tracked URLs, each with the check its value must pass. These are
 * the ones the /ebd page reads and writes (see src/routes/ebd/+page.svelte). Every value is
 * checked against the values the app knows, so nothing a user types freely ends up in Umami.
 * Everything else, in particular Auth0's code/state, is dropped.
 */
export const VALUE_CHECKS: Readonly<
  Record<string, (value: string) => boolean>
> = {
  // "current" is resolved by the page itself (case-insensitively)
  formatversion: (value) =>
    value.toLowerCase() === "current" || FORMAT_VERSIONS.has(value),
  ebd: (value) => EBD_KEY_PATTERN.test(value),
  rolle: isListOf(KNOWN_ROLES),
  chapter: isListOf(KNOWN_CHAPTERS),
  pruefi: (value) => PRUEFI_PATTERN.test(value),
};

/** Derived from VALUE_CHECKS, so a parameter cannot be allowlisted without a value check. */
export const QUERY_ALLOWLIST: readonly string[] = Object.keys(VALUE_CHECKS);

// Second line of defence behind VALUE_CHECKS. Checked on the COMPACTED value (see isSafeValue),
// and without \b: a word boundary does not exist between a letter and a digit, so
// "malo51238696781" would slip through a \b-based pattern. No lookbehind (Safari < 16.4).
const SENSITIVE_PATTERNS: readonly RegExp[] = [
  /(?:^|\D)\d{11}(?!\d)/, // MaLo-ID
  // Zählpunktbezeichnung / MeLo-ID: DE + 6-digit Netzbetreiber + 5-digit PLZ + 20 characters.
  // The digits are required, so ordinary words ("ladevorgangscharfen...") do not match.
  /DE\d{11}[0-9A-Z]{20}/i,
  /(?:^|[^0-9A-Z])[ECD]\d{10}(?!\d)/i, // NeLo-, TR- and SR-IDs
  /\d{10,}/, // any long run of digits (IDs, phone numbers, ...)
];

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

/**
 * Whether a query value is free of anything that looks like personal data. The value is first
 * fully decoded and NFKC-normalised, so fullwidth digits ("５１２…") and the fullwidth "＠" count
 * like their ASCII forms. The patterns then run on the value with everything except [0-9A-Za-z]
 * removed: separators people use to write IDs in groups ("512 386 967 81", "512:386:967:81"),
 * zero-width spaces and the commas of the rolle and chapter lists. Only used for checking; the
 * kept value is not changed.
 */
export function isSafeValue(raw: string): boolean {
  const decoded = fullyDecode(raw);
  if (decoded === null) return false;
  const nfkc = decoded.normalize("NFKC");
  if (nfkc.includes("@")) return false; // e-mail address
  const compact = nfkc.replace(/[^0-9A-Za-z]/g, "");
  return !SENSITIVE_PATTERNS.some((pattern) => pattern.test(compact));
}

/**
 * Removes the hash and every query parameter that is not allowlisted, fails its value check or
 * looks like personal data. Like the page's searchParams.get, only the first occurrence of a
 * parameter counts: if it is dropped, later ones are dropped too. Relative URLs stay relative,
 * absolute ones absolute. If anything goes wrong the whole query is dropped.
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
    const seen = new Set<string>();
    for (const [key, value] of params) {
      if (seen.has(key)) continue;
      seen.add(key);
      if (!Object.hasOwn(VALUE_CHECKS, key)) continue;
      if (VALUE_CHECKS[key](value) && isSafeValue(value)) {
        kept.append(key, value);
      }
    }
    const query = kept.toString();
    return query ? `${path}?${query}` : path;
  } catch {
    return path;
  }
}

/**
 * The referrer as sent to Umami. The tracker already strips our own origin, so an internal
 * referrer is a path and is cleaned like a url. An external referrer is reduced to its origin:
 * its path and query belong to another site (Jira tickets, search terms, ...). Anything that
 * cannot be parsed becomes "".
 */
export function sanitizeReferrer(referrer: string): string {
  if (!referrer) return referrer;
  if (referrer.startsWith("/") && !referrer.startsWith("//")) {
    return sanitizeUrl(referrer);
  }
  try {
    const { origin } = new URL(referrer);
    return origin === "null" ? "" : origin;
  } catch {
    return "";
  }
}

export type UmamiPayload = Record<string, unknown> & {
  url?: unknown;
  referrer?: unknown;
  name?: unknown;
};

export type BeforeSend = (
  type: string,
  payload: UmamiPayload,
) => UmamiPayload | null;

/**
 * Creates Umami's data-before-send hook. It drops screen resolution and language (DSB
 * requirement) and cleans url and referrer. A pageview (type "event" without a name) whose cleaned
 * url equals the one of the previous pageview returns null, which the tracker treats as "do not
 * send": e.g. the Auth0 redirect "/?code=…" followed by "/" would otherwise count twice. Named
 * events are never dropped. Never throws: on error it strips the query from the url and empties
 * the referrer.
 */
export function createBeforeSend(): BeforeSend {
  let lastPageviewUrl: string | undefined;

  return (type, payload) => {
    if (!payload || typeof payload !== "object") return payload;
    delete payload.screen;
    delete payload.language;

    const { url, referrer } = payload;
    if (typeof url === "string") {
      try {
        payload.url = sanitizeUrl(url);
      } catch {
        payload.url = url.split(/[?#]/)[0];
      }
    }
    if (typeof referrer === "string") {
      try {
        payload.referrer = sanitizeReferrer(referrer);
      } catch {
        payload.referrer = "";
      }
    }

    const isPageview = type === "event" && payload.name === undefined;
    if (isPageview && typeof payload.url === "string") {
      if (payload.url === lastPageviewUrl) return null;
      lastPageviewUrl = payload.url;
    }
    return payload;
  };
}

type AnalyticsWindow = {
  __APP_CONFIG__?: { umamiWebsiteId?: string };
  umamiBeforeSend?: BeforeSend;
};

const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/**
 * The Umami website id configured at runtime, trimmed, or undefined if it is missing or not a
 * UUID (Umami website ids always are). Placeholders like "changeme" therefore switch nothing on.
 * Single source of truth for "is the measurement switched on": the loader, the footer link and
 * the /reichweitenmessung/ page all use it.
 */
export function getUmamiWebsiteId(
  win: AnalyticsWindow = window as unknown as AnalyticsWindow,
): string | undefined {
  const websiteId = win.__APP_CONFIG__?.umamiWebsiteId;
  if (typeof websiteId !== "string") return undefined;
  const trimmed = websiteId.trim();
  return UUID_PATTERN.test(trimmed) ? trimmed : undefined;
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

  win.umamiBeforeSend = createBeforeSend();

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

/**
 * Whether tracking is switched off in this browser (localStorage "umami.disabled"). Throws if the
 * storage cannot be read, so the opt-out page can say so.
 */
export function isTrackingDisabled(storage: KeyValueStorage): boolean {
  // Same check as the tracker: any non-empty value disables it.
  return Boolean(storage.getItem(UMAMI_DISABLED_KEY));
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
