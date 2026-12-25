import type { Readable } from "svelte/store";

/** Context key of the header: whether its menu (below xl) is open, for what sits inside it. */
export const HEADER_MENU_OPEN = Symbol("header-menu-open");

export type HeaderMenuOpen = Readable<boolean>;
