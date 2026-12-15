import { describe, expect, it } from "vitest";
import { describeReach } from "./assistantTokens";

const NAMES = new Map([
	["a", "Acme"],
	["b", "Beta"],
	["c", "Site"],
]);

describe("describeReach", () => {
	it("says every project for no list, and for an API that sends none", () => {
		expect(describeReach(null, NAMES, true)).toBe("Reads every project");
		expect(describeReach(undefined, NAMES, true)).toBe("Reads every project");
	});

	it("names the projects", () => {
		expect(describeReach(["a"], NAMES, true)).toBe("Reads Acme");
		expect(describeReach(["a", "b"], NAMES, true)).toBe("Reads Acme and Beta");
		expect(describeReach(["a", "b", "c"], NAMES, true)).toBe("Reads Acme, Beta and Site");
	});

	it("says a project that is gone is gone", () => {
		expect(describeReach(["a", "x"], NAMES, true)).toBe("Reads Acme and one project that is gone");
		expect(describeReach(["x", "a", "y"], NAMES, true)).toBe(
			"Reads Acme and 2 projects that are gone",
		);
	});

	it("says a token with nothing left reads nothing", () => {
		expect(describeReach(["x"], NAMES, true)).toBe("Reads nothing: its project is gone");
		expect(describeReach(["x", "y"], NAMES, true)).toBe("Reads nothing: its projects are gone");
	});

	it("counts a project it can't name, rather than call it gone, until every name is in", () => {
		expect(describeReach(["x"], NAMES, false)).toBe("Reads one project");
		expect(describeReach(["x", "y"], NAMES, false)).toBe("Reads 2 projects");
		expect(describeReach(["a", "x"], NAMES, false)).toBe("Reads Acme and 1 more");
	});
});
