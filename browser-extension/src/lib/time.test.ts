import { describe, expect, it } from "vitest";
import { badge, clock, dayOf, duration, parseInstant, startOfDay, weekOf } from "./time.ts";

// The suite runs in Europe/Berlin (vitest.config.ts).
const at = (local: string) => new Date(local).getTime();

describe("days and weeks", () => {
	it("puts an instant on its local day, not its UTC one", () => {
		expect(dayOf(Date.parse("2026-06-30T22:30:00Z"))).toBe("2026-07-01");
	});

	it("starts the week on Monday, on a Sunday too", () => {
		const week = weekOf(at("2026-12-27T23:59"));
		expect(week).toHaveLength(7);
		expect(week[0]).toBe("2026-12-21");
		expect(week[6]).toBe("2026-12-27");
	});

	it("crosses the new year", () => {
		expect(weekOf(at("2027-01-01T10:00"))[0]).toBe("2026-12-28");
	});

	it("has seven different days in the weeks the clocks change", () => {
		expect(new Set(weekOf(at("2026-03-29T12:00"))).size).toBe(7);
		expect(new Set(weekOf(at("2026-10-25T00:30"))).size).toBe(7);
	});

	it("ends a 25-hour day at midnight", () => {
		const day = at("2026-10-25T12:00");
		expect(startOfDay(day, 1) - startOfDay(day)).toBe(25 * 3_600_000);
	});
});

describe("durations", () => {
	it("counts the clock past a day", () => {
		expect(clock(0)).toBe("0:00:00");
		expect(clock(3_909_999)).toBe("1:05:09");
		expect(clock(26 * 3_600_000)).toBe("26:00:00");
	});

	it("never counts below zero when the clock was set back", () => {
		expect(clock(-5000)).toBe("0:00:00");
		expect(badge(-5000)).toBe("0m");
	});

	it("rounds the total before splitting it", () => {
		expect(duration(59.6)).toBe("1h");
		expect(duration(125)).toBe("2h 5m");
	});

	it("fits a badge's four characters", () => {
		expect(badge(59 * 60_000)).toBe("59m");
		expect(badge(65 * 60_000)).toBe("1:05");
		expect(badge(11.5 * 3_600_000)).toBe("11h");
		expect(badge(130 * 3_600_000).length).toBeLessThanOrEqual(4);
	});
});

it("reads an instant with no zone as UTC", () => {
	const utc = Date.parse("2026-12-22T08:00:00Z");
	expect(parseInstant("2026-12-22T08:00:00")).toBe(utc);
	expect(parseInstant("2026-12-22T08:00:00+00:00")).toBe(utc);
	expect(parseInstant("2026-12-22T09:00:00+01:00")).toBe(utc);
});
