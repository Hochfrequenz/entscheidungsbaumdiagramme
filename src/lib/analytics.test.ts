import { describe, expect, it } from "vitest";

import {
  beforeSend,
  getUmamiWebsiteId,
  initAnalytics,
  isTrackingDisabled,
  sanitizeUrl,
  setTrackingDisabled,
  UMAMI_DISABLED_KEY,
  UMAMI_SCRIPT_URL,
} from "./analytics";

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

  it("drops allowlisted values that look like personal data", () => {
    expect(sanitizeUrl("/ebd/?ebd=max@example.com&formatversion=FV2604")).toBe(
      "/ebd/?formatversion=FV2604",
    );
    expect(sanitizeUrl("/ebd/?ebd=51238696781")).toBe("/ebd/");
    expect(sanitizeUrl("/ebd/?ebd=DE0001234567890123456789012345678")).toBe(
      "/ebd/",
    );
  });

  it("catches IDs hidden behind letters or separators", () => {
    for (const value of [
      "malo51238696781",
      "512 386 967 81",
      "512.3869.6781",
      "512-386-967_81",
      "512/38696781",
      "DE 0001 2345 6789 0123 4567 8901 2345 678",
      "nelo:E1234567890",
      "C12345678901",
      "tel+4917612345678",
      "max(at)example@com",
    ]) {
      expect(sanitizeUrl(`/ebd/?ebd=${encodeURIComponent(value)}`), value).toBe(
        "/ebd/",
      );
    }
  });

  it("fails closed on values that are still encoded after decoding", () => {
    // %2540 decodes to %40, i.e. a hidden "@"
    expect(sanitizeUrl("/ebd/?ebd=max%2540example.com")).toBe("/ebd/");
    // a malformed escape cannot be decoded
    expect(sanitizeUrl("/ebd/?ebd=abc%25zz")).toBe("/ebd/");
    expect(sanitizeUrl("/ebd/?ebd=abc%zz")).toBe("/ebd/");
    // MaLo-ID encoded twice and four times (one round more than is decoded)
    const malo = "51238696781";
    const encode = (v: string) =>
      [...v].map((c) => `%${c.charCodeAt(0).toString(16)}`).join("");
    const twice = encode(malo).replace(/%/g, "%25");
    expect(sanitizeUrl(`/ebd/?ebd=${twice}`)).toBe("/ebd/");
    let fourTimes = encode(malo);
    for (let i = 0; i < 3; i++) fourTimes = fourTimes.replace(/%/g, "%25");
    expect(sanitizeUrl(`/ebd/?ebd=${fourTimes}`)).toBe("/ebd/");
  });

  it("still keeps normal values with spaces or umlauts", () => {
    expect(sanitizeUrl("/ebd/?chapter=WiM+Strom")).toBe(
      "/ebd/?chapter=WiM+Strom",
    );
    expect(sanitizeUrl("/ebd/?rolle=%C3%9CNB&chapter=GeLi%20Gas")).toBe(
      "/ebd/?rolle=%C3%9CNB&chapter=GeLi+Gas",
    );
  });

  it("keeps the real values of the allowlisted parameters", () => {
    const url =
      "/ebd/?formatversion=FV2604&ebd=E_0453&rolle=LF%2CNB%2CMSB&chapter=GPKE%2CWiM+Strom";
    expect(sanitizeUrl(url)).toBe(url);
  });

  it("drops allowlisted values longer than 100 characters", () => {
    expect(sanitizeUrl(`/ebd/?chapter=${"a".repeat(101)}`)).toBe("/ebd/");
    expect(sanitizeUrl(`/ebd/?chapter=${"a".repeat(100)}`)).toBe(
      `/ebd/?chapter=${"a".repeat(100)}`,
    );
  });

  it("leaves urls without a query alone and handles empty input", () => {
    expect(sanitizeUrl("/mcp-info/")).toBe("/mcp-info/");
    expect(sanitizeUrl("")).toBe("");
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
    expect(beforeSend("event", payload)).toEqual({
      website: "id",
      hostname: "ebd.hochfrequenz.app",
      title: "EBD",
      url: "/ebd/?ebd=E_0453",
      referrer: "https://login.example.com/",
    });
  });

  it("copes with an empty or missing referrer", () => {
    expect(beforeSend("event", { url: "/", referrer: "" })).toEqual({
      url: "/",
      referrer: "",
    });
    expect(beforeSend("event", { url: "/" })).toEqual({ url: "/" });
  });

  it("returns the payload, never null", () => {
    const payload = { url: "/" };
    expect(beforeSend("event", payload)).toBe(payload);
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
      getUmamiWebsiteId({ __APP_CONFIG__: { umamiWebsiteId: " 0a1b2c3d " } }),
    ).toBe("0a1b2c3d");
  });
});

describe("initAnalytics", () => {
  it("adds no script without a website id", () => {
    for (const config of [
      undefined,
      {},
      { umamiWebsiteId: "" },
      { umamiWebsiteId: "  " },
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
      __APP_CONFIG__: { umamiWebsiteId: "0a1b2c3d" },
    };
    initAnalytics(win, doc);

    expect(win.umamiBeforeSend).toBe(beforeSend);
    expect(appended).toHaveLength(1);
    const script = appended[0];
    expect(script.src).toBe(UMAMI_SCRIPT_URL);
    expect(script.defer).toBe(true);
    expect(script.attributes).toEqual({
      "data-website-id": "0a1b2c3d",
      "data-before-send": "umamiBeforeSend",
      "data-do-not-track": "true",
      "data-exclude-hash": "true",
    });
  });

  it("does not add the tracker twice", () => {
    const { doc, appended } = fakeDocument();
    const win = { __APP_CONFIG__: { umamiWebsiteId: "0a1b2c3d" } };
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

  it("reports enabled when storage is unavailable", () => {
    const broken = {
      getItem: () => {
        throw new Error("blocked");
      },
      setItem: () => {},
      removeItem: () => {},
    };
    expect(isTrackingDisabled(broken)).toBe(false);
  });
});
