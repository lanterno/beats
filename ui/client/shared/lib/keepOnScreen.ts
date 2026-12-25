/** Space left between a floating panel and the edge of the screen, in pixels. */
const EDGE = 8;

/**
 * Moves an absolutely placed panel sideways until it is inside the screen, for a
 * menu that hangs from a control near an edge. Run it before the first paint, as
 * a ref or in a layout effect. It sets `left` and not `translate`, after which Chromium
 * still lets a phone's page slide as far as the panel first reached.
 */
export function keepOnScreen(panel: HTMLElement | null) {
	if (!panel) return;
	const { left, right } = panel.getBoundingClientRect();
	const width = document.documentElement.clientWidth;
	const shift = left < EDGE ? EDGE - left : Math.min(0, width - EDGE - right);
	if (shift !== 0) panel.style.left = `${panel.offsetLeft + shift}px`;
}
