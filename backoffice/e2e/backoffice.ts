/** Opening a page of the back office on one of the days of `days.ts`. */

import { expect, type Page, type Route } from "@playwright/test";
import axe from "axe-core";
import type { AccountMatch, CommandPreview } from "@/shared/api/schema";
import { AWAY, type Day, NOW } from "./days";

/** The page's two typefaces, which it asks Google for, by the name they have in
 * `@fontsource`: a page is as wide as its text, and that depends on the face. */
const FACES: Record<string, { files: string; weights: number[] }> = {
	"M PLUS Rounded 1c": { files: "m-plus-rounded-1c", weights: [400, 500, 700, 800] },
	"Zen Maru Gothic": { files: "zen-maru-gothic", weights: [400, 500, 700] },
};
const STYLESHEET = Object.entries(FACES)
	.flatMap(([family, { files, weights }]) =>
		weights.map(
			(weight) =>
				`@font-face { font-family: "${family}"; font-weight: ${weight}; src: url(https://fonts.gstatic.com/${files}-latin-${weight}-normal.woff2) format("woff2"); }`,
		),
	)
	.join("\n");

/** Answers what a page asks another host for, from files: nothing leaves this
 * machine, and any host but Google's two fails, as its content policy has it. */
function elsewhere(route: Route) {
	const url = new URL(route.request().url());
	const file = url.pathname.slice(1);
	if (url.host === "fonts.googleapis.com")
		return route.fulfill({ contentType: "text/css", body: STYLESHEET });
	if (url.host === "fonts.gstatic.com")
		return route.fulfill({
			path: `node_modules/@fontsource/${file.split("-latin-")[0]}/files/${file}`,
			contentType: "font/woff2",
			headers: { "access-control-allow-origin": "*" },
		});
	return route.abort();
}

const json = (route: Route, status: number, body: unknown) =>
	route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });

/** Which of the day's reads a request is for: "/accounts/67…" is
 * "/accounts/{user_id}", and "/accounts/67…/coach" is not. */
function readOf(day: Day, path: string): keyof Day["reads"] | undefined {
	const paths = Object.keys(day.reads) as Array<keyof Day["reads"]>;
	return paths.find((p) => new RegExp(`^${p.replace(/\{\w+\}/g, "[^/]+")}$`).test(path));
}

const PREVIEW = /\/commands\/([\w.]+)\/preview$/;

/** What the day answers to a request: a status and a body. */
function answer(
	day: Day,
	matches: AccountMatch[],
	url: URL,
): { status: number; body: unknown } | null {
	const away = { status: 500, body: "Internal Server Error" };
	const command = PREVIEW.exec(url.pathname)?.[1];
	if (command) {
		const found = day.previews[command as keyof Day["previews"]];
		if (!found) return null;
		if (found === AWAY) return away;
		if ("status" in found) return { status: found.status, body: found };
		const preview: CommandPreview = {
			command,
			subject_kind: command.split(".")[0],
			subject_id: "",
			before: {},
			confirmation_required: false,
			confirm_with_id: false,
			already_queued: false,
			runs_after: null,
			window_days: null,
			...found,
		};
		return { status: 200, body: preview };
	}
	if (url.pathname === "/api/operator/accounts/lookup") return { status: 200, body: matches };
	const path = readOf(day, url.pathname);
	if (!path) return null;
	const read = day.reads[path];
	if (read === AWAY) return away;
	return { status: 200, body: typeof read === "function" ? read(url.searchParams) : read };
}

/** Opens a page and waits until each of its reads has answered or failed.
 * Returns what went wrong on the way, but for what the day itself refused: the
 * browser logs each of those as an error. */
export async function open(
	page: Page,
	day: Day,
	path: string,
	{ matches = [] }: { matches?: AccountMatch[] } = {},
): Promise<string[]> {
	const problems: string[] = [];
	const refused = new Set<string>();
	page.on("pageerror", (error) => problems.push(String(error)));
	page.on("console", (message) => {
		if (message.type() !== "error") return;
		const about = message.location().url;
		if (message.text().startsWith("Failed to load resource") && refused.has(about)) return;
		problems.push(`${message.text()} (${about})`);
	});
	await page.route(/^https:/, elsewhere);
	await page.route("**/api/operator/**", (route) => {
		const url = new URL(route.request().url());
		const answered = answer(day, matches, url);
		if (!answered) problems.push(`no day answers ${route.request().method()} ${url.pathname}`);
		const { status, body } = answered ?? { status: 501, body: {} };
		if (status >= 400) refused.add(url.href);
		return json(route, status, body);
	});
	await page.clock.setFixedTime(NOW);
	await page.goto(path);
	await settled(page);
	// Asked for until it is so: a page fetches a typeface as it first draws a
	// word in it, and until then it has none to wait for.
	const faces = () =>
		page.evaluate(() =>
			[...document.fonts]
				.filter((f) => f.status === "loaded")
				.map((f) => f.family)
				.join(),
		);
	await expect
		.poll(faces, "drawn in its own typefaces")
		.toMatch(/M PLUS.*Zen Maru|Zen Maru.*M PLUS/);
	await page.evaluate(async () => {
		await document.fonts.ready;
	});
	return problems;
}

/** Until nothing on the page says that it is still reading. */
export async function settled(page: Page): Promise<void> {
	await expect(page.getByRole("heading").first()).toBeVisible();
	await expect(page.getByText(/^(Loading|Reading the .*)…$/)).toHaveCount(0);
}

/** What sticks out of the window on the right, which makes the whole page
 * slide; what scrolls inside a box of its own does not. */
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

/** Until what the page measures after it has drawn, such as whether a table
 * scrolls, has been measured and drawn in its turn. */
function drawn(page: Page): Promise<void> {
	return page.evaluate(
		() =>
			new Promise((done) => {
				requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(done, 50)));
			}),
	);
}

/** The sky's colours in the upper third of the window (client/tokens.css), where
 * a title and what stands beside it are; whatever is lower is on a panel. It is
 * a gradient, over which axe cannot tell a contrast and says nothing, not of
 * what is on a panel either: so it is asked over one plain colour at a time. */
const SKY = ["--sky-1", "--sky-2"];

/** What axe finds wrong, a line each. */
export async function inaccessible(page: Page): Promise<string[]> {
	await drawn(page);
	// Evaluated and not added as a script, which the page's policy refuses.
	await page.evaluate(axe.source);
	return page.evaluate(async (sky) => {
		const here = (window as unknown as { axe: typeof axe }).axe;
		const found = new Set<string>();
		for (const colour of sky) {
			document.body.style.background = `var(${colour})`;
			const { violations, incomplete } = await here.run(document, {
				resultTypes: ["violations", "incomplete"],
				// Else it fetches the stylesheets of other hosts, which the policy refuses.
				preload: false,
				...(colour === sky[0] ? {} : { runOnly: ["color-contrast"] }),
			});
			for (const { id, help, nodes } of violations)
				for (const { target, any } of nodes)
					found.add(`${id}: ${help} (${target.join(" ")})${any[0] ? ` ${any[0].message}` : ""}`);
			for (const { id, nodes } of incomplete)
				for (const { target, any } of nodes)
					if (id === "color-contrast" && any[0]?.data?.messageKey === "bgGradient")
						found.add(`${id}: it stands on a gradient, so nobody can tell (${target.join(" ")})`);
		}
		document.body.style.background = "";
		return [...found];
	}, SKY);
}
