import type { Readable } from "svelte/store";

/**
 * Context key of the header: whether what sits in its menu is on screen. False below xl while the
 * menu is closed.
 */
export const HEADER_MENU_SHOWN = Symbol("header-menu-shown");

export type HeaderMenuShown = Readable<boolean>;
