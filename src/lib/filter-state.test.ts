// @vitest-environment jsdom
// The filters of /ebd: what the panel shows is what the EBD list is filtered by.
import { flushSync, mount, tick, unmount } from "svelte";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("$app/navigation", () => ({ goto: vi.fn(), beforeNavigate: vi.fn() }));
vi.mock("$app/env", () => ({ browser: true }));
vi.mock("$app/paths", () => ({
  asset: (path: string) => `/${path}`,
  resolve: (path: string) => (path.startsWith("/") ? path : `/${path}`),
}));

const ebd = (
  code: string,
  role: string,
  chapter: string,
  section: string,
  pruefidentifikatoren: string[] = [],
) => ({
  name: { ebd_code: code, ebd_name: `${code} Test`, pruefidentifikatoren },
  meta: {
    metadata: {
      ebd_code: code,
      role,
      chapter,
      section,
      pruefidentifikatoren: [],
    },
  },
});

// section heading = the text after the number, see extractSectionHeading
const catalog = [
  ebd("E_0001", "LF", "GPKE", "1.1 Lieferbeginn", ["55001"]),
  ebd("E_0002", "NB", "GPKE", "1.2 Lieferbeginn", ["55001"]),
  ebd("E_0003", "LF", "WiM", "2.1 Lieferende"),
  ebd("E_0004", "NB", "WiM", "2.2 Lieferende"),
];
const byCode = Object.fromEntries(
  catalog.map((e) => [e.name.ebd_code, e.meta]),
);
const versions = ["FV2610", "FV2604"];
const perVersion = <T>(value: T) =>
  Object.fromEntries(versions.map((version) => [version, value]));
const data = {
  ebds: perVersion(catalog.map((e) => e.name)),
  metadata: perVersion(byCode),
  roles: perVersion(["LF", "NB"]),
  chapters: perVersion(["GPKE", "WiM"]),
  formatVersions: versions.map((code) => ({
    code,
    detailedFormatVersion: code,
  })),
  initialState: {
    formatVersion: "",
    ebd: "",
    roles: [],
    chapters: [],
    ebdList: [],
  },
};

let mounted: Record<string, unknown> | undefined;

async function settle() {
  await new Promise((done) => setTimeout(done));
  flushSync();
}

async function open(query = "?formatversion=FV2610") {
  window.history.replaceState(null, "", `/ebd/${query}`);
  const { default: Page } =
    (await import("../routes/ebd/+page.svelte")) as unknown as {
      default: Parameters<typeof mount>[0];
    };
  mounted = mount(Page, { target: document.body, props: { data } });
  flushSync();
  await settle();
  await togglePanel();
}

const one = <T extends Element = HTMLElement>(selector: string) =>
  document.querySelector<T>(selector)!;

async function fire(element: Element, event: Event) {
  element.dispatchEvent(event);
  await tick();
  flushSync();
}
const click = (element: Element, type = "click") =>
  fire(element, new MouseEvent(type, { bubbles: true, cancelable: true }));

const togglePanel = () => click(one("div.pr-4 > button"));
const reopenPanel = async () => {
  await togglePanel();
  await togglePanel();
};

const sectionInput = () => one<HTMLInputElement>("#section-search");
const focusSection = () => fire(sectionInput(), new FocusEvent("focus"));
const blurSection = () => fire(sectionInput(), new FocusEvent("blur"));
async function typeSection(text: string) {
  sectionInput().value = text;
  await fire(sectionInput(), new Event("input", { bubbles: true }));
}
async function pickSection(heading: string) {
  await focusSection();
  const option = [
    ...sectionInput().parentElement!.parentElement!.querySelectorAll("button"),
  ].find((button) => button.textContent?.trim() === heading)!;
  await click(option, "mousedown");
  await blurSection();
}
const clearSection = () =>
  click(one('button[aria-label="Prozessfilter zurücksetzen"]'));

async function choose(id: string, value: string) {
  const select = one<HTMLSelectElement>(`#${id}`);
  select.value = value;
  await fire(select, new Event("change", { bubbles: true }));
}
const chips = (id: string) =>
  [...one(`#${id}`).parentElement!.querySelectorAll("button")].map((button) =>
    button.textContent?.trim(),
  );
const removeChip = (id: string) =>
  click(one(`#${id}`).parentElement!.querySelector("button")!);

// the EBDs the list offers
async function listed() {
  const input = one<HTMLInputElement>("#ebd-input");
  await fire(input, new FocusEvent("focus"));
  const codes = [
    ...input.parentElement!.parentElement!.querySelectorAll(
      ":scope > div:last-child > button > span:first-child",
    ),
  ].map((span) => span.textContent!.split(" ")[0]);
  await fire(input, new FocusEvent("blur"));
  return codes;
}

const all = ["E_0001", "E_0002", "E_0003", "E_0004"];

beforeEach(() => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false }));
});

afterEach(() => {
  if (mounted) unmount(mounted);
  mounted = undefined;
  document.body.innerHTML = "";
  vi.unstubAllGlobals();
});

describe("Prozess filter", () => {
  it("shows the active section after the panel is reopened, and clears it there", async () => {
    await open();
    await pickSection("Lieferbeginn");
    await reopenPanel();
    expect(sectionInput().value).toBe("Lieferbeginn");
    expect(await listed()).toEqual(["E_0001", "E_0002"]);
    await clearSection();
    expect(sectionInput().value).toBe("");
    expect(await listed()).toEqual(all);
  });

  it("keeps showing the section after the box was focused and left", async () => {
    await open();
    await pickSection("Lieferbeginn");
    await focusSection();
    await blurSection();
    expect(sectionInput().value).toBe("Lieferbeginn");
  });

  it("drops typed text that selected nothing", async () => {
    await open();
    await pickSection("Lieferbeginn");
    await focusSection();
    await typeSection("Liefere");
    await blurSection();
    expect(sectionInput().value).toBe("Lieferbeginn");
    expect(await listed()).toEqual(["E_0001", "E_0002"]);
  });

  it("names the active section and offers to clear it while the box is searched", async () => {
    await open();
    await pickSection("Lieferbeginn");
    await focusSection();
    expect(sectionInput().value).toBe("");
    expect(sectionInput().placeholder).toBe("Lieferbeginn");
    await clearSection();
    expect(sectionInput().placeholder).toBe("");
    expect(await listed()).toEqual(all);
  });

  it("stays applied when a role or chapter is chosen and removed", async () => {
    await open();
    await pickSection("Lieferbeginn");
    await choose("role-select", "LF");
    expect(await listed()).toEqual(["E_0001"]);
    await removeChip("role-select");
    expect(await listed()).toEqual(["E_0001", "E_0002"]);
    await choose("chapter-select", "WiM");
    expect(await listed()).toEqual([]);
    await reopenPanel();
    expect(sectionInput().value).toBe("Lieferbeginn");
    expect(chips("chapter-select")).toEqual(["WiM"]);
    expect(await listed()).toEqual([]);
  });

  it("stays applied when the Prüfidentifikator lookup is removed", async () => {
    await open("?formatversion=FV2610&pruefi=55001");
    await pickSection("Lieferende");
    expect(await listed()).toEqual([]);
    await click(one('[aria-label="Filter Prüfidentifikator entfernen"]'));
    expect(sectionInput().value).toBe("Lieferende");
    expect(await listed()).toEqual(["E_0003", "E_0004"]);
  });
});

describe("filters and the Formatversion", () => {
  it("empties every filter shown in the open panel", async () => {
    await open();
    await choose("role-select", "LF");
    await choose("chapter-select", "GPKE");
    await pickSection("Lieferbeginn");
    await choose("format-version-select", "FV2604");
    expect(chips("role-select")).toEqual(["alle"]);
    expect(chips("chapter-select")).toEqual(["alle"]);
    expect(sectionInput().value).toBe("");
    expect(await listed()).toEqual(all);
  });
});

describe("filters from the URL (load, reload, Back and Forward)", () => {
  it("shows and applies role and chapter, also after the panel is reopened", async () => {
    await open("?formatversion=FV2610&rolle=LF&chapter=WiM");
    for (let round = 0; round < 2; round++) {
      expect(chips("role-select")).toEqual(["LF"]);
      expect(chips("chapter-select")).toEqual(["WiM"]);
      expect(sectionInput().value).toBe("");
      expect(await listed()).toEqual(["E_0003"]);
      await reopenPanel();
    }
  });
});

describe("EBD box and filters", () => {
  const box = () => one<HTMLInputElement>("#ebd-input");
  const arrow = (id: string) => one(`#${id}`).closest("button")!;

  async function pickEbd(code: string) {
    await fire(box(), new FocusEvent("focus"));
    const option = [
      ...box().parentElement!.parentElement!.querySelectorAll("button"),
    ].find((button) => button.textContent?.trim().startsWith(code))!;
    await click(option, "mousedown");
    await fire(box(), new FocusEvent("blur"));
    await settle();
  }

  beforeEach(() => {
    vi.stubGlobal(
      "ResizeObserver",
      class {
        observe() {}
        disconnect() {}
      },
    );
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: true, text: async () => "<svg></svg>" }),
    );
  });

  it("keeps the selected EBD while the filters keep it listed", async () => {
    await open();
    await pickEbd("E_0001");
    await choose("role-select", "LF");
    expect(box().value).toBe("E_0001 Test");
    await choose("chapter-select", "GPKE");
    expect(box().value).toBe("E_0001 Test");
    await pickSection("Lieferbeginn");
    expect(box().value).toBe("E_0001 Test");
  });

  it("keeps box and diagram when the filters exclude the selected EBD, and after clearing them", async () => {
    await open();
    await pickEbd("E_0001");
    await choose("role-select", "NB");
    expect(await listed()).toEqual(["E_0002", "E_0004"]);
    expect(box().value).toBe("E_0001 Test");
    expect(one('[data-testid="diagram-frame"]').innerHTML).toContain("<svg");
    // it has no neighbour in this list
    for (const id of ["previousEbd", "nextEbd"]) {
      expect(arrow(id).classList).toContain("opacity-35");
    }
    await removeChip("role-select");
    expect(box().value).toBe("E_0001 Test");
    expect(arrow("nextEbd").classList).not.toContain("opacity-35");
    await click(arrow("nextEbd"));
    expect(box().value).toBe("E_0002 Test");
  });

  it("names the EBD of a deep link whose filters exclude it", async () => {
    await open("?formatversion=FV2610&rolle=NB&ebd=E_0001");
    expect(box().value).toBe("E_0001 Test");
    await listed();
    expect(box().value).toBe("E_0001 Test");
  });

  it("can be emptied while the selected EBD is excluded", async () => {
    await open("?formatversion=FV2610&rolle=NB&ebd=E_0001");
    await click(one('[aria-label="Suche zurücksetzen"]'));
    expect(box().value).toBe("");
    expect(await listed()).toEqual(["E_0002", "E_0004"]);
  });

  it("is emptied by a change of the Formatversion", async () => {
    await open();
    await pickEbd("E_0001");
    await choose("format-version-select", "FV2604");
    expect(box().value).toBe("");
  });
});

describe("error page of a missing EBD", () => {
  const box = () => one<HTMLInputElement>("#ebd-input");
  const clearBox = () => click(one('[aria-label="Suche zurücksetzen"]'));
  const errorPage = () =>
    one('[data-testid="diagram-frame"]').textContent!.includes(
      "muss erst noch gepflanzt werden",
    );
  const lastUrl = async () => {
    const { goto } = await import("$app/navigation");
    return vi.mocked(goto).mock.lastCall?.[0] as string;
  };

  it("goes with the clear cross, and the address drops the EBD", async () => {
    await open("?formatversion=FV2610&ebd=E_9999");
    expect(errorPage()).toBe(true);
    await clearBox();
    await settle();
    expect(box().value).toBe("");
    expect(errorPage()).toBe(false);
    expect(await lastUrl()).toBe("/ebd/?formatversion=FV2610");
  });

  it("goes with a change of the Formatversion", async () => {
    await open("?formatversion=FV2610&ebd=E_9999");
    await choose("format-version-select", "FV2604");
    expect(errorPage()).toBe(false);
  });

  beforeEach(() => {
    vi.stubGlobal(
      "ResizeObserver",
      class {
        observe() {}
        disconnect() {}
      },
    );
  });

  // the diagram requests stay open until the test answers them, in the order it likes; the export
  // buttons ask for other files
  function slowFetch() {
    const answers: ((response: unknown) => void)[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) =>
        url.endsWith(".svg")
          ? new Promise((done) => answers.push(done))
          : Promise.resolve({ ok: false }),
      ),
    );
    return answers;
  }
  const diagram = (id: string) => ({
    ok: true,
    text: async () => `<svg id="${id}"></svg>`,
  });
  const frame = () => one('[data-testid="diagram-frame"]');
  const next = () => click(one("#nextEbd").closest("button")!);

  it("keeps the later pick when the answer to the earlier one comes last", async () => {
    const answers = slowFetch();
    await open("?formatversion=FV2610&ebd=E_0001");
    await next();
    answers[1](diagram("second"));
    await settle();
    answers[0](diagram("first"));
    await settle();
    expect(frame().innerHTML).toContain('id="second"');
    expect(frame().innerHTML).not.toContain('id="first"');
  });

  it("drops the shown diagram when the next one answers with an error", async () => {
    const answers = slowFetch();
    await open("?formatversion=FV2610&ebd=E_0001");
    answers[0](diagram("first"));
    await settle();
    await next();
    answers[1]({ ok: false });
    await settle();
    expect(errorPage()).toBe(true);
    const save = [...document.querySelectorAll("button")].find((button) =>
      button.textContent?.includes("Export SVG"),
    )!;
    expect(save.disabled).toBe(true);
  });

  it("drops the EBD from the address when the cross comes before a deep link has loaded", async () => {
    const { goto } = await import("$app/navigation");
    const answers = slowFetch();
    await open("?formatversion=FV2610&ebd=E_0001");
    vi.mocked(goto).mockClear();
    await clearBox();
    answers[0](diagram("first"));
    await settle();
    expect(await lastUrl()).toBe("/ebd/?formatversion=FV2610");
  });

  it.each([
    ["the clear cross", "?formatversion=FV2610&ebd=E_0001", clearBox],
    ["another pick", "?formatversion=FV2610&ebd=E_0001", next],
    [
      "a Prüfidentifikator link",
      "?formatversion=FV2610&pruefi=55001&ebd=E_0001",
      undefined,
    ],
  ])(
    "writes no address once the page is left during a deep-link load (%s)",
    async (_, query, act) => {
      const { goto } = await import("$app/navigation");
      const answers = slowFetch();
      await open(query);
      await act?.();
      vi.mocked(goto).mockClear();
      unmount(mounted!);
      mounted = undefined;
      for (const answer of answers) answer(diagram("late"));
      await settle();
      expect(goto).not.toHaveBeenCalled();
    },
  );

  it.each([
    ["a diagram", { ok: true, text: async () => "<svg></svg>" }],
    ["a missing one", { ok: false }],
  ])("stays away when %s arrives after the clear cross", async (_, answer) => {
    let arrive!: (response: unknown) => void;
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise((done) => (arrive = done))),
    );
    await open("?formatversion=FV2610&ebd=E_0001");
    await clearBox();
    arrive(answer);
    await settle();
    const frame = one('[data-testid="diagram-frame"]');
    expect(errorPage()).toBe(false);
    expect(frame.innerHTML).not.toContain("<svg");
    expect(frame.textContent).not.toContain("EBD wird geladen");
  });
});
