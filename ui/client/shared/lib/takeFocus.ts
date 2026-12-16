/**
 * A `ref` for what takes the place of what had the focus, which would fall to the top
 * of the page and leave a screen reader with nothing said. With `tabIndex={-1}`.
 */
export const takeFocus = (element: HTMLElement | null) => element?.focus();
