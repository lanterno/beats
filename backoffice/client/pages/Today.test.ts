import { describe, expect, it } from "vitest";
import { monthSpend } from "./Today";

const NOW = new Date("2026-11-14T12:00:00Z");

describe("monthSpend", () => {
	const cost = (day: string, cost_usd: number) => ({
		day,
		model: "m",
		cost_usd,
		input_tokens: 0,
		cache_read_tokens: 0,
		calls: 1,
	});

	it("sums this UTC month only", () => {
		const capacity = {
			collections: [],
			coach_cost: [cost("2026-10-31", 9), cost("2026-11-01", 1.5), cost("2026-11-14", 2)],
		};
		expect(monthSpend(capacity, NOW)).toBe(3.5);
	});
});
