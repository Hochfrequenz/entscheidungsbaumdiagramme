import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

import {
  createBeforeSend,
  getUmamiWebsiteId,
  initAnalytics,
  isSafeValue,
  isTrackingDisabled,
  KNOWN_CHAPTERS,
  KNOWN_ROLES,
  QUERY_ALLOWLIST,
  sanitizeReferrer,
  sanitizeUrl,
  setTrackingDisabled,
  UMAMI_DISABLED_KEY,
  UMAMI_SCRIPT_URL,
} from "./analytics";

const WEBSITE_ID = "4f9c2b1e-8a3d-4c6f-9b2a-1d7e5f3a9c80";

describe("sanitizeUrl", () => {
  it("keeps allowlisted parameters of a relative url", () => {
    expect(
      sanitizeUrl(
        "/ebd/?formatversion=FV2604&rolle=LF,NB&chapter=GPKE&ebd=E_0453",
      ),
    ).toBe("/ebd/?formatversion=FV2604&rolle=LF%2CNB&chapter=GPKE&ebd=E_0453");
  });

  it("keeps an absolute url absolute", () => {
    expect(
      sanitizeUrl("https://ebd.hochfrequenz.app/ebd/?ebd=E_0453&foo=bar"),
    ).toBe("https://ebd.hochfrequenz.app/ebd/?ebd=E_0453");
  });

  it("drops parameters that are not allowlisted", () => {
    expect(sanitizeUrl("/ebd/?utm_source=x&q=secret")).toBe("/ebd/");
    expect(sanitizeUrl("/ebd/?constructor=x&__proto__=y")).toBe("/ebd/");
  });

  it("allowlists exactly the parameters of the /ebd page", () => {
    expect([...QUERY_ALLOWLIST].sort()).toEqual([
      "chapter",
      "ebd",
      "formatversion",
      "pruefi",
      "rolle",
    ]);
  });

  it("drops auth parameters", () => {
    expect(
      sanitizeUrl(
        "/?code=abc&state=def&error=x&error_description=y&iss=z&session_state=s",
      ),
    ).toBe("/");
  });

  it("removes the hash", () => {
    expect(sanitizeUrl("/ebd/?ebd=E_0453#access_token=x")).toBe(
      "/ebd/?ebd=E_0453",
    );
    expect(sanitizeUrl("https://ebd.hochfrequenz.app/#x")).toBe(
      "https://ebd.hochfrequenz.app/",
    );
  });

  it("keeps known values", () => {
    for (const query of [
      "formatversion=FV2610",
      "formatversion=current",
      "formatversion=FV2104",
      "rolle=LF",
      "rolle=N%2FA",
      "rolle=LF%2CNB%2C%C3%9CNB",
      "chapter=GPKE%2CWiM+Strom",
      "chapter=Redispatch+2.0",
      "ebd=E_0453",
      "pruefi=11001",
    ]) {
      expect(sanitizeUrl(`/ebd/?${query}`), query).toBe(`/ebd/?${query}`);
    }
    // the separators of the page's own links are re-encoded, the values stay
    expect(sanitizeUrl("/ebd/?rolle=LF,NB,ÜNB&chapter=GPKE,WiM Strom")).toBe(
      "/ebd/?rolle=LF%2CNB%2C%C3%9CNB&chapter=GPKE%2CWiM+Strom",
    );
  });

  it("drops values the app does not know", () => {
    for (const query of [
      "ebd=Max+Mustermann",
      "rolle=Max+Mustermann",
      "chapter=Max+Mustermann",
      "formatversion=FV9999",
      "formatversion=fv2610",
      "rolle=LF%2CM%C3%BCller",
      "rolle=LF%2C",
      "rolle=",
      "chapter=GPKE%2Cabc",
      "pruefi=01234",
      "pruefi=123456",
      "pruefi=abc",
      "ebd=123456",
      "ebd=abc",
      "ebd=E_04531",
      "ebd=e_0453",
    ]) {
      expect(sanitizeUrl(`/ebd/?${query}`), query).toBe("/ebd/");
    }
  });

  it("keeps all chapters selected at once, beyond 100 characters", () => {
    const url = `/ebd/?chapter=${encodeURIComponent(KNOWN_CHAPTERS.join(","))}`;
    expect(url.length).toBeGreaterThan(100);
    expect(sanitizeUrl(url)).toBe(
      `/ebd/?${new URLSearchParams({ chapter: KNOWN_CHAPTERS.join(",") })}`,
    );
    expect(
      sanitizeUrl(`/ebd/?rolle=${encodeURIComponent(KNOWN_ROLES.join(","))}`),
    ).toBe(`/ebd/?${new URLSearchParams({ rolle: KNOWN_ROLES.join(",") })}`);
  });

  it("only looks at the first occurrence of a parameter, like searchParams.get", () => {
    expect(sanitizeUrl("/ebd/?ebd=E_0453&ebd=E_0001")).toBe("/ebd/?ebd=E_0453");
    // the page uses the first value; if that one is dropped, the second must not take its place
    expect(sanitizeUrl("/ebd/?ebd=Max+Mustermann&ebd=E_0453")).toBe("/ebd/");
  });

  it("drops values that are still encoded after decoding", () => {
    expect(sanitizeUrl("/ebd/?ebd=E_0453%2525")).toBe("/ebd/");
    expect(sanitizeUrl("/ebd/?chapter=GPKE%25zz")).toBe("/ebd/");
  });

  it("leaves urls without a query alone and handles empty input", () => {
    expect(sanitizeUrl("/mcp-info/")).toBe("/mcp-info/");
    expect(sanitizeUrl("")).toBe("");
  });
});

describe("isSafeValue", () => {
  // Second line of defence behind the value checks.
  it("rejects values that look like personal data", () => {
    for (const value of [
      "max@example.com",
      "51238696781",
      "DE0001234567890123456789012345678",
      "malo51238696781",
      "512 386 967 81",
      "512.3869.6781",
      "512-386-967_81",
      "512/38696781",
      "512:386:967:81",
      "512|386|967|81",
      "512​38696781", // zero-width space
      "５１２３８６９６７８１", // fullwidth digits
      "max＠example.com", // fullwidth @
      "DE 0001 2345 6789 0123 4567 8901 2345 678",
      "nelo:E1234567890",
      "C12345678901",
      "tel+4917612345678",
      "max(at)example@com",
    ]) {
      expect(isSafeValue(value), value).toBe(false);
    }
  });

  it("fails closed on values that are still encoded after decoding", () => {
    // %2540 decodes to %40, i.e. a hidden "@"
    expect(isSafeValue("max%2540example.com")).toBe(false);
    // a malformed escape cannot be decoded
    expect(isSafeValue("abc%25zz")).toBe(false);
    expect(isSafeValue("abc%zz")).toBe(false);
    // MaLo-ID encoded twice and four times (one round more than is decoded)
    const malo = "51238696781";
    const encode = (v: string) =>
      [...v].map((c) => `%${c.charCodeAt(0).toString(16)}`).join("");
    expect(isSafeValue(encode(malo).replace(/%/g, "%25"))).toBe(false);
    let fourTimes = encode(malo);
    for (let i = 0; i < 3; i++) fourTimes = fourTimes.replace(/%/g, "%25");
    expect(isSafeValue(fourTimes)).toBe(false);
  });

  it("accepts every known role, chapter and their full lists", () => {
    for (const value of [
      ...KNOWN_ROLES,
      ...KNOWN_CHAPTERS,
      KNOWN_ROLES.join(","),
      KNOWN_CHAPTERS.join(","),
      "FV2610",
      "E_0453",
      "11001",
      // the old /DE[0-9A-Z]{31}/i matched ordinary German text once the spaces were removed
      "der Marktlokation zuordnen und abrechnen",
    ]) {
      expect(isSafeValue(value), value).toBe(true);
    }
  });
});

// Guards against drift: the hardcoded lists must cover what static/ebd contains.
const ebdDataDir = join(process.cwd(), "static", "ebd");
describe.skipIf(!existsSync(join(ebdDataDir, "FV2610")))(
  "known values vs. static/ebd",
  () => {
    it("knows every role and chapter in the EBD metadata", () => {
      const roles = new Set<string>();
      const chapters = new Set<string>();
      const keys = new Set<string>();
      for (const fv of readdirSync(ebdDataDir).filter((d) =>
        /^FV\d{4}$/.test(d),
      )) {
        for (const file of readdirSync(join(ebdDataDir, fv))) {
          if (!/^E_\d{4}\.json$/.test(file)) continue;
          const { metadata } = JSON.parse(
            readFileSync(join(ebdDataDir, fv, file), "utf-8"),
          ) as {
            metadata: { role?: string; chapter?: string; ebd_code?: string };
          };
          if (metadata.role) roles.add(metadata.role);
          if (metadata.chapter?.trim()) chapters.add(metadata.chapter);
          if (metadata.ebd_code) keys.add(metadata.ebd_code);
        }
      }
      expect([...roles].sort()).toEqual([...KNOWN_ROLES].sort());
      expect([...chapters].sort()).toEqual([...KNOWN_CHAPTERS].sort());
      for (const key of keys) {
        expect(sanitizeUrl(`/ebd/?ebd=${key}`), key).toBe(`/ebd/?ebd=${key}`);
      }
    });
  },
);

describe("sanitizeReferrer", () => {
  it("reduces an external referrer to its origin", () => {
    expect(
      sanitizeReferrer(
        "https://hochfrequenz.atlassian.net/browse/HAPPS-10?focusedCommentId=1",
      ),
    ).toBe("https://hochfrequenz.atlassian.net");
    expect(sanitizeReferrer("https://user@host.example/path")).toBe(
      "https://host.example",
    );
    expect(sanitizeReferrer("https://user:pw@host.example:8443/x")).toBe(
      "https://host.example:8443",
    );
  });

  it("cleans an internal referrer like a url", () => {
    expect(sanitizeReferrer("/ebd/?code=x")).toBe("/ebd/");
    expect(sanitizeReferrer("/ebd/?ebd=E_0453&code=x")).toBe(
      "/ebd/?ebd=E_0453",
    );
  });

  it("empties what cannot be parsed", () => {
    expect(sanitizeReferrer("")).toBe("");
    expect(sanitizeReferrer("not a url")).toBe("");
    expect(sanitizeReferrer("//evil.example/path")).toBe("");
    expect(sanitizeReferrer("about:blank")).toBe("");
  });
});

describe("beforeSend", () => {
  it("removes screen and language and cleans url and referrer", () => {
    const payload = {
      website: "id",
      hostname: "ebd.hochfrequenz.app",
      screen: "1920x1080",
      language: "de-DE",
      title: "EBD",
      url: "/ebd/?ebd=E_0453&code=abc#x",
      referrer: "https://login.example.com/?state=xyz",
    };
    expect(createBeforeSend()("event", payload)).toEqual({
      website: "id",
      hostname: "ebd.hochfrequenz.app",
      title: "EBD",
      url: "/ebd/?ebd=E_0453",
      referrer: "https://login.example.com",
    });
  });

  it("copes with an empty or missing referrer", () => {
    expect(createBeforeSend()("event", { url: "/", referrer: "" })).toEqual({
      url: "/",
      referrer: "",
    });
    expect(createBeforeSend()("event", { url: "/" })).toEqual({ url: "/" });
  });

  it("returns the payload itself for a new pageview", () => {
    const payload = { url: "/" };
    expect(createBeforeSend()("event", payload)).toBe(payload);
  });

  it("drops a pageview whose cleaned url equals the previous one", () => {
    const hook = createBeforeSend();
    expect(hook("event", { url: "/?code=abc&state=def" })).toEqual({
      url: "/",
    });
    expect(hook("event", { url: "/" })).toBeNull();
    expect(hook("event", { url: "/" })).toBeNull();
  });

  it("never drops a named event", () => {
    const hook = createBeforeSend();
    expect(hook("event", { url: "/" })).not.toBeNull();
    expect(hook("event", { url: "/", name: "click" })).not.toBeNull();
    expect(hook("event", { url: "/", name: "click" })).not.toBeNull();
    // a named event does not count as a pageview
    expect(hook("event", { url: "/" })).toBeNull();
  });

  it("sends A, B, A", () => {
    const hook = createBeforeSend();
    expect(hook("event", { url: "/a/" })).not.toBeNull();
    expect(hook("event", { url: "/b/" })).not.toBeNull();
    expect(hook("event", { url: "/a/" })).not.toBeNull();
  });

  it("does not share state between hooks", () => {
    expect(createBeforeSend()("event", { url: "/" })).not.toBeNull();
    expect(createBeforeSend()("event", { url: "/" })).not.toBeNull();
  });
});

// Minimal DOM stand-in: the loader only needs createElement, querySelector and head.appendChild.
function fakeDocument() {
  const appended: Array<{
    defer: boolean;
    src: string;
    attributes: Record<string, string>;
  }> = [];
  const doc = {
    head: {
      appendChild: (el: (typeof appended)[number]) => appended.push(el),
    },
    createElement: () => {
      const el = {
        defer: false,
        src: "",
        attributes: {} as Record<string, string>,
        setAttribute(name: string, value: string) {
          el.attributes[name] = value;
        },
      };
      return el;
    },
    querySelector: () => (appended.length ? appended[0] : null),
  };
  return { doc: doc as unknown as Document, appended };
}

describe("getUmamiWebsiteId", () => {
  // Decides whether the tracker, the footer link and the /reichweitenmessung/ page exist.
  it("is undefined without a website id", () => {
    for (const config of [
      undefined,
      {},
      { umamiWebsiteId: "" },
      { umamiWebsiteId: "  " },
      { umamiWebsiteId: "changeme" },
      { umamiWebsiteId: "0a1b2c3d" },
      { umamiWebsiteId: `${WEBSITE_ID}x` },
      { umamiWebsiteId: WEBSITE_ID.replace(/-/g, "") },
    ]) {
      expect(getUmamiWebsiteId({ __APP_CONFIG__: config })).toBeUndefined();
    }
  });

  it("ignores a website id that is not a string", () => {
    const win = { __APP_CONFIG__: { umamiWebsiteId: 42 } };
    expect(
      getUmamiWebsiteId(
        win as unknown as Parameters<typeof getUmamiWebsiteId>[0],
      ),
    ).toBeUndefined();
  });

  it("returns the trimmed website id", () => {
    expect(
      getUmamiWebsiteId({
        __APP_CONFIG__: { umamiWebsiteId: ` ${WEBSITE_ID} ` },
      }),
    ).toBe(WEBSITE_ID);
    expect(
      getUmamiWebsiteId({
        __APP_CONFIG__: { umamiWebsiteId: WEBSITE_ID.toUpperCase() },
      }),
    ).toBe(WEBSITE_ID.toUpperCase());
  });
});

describe("initAnalytics", () => {
  it("adds no script without a website id", () => {
    for (const config of [
      undefined,
      {},
      { umamiWebsiteId: "" },
      { umamiWebsiteId: "  " },
      { umamiWebsiteId: "changeme" },
      { umamiWebsiteId: "0a1b2c3d" },
    ]) {
      const { doc, appended } = fakeDocument();
      const win: Parameters<typeof initAnalytics>[0] = {
        __APP_CONFIG__: config,
      };
      initAnalytics(win, doc);
      expect(appended).toHaveLength(0);
      expect(win.umamiBeforeSend).toBeUndefined();
    }
  });

  it("adds the tracker with the expected attributes and registers the hook", () => {
    const { doc, appended } = fakeDocument();
    const win: Parameters<typeof initAnalytics>[0] = {
      __APP_CONFIG__: { umamiWebsiteId: WEBSITE_ID },
    };
    initAnalytics(win, doc);

    expect(win.umamiBeforeSend).toBeTypeOf("function");
    expect(appended).toHaveLength(1);
    const script = appended[0];
    expect(script.src).toBe(UMAMI_SCRIPT_URL);
    expect(script.defer).toBe(true);
    expect(script.attributes).toEqual({
      "data-website-id": WEBSITE_ID,
      "data-before-send": "umamiBeforeSend",
      "data-do-not-track": "true",
      "data-exclude-hash": "true",
    });
  });

  it("does not add the tracker twice", () => {
    const { doc, appended } = fakeDocument();
    const win = { __APP_CONFIG__: { umamiWebsiteId: WEBSITE_ID } };
    initAnalytics(win, doc);
    initAnalytics(win, doc);
    expect(appended).toHaveLength(1);
  });
});

describe("opt-out", () => {
  function memoryStorage() {
    const data = new Map<string, string>();
    return {
      data,
      getItem: (key: string) => data.get(key) ?? null,
      setItem: (key: string, value: string) => void data.set(key, value),
      removeItem: (key: string) => void data.delete(key),
    };
  }

  it("sets and removes umami.disabled", () => {
    const storage = memoryStorage();
    expect(isTrackingDisabled(storage)).toBe(false);

    setTrackingDisabled(storage, true);
    expect(storage.data.get(UMAMI_DISABLED_KEY)).toBe("1");
    expect(isTrackingDisabled(storage)).toBe(true);

    setTrackingDisabled(storage, false);
    expect(storage.data.has(UMAMI_DISABLED_KEY)).toBe(false);
    expect(isTrackingDisabled(storage)).toBe(false);
  });

  it("throws when storage cannot be read, so the page can say so", () => {
    const broken = {
      getItem: () => {
        throw new Error("blocked");
      },
      setItem: () => {},
      removeItem: () => {},
    };
    expect(() => isTrackingDisabled(broken)).toThrow("blocked");
  });
});
