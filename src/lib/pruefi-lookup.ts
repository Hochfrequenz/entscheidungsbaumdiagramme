// Exact lookup of the EBDs of a Prüfidentifikator (`?pruefi=`). Plain functions, no framework imports.
import type { EbdNameExtended } from "#lib/types/metadata.ts";

// same rule in all apps: five digits, not starting with 0
export const PRUEFI_PATTERN = /^[1-9]\d{4}$/;

export type PruefiLookup =
  | { state: "none" }
  | { state: "empty" }
  | { state: "invalid"; value: string }
  | { state: "valid"; value: string };

/**
 * `raw` is the first value of the `pruefi` parameter (`URLSearchParams.get`), or null if the
 * parameter is absent.
 */
export function parsePruefi(raw: string | null): PruefiLookup {
  if (raw === null) return { state: "none" };
  const value = raw.trim();
  if (!value) return { state: "empty" };
  return PRUEFI_PATTERN.test(value)
    ? { state: "valid", value }
    : { state: "invalid", value };
}

/** True while the lookup is in the URL, valid or not. */
export function isLookupActive(lookup: PruefiLookup): boolean {
  return lookup.state !== "none";
}

/**
 * The EBDs whose Prüfidentifikatoren contain exactly the number. No lookup: all EBDs.
 * Empty or invalid value: none.
 */
export function filterByPruefi(
  ebds: EbdNameExtended[],
  lookup: PruefiLookup,
): EbdNameExtended[] {
  switch (lookup.state) {
    case "none":
      return ebds;
    case "valid":
      return ebds.filter((ebd) =>
        (ebd.pruefidentifikatoren ?? []).includes(lookup.value),
      );
    default:
      return [];
  }
}

/** FV2404, FV2410 and FV2504 have no EBD with a Prüfidentifikator. */
export function hasPruefiMapping(ebds: EbdNameExtended[]): boolean {
  return ebds.some((ebd) => (ebd.pruefidentifikatoren ?? []).length > 0);
}

/**
 * Message in place of the diagram, or null. `ebds` are all EBDs of the Formatversion, before
 * any filter. Order: invalid or empty, no mapping, no hit.
 */
export function lookupMessage(
  lookup: PruefiLookup,
  formatVersion: string,
  ebds: EbdNameExtended[],
): string | null {
  if (lookup.state === "empty") return "Der Parameter „pruefi“ ist leer.";
  if (lookup.state === "invalid") {
    return `„${lookup.value}“ ist kein gültiger Prüfidentifikator (fünf Ziffern, nicht mit 0 beginnend).`;
  }
  if (lookup.state !== "valid" || !formatVersion) return null;
  if (!hasPruefiMapping(ebds)) {
    return `Für ${formatVersion} liegen keine Zuordnungen von Prüfidentifikatoren zu Entscheidungsbäumen vor.`;
  }
  if (filterByPruefi(ebds, lookup).length === 0) {
    return `Für den Prüfidentifikator ${lookup.value} gibt es in ${formatVersion} keinen Entscheidungsbaum.`;
  }
  return null;
}

/**
 * Text of the chip. `count` is the length of the list after all filters, or null where the
 * chip has no count (no hit, no mapping, invalid value).
 */
export function chipText(lookup: PruefiLookup, count: number | null): string {
  const label =
    lookup.state === "valid" || lookup.state === "invalid"
      ? `Prüfidentifikator ${lookup.value}`
      : "Prüfidentifikator";
  if (count === null) return label;
  return `${label} · ${count} ${count === 1 ? "EBD" : "EBDs"} gefunden`;
}
