/** Looking at a page as a person meets it: what is hard to read or to reach on it. */

import type { Page } from "@playwright/test";
import axe from "axe-core";

/** Where `pages.setup.ts` leaves the people it made for `pages.spec.ts`. */
export const WORLD = "e2e/.auth/pages.json";

export interface World {
	/** Each one's session token, and "" for somebody signed out. */
	tokens: { nobody: string; newcomer: string; kim: string; nora: string };
	/** The ids in the addresses, by what they are. */
	ids: Record<
		"job" | "side" | "client" | "managed" | "organisation" | "request" | "report" | "invitation",
		string
	>;
}

/** What sticks out of the window on the right, which makes the whole page slide; what
 * scrolls inside a box of its own does not. */
export function sticksOut(page: Page): Promise<string[]> {
	return page.evaluate(() => {
		const width = document.documentElement.clientWidth;
		if (document.documentElement.scrollWidth <= width) return [];
		const scrolls = (el: Element | null): boolean =>
			el !== null &&
			el !== document.body &&
			(getComputedStyle(el).overflowX !== "visible" || scrolls(el.parentElement));
		const out: string[] = [];
		for (const el of document.querySelectorAll("body *")) {
			const right = Math.round(el.getBoundingClientRect().right);
			if (right > width && !scrolls(el.parentElement))
				out.push(
					`${el.tagName.toLowerCase()} "${el.textContent?.slice(0, 60)}" to ${right} of ${width}`,
				);
		}
		// The innermost come last, and say what is too wide.
		return out.length > 0 ? out.slice(-3) : ["something, to nobody's right edge"];
	});
}

/** Over a gradient axe cannot tell a contrast and says nothing. So the painting of the sky
 * is taken away, and the page read over one plain colour of it at a time; likewise a wash on
 * a panel is each of its colours in turn. The warm band and the hills at the foot of the sky
 * are not among them: there the text's halo is what it is read on (`.on-sky` in global.css). */
const SKY = ["--sky-top", "--sky-mid", "--sky-low"];

/** What axe finds wrong, a line each. */
export async function inaccessible(page: Page): Promise<string[]> {
	await page.evaluate(axe.source);
	return page.evaluate(async (sky) => {
		const here = (window as unknown as { axe: typeof axe }).axe;
		const found = new Set<string>();
		const painting = document.querySelector<HTMLElement>(".sky");
		const washes = [...document.querySelectorAll<HTMLElement>("body *")].flatMap((el) => {
			const { backgroundImage } = getComputedStyle(el);
			if (!backgroundImage.includes("gradient") || painting?.contains(el)) return [];
			return [
				{ el, was: el.style.cssText, colours: backgroundImage.match(/rgba?\([^)]*\)/g) ?? [] },
			];
		});
		if (painting) painting.style.display = "none";
		const passes = Math.max(painting ? sky.length : 1, ...washes.map((w) => w.colours.length));
		for (let pass = 0; pass < passes; pass++) {
			if (painting) document.body.style.background = `var(${sky[pass % sky.length]})`;
			for (const { el, colours } of washes)
				el.style.background = colours[pass % colours.length] ?? "none";
			const { violations } = await here.run(document, {
				resultTypes: ["violations"],
				...(pass === 0 ? {} : { runOnly: ["color-contrast"] }),
			});
			for (const { id, help, nodes } of violations)
				for (const { target, any } of nodes)
					found.add(`${id}: ${help} (${target.join(" ")})${any[0] ? ` ${any[0].message}` : ""}`);
		}
		document.body.style.background = "";
		for (const { el, was } of washes) el.style.cssText = was;
		if (painting) painting.style.display = "";
		return [...found];
	}, SKY);
}
