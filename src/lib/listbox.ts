// The keyboard of a search box with a list of options below it (ARIA combobox): the EBD and the
// Prozess box of /ebd. The focus stays in the input, the active option is named by
// aria-activedescendant.

export interface ListboxState {
  open: boolean;
  active: number; // index of the active option, -1 for none
}

export interface ListboxStep extends ListboxState {
  pick?: number; // index of the option to take
}

// a key with a modifier, or one that belongs to an input method composing a character (229 where
// isComposing is not set), is no command
export const isPlainKey = (event: KeyboardEvent) =>
  !(
    event.isComposing ||
    event.keyCode === 229 ||
    event.altKey ||
    event.ctrlKey ||
    event.metaKey ||
    event.shiftKey
  );

// What a key does in a list of `count` options; undefined for a key the box leaves alone.
export function listboxKey(
  event: KeyboardEvent,
  { open, active }: ListboxState,
  count: number,
): ListboxStep | undefined {
  if (!isPlainKey(event)) return;
  const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
  let next: ListboxStep | undefined;
  if (step) {
    const from = open ? active : -1;
    next = {
      open: true,
      active:
        from === -1 && step === -1
          ? count - 1
          : count
            ? (from + step + count) % count
            : -1,
    };
  } else if (open && event.key === "Escape") {
    next = { open: false, active: -1 };
  } else if (open && event.key === "Enter" && active >= 0) {
    next = { open: false, active: -1, pick: active };
  }
  if (next) {
    // the key is used up: one Escape closes one layer
    event.preventDefault();
    event.stopPropagation();
  }
  return next;
}

// whether the target of a key press is a box whose list is open, the layer above all others
export const isOpenCombobox = (target: EventTarget | null) =>
  target instanceof Element &&
  target.matches('[role="combobox"][aria-expanded="true"]');

// svelte action: scrolls the option into the list's view when it becomes the active one
export function revealWhenActive(node: HTMLElement, isActive: boolean) {
  const reveal = (now: boolean) => {
    if (now) node.scrollIntoView?.({ block: "nearest" });
  };
  reveal(isActive);
  return { update: reveal };
}
