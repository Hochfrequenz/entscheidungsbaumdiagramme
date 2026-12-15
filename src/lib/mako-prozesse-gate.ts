// The MaKo-Prozesse app goes live on 2026-12-18 (Berlin time). Until then its pill in the
// footer stays hidden.
// TODO: this gate can be deleted after 2026-12-18 (render the pill unconditionally).
export const MAKO_PROZESSE_LIVE_FROM = new Date("2026-12-18T00:00:00+01:00");

export function isMakoProzesseLive(now: Date): boolean {
  return now.getTime() >= MAKO_PROZESSE_LIVE_FROM.getTime();
}
