import { describe, expect, it } from "vitest";
import { rememberReturnTo, takeReturnTo } from "./returnTo";

function memory() {
	const map = new Map<string, string>();
	return {
		getItem: (k: string) => map.get(k) ?? null,
		setItem: (k: string, v: string) => void map.set(k, v),
		removeItem: (k: string) => void map.delete(k),
	};
}

describe("returnTo", () => {
	it("keeps a local path with its search, once", () => {
		const s = memory();
		rememberReturnTo("/organisations/join/abc?x=1", null, s);
		expect(takeReturnTo("ann", s)).toBe("/organisations/join/abc?x=1");
		expect(takeReturnTo("ann", s)).toBeNull();
	});

	it("keeps nothing for the homepage or the dashboard", () => {
		const s = memory();
		rememberReturnTo("/", null, s);
		rememberReturnTo("/app", null, s);
		expect(takeReturnTo("ann", s)).toBeNull();
	});

	it("never returns to another site", () => {
		const s = memory();
		rememberReturnTo("https://evil.example/", null, s);
		rememberReturnTo("//evil.example/", null, s);
		expect(takeReturnTo("ann", s)).toBeNull();
		s.setItem("beats_return_to", "//evil.example/");
		expect(takeReturnTo("ann", s)).toBeNull();
	});

	it("gives a page somebody signed out of back to them alone", () => {
		const s = memory();
		rememberReturnTo("/project/p1", "ann", s);
		expect(takeReturnTo("ben", s)).toBeNull();
		rememberReturnTo("/project/p1", "ann", s);
		expect(takeReturnTo("ann", s)).toBe("/project/p1");
		// Opened signed out after that, it is whoever signs in's.
		rememberReturnTo("/project/p1", "ann", s);
		rememberReturnTo("/project/p2", null, s);
		expect(takeReturnTo("ben", s)).toBe("/project/p2");
	});

	it("but what a link opens, to whoever signs in", () => {
		const s = memory();
		for (const path of [
			"/organisations/join#abc",
			"/organisations/join/abc",
			"/assistant-requests/r1",
		]) {
			rememberReturnTo(path, "ann", s);
			expect(takeReturnTo("ben", s)).toBe(path);
		}
	});
});
