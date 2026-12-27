/**
 * Every page, on every day, at the width of a small phone and of a desk
 * (docs/backoffice.md § The pages): it does not slide sideways, nor does
 * anything in it on the phone, it has one title, nothing lands in the console, axe finds nothing, and no part of it
 * says that it failed but on the day everything does.
 */

import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { inaccessible, open, slides, sticksOut } from "./backoffice";
import { ACCOUNT, busy, JOB, ORGANISATION, outage, quiet } from "./days";

/** Each of a page's faults is told, not only the first. */
const softly = expect.configure({ soft: true });

/** How a page and a panel say that they could not be read. */
const FAILED = /^(This could not be read\.|That didn't work\.)$/;

/** What to open for each of the app's routes. */
const PAGES: Record<string, string[]> = {
	"/": ["/"],
	"/queue": ["/queue"],
	"/accounts": ["/accounts"],
	"/accounts/:id": [`/accounts/${ACCOUNT}`],
	"/review/:command/:subject": [
		`/review/account.suspend/${ACCOUNT}`,
		`/review/account.erase/${ACCOUNT}`,
		`/review/job.cancel/${JOB}`,
		"/review/control.set/signups",
		"/review/status.publish/public",
	],
	"/organisations": ["/organisations"],
	"/organisations/:id": [`/organisations/${ORGANISATION}`],
	"/trust": ["/trust"],
	"/people": ["/people", "/people?show=unused&sort=sessions&page=2"],
	"/plan": ["/plan"],
	"/results": ["/results", "/results?since=2026-12-01"],
	"/hours": ["/hours"],
	"/capacity": ["/capacity"],
	"/releases": ["/releases"],
	"/jobs": ["/jobs"],
	"/compliance": ["/compliance"],
	"/audit": ["/audit"],
	"/runbooks": ["/runbooks"],
	"/runbooks/:id": ["/runbooks/api-5xx"],
	"/access": ["/access"],
	"*": ["/no-such-page"],
};

test("every route of the app is opened here", () => {
	const app = readFileSync("client/app/App.tsx", "utf8");
	const routes = [...app.matchAll(/<Route\s+path="([^"]+)"/g)].map((m) => m[1]);
	expect(routes.sort()).toEqual(Object.keys(PAGES).sort());
});

for (const [name, day] of Object.entries({ quiet, busy, outage })) {
	for (const width of [360, 1440]) {
		test.describe(`a day that is ${name}, ${width} px wide`, () => {
			// The page follows the system's hour, so the phone is seen at dusk and
			// the desk in the afternoon: axe reads the colours of both.
			test.use({
				viewport: { width, height: 800 },
				colorScheme: width === 360 ? "dark" : "light",
			});
			for (const path of Object.values(PAGES).flat()) {
				test(path, async ({ page }) => {
					const problems = await open(page, day, path);
					// Closed, a list is in no check: "See every day" and the like.
					await page.locator("details").evaluateAll((all) => {
						for (const one of all) (one as HTMLDetailsElement).open = true;
					});
					softly(await inaccessible(page), "axe").toEqual([]);
					softly(await sticksOut(page), "sticks out").toEqual([]);
					if (width === 360) softly(await slides(page), "slides").toEqual([]);
					softly(await page.locator("h1").count(), "titles").toBe(1);
					softly(problems, "console").toEqual([]);
					if (day !== outage)
						softly(await page.getByText(FAILED).allTextContents(), "failed").toEqual([]);
				});
			}
		});
	}
}
