import type { Readable } from "svelte/store";

/**
 * Context key of the header: counts how often the user closed its menu (below xl), so that what
 * sits in the menu can go with it.
 */
export const HEADER_MENU_CLOSES = Symbol("header-menu-closes");

export type HeaderMenuCloses = Readable<number>;
