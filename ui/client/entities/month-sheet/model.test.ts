import { describe, expect, it } from "vitest";
import { dayOffText, hoursCell, minuteIn, signedHours } from "./model";

describe("a printed month's cells", () => {
	it("reads the clock in the sheet's timezone, across a change of hour", () => {
		expect(minuteIn("Europe/Zurich", "2026-03-28T07:30:00Z")).toBe("08:30");
		expect(minuteIn("Europe/Zurich", "2026-03-30T07:30:00Z")).toBe("09:30");
		expect(minuteIn("Europe/Zurich", "2026-03-30T22:00:00Z")).toBe("00:00");
	});

	it("tells nothing owed from no expectation, and never signs a zero", () => {
		expect([hoursCell(0), hoursCell(-0), hoursCell(null)]).toEqual(["0.00", "0.00", ""]);
		expect([signedHours(-0.001), signedHours(3.5), signedHours(-3.5), signedHours(null)]).toEqual([
			"0.00",
			"+3.50",
			"−3.50",
			"",
		]);
	});

	it("names a holiday before a day off booked on it, and half of one as half", () => {
		expect(dayOffText({ holiday: "Christmas Day", absence: "vacation", half_day: false })).toBe(
			"Christmas Day",
		);
		expect(dayOffText({ holiday: null, absence: "vacation", half_day: true })).toBe(
			"half day, vacation",
		);
		expect(dayOffText({ holiday: null, absence: "other", half_day: false })).toBe("day off");
	});
});
