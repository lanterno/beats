import { describe, expect, it } from "vitest";
import { accessHeadline } from "./Access";

describe("accessHeadline", () => {
	it("counts people and operators", () => {
		expect(accessHeadline([])).toBe("Nobody is on the allowlist.");
		expect(accessHeadline([{ email: "a", role: "operator" }])).toBe("One person can reach this.");
		expect(
			accessHeadline([
				{ email: "a", role: "operator" },
				{ email: "b", role: "viewer" },
			]),
		).toBe("2 people can reach this, one of them an operator.");
	});
});
