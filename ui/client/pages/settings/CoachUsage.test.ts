import { describe, expect, it } from "vitest";
import { cacheShare } from "./CoachUsage";

describe("cacheShare", () => {
	const day = (input_tokens: number, cache_read: number, cache_creation: number) => ({
		input_tokens,
		cache_read,
		cache_creation,
	});

	it("is what was read from the cache, of all the input there was", () => {
		// A conversation's first call writes what its second one reads: 6,000 of
		// 16,000. Neither is part of `input_tokens`.
		expect(cacheShare([day(2000, 0, 6000), day(2000, 6000, 0)])).toBe("37.5");
		expect(cacheShare([day(100, 0, 0)])).toBe("0.0");
	});

	it("is unknown before anything was sent", () => {
		expect(cacheShare([])).toBe("—");
	});
});
