import { readFileSync } from "node:fs";
import { expect, it } from "vitest";

/**
 * lifepete.com answers an address it does not know with a 404. The app draws the page all the
 * same, so a new route left out of the list looks right in a browser, while a search engine or
 * a chat's link preview is told that there is nothing.
 */
it("every route of the app is an address lifepete.com knows", () => {
	const routes = [
		...readFileSync("client/app/App.tsx", "utf8").matchAll(/<Route\s+path="([^"]+)"/g),
	]
		.map(([, path]) => path)
		.filter((path) => path !== "/" && path !== "*");
	expect(routes.length).toBeGreaterThan(20);

	const [{ regex }] = JSON.parse(readFileSync("firebase.json", "utf8")).hosting.rewrites;
	const known = new RegExp(regex);
	const asked = routes.flatMap((path) => [
		path.replace(/:\w+\??/g, "a1"),
		// Without what may be left out.
		path.replace(/\/:\w+\?/g, ""),
	]);
	expect(asked.filter((path) => !known.test(path))).toEqual([]);
	expect(["/nothing", "/application", "/docs/gone.html"].filter((p) => known.test(p))).toEqual([]);
});
