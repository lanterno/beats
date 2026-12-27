import { describe, expect, it } from "vitest";
import { minutesOf, openingTimes, overMidnight, readTimes, withEnd, withStart } from "./logTimes";

/** Sunday morning, 27 December 2026, local time. */
const NOW = new Date(2026, 11, 27, 8, 30, 20);
const now = NOW.getTime();
const today = openingTimes(undefined, NOW);

describe("openingTimes", () => {
	it("is the hour up to now, or a working day on a day that is over", () => {
		expect(today).toMatchObject({ start: "2026-12-27T07:30", end: "2026-12-27T08:30" });
		expect(openingTimes("2026-12-24", NOW)).toMatchObject({
			start: "2026-12-24T09:00",
			end: "2026-12-24T17:00",
		});
	});

	it("stays on today just after midnight when today was chosen", () => {
		const early = new Date(2026, 11, 27, 0, 20);
		expect(openingTimes("2026-12-27", early).start).toBe("2026-12-27T00:00");
		expect(openingTimes(undefined, early).start).toBe("2026-12-26T23:20");
	});
});

describe("the end follows the start", () => {
	it("by whole days when the day changes, and not when the time does", () => {
		expect(withStart(today, "2026-12-24T07:30").end).toBe("2026-12-24T08:30");
		expect(withStart(today, "2026-12-27T06:00").end).toBe("2026-12-27T08:30");
	});

	it("keeps a night one night", () => {
		const night = openingTimes(undefined, new Date(2026, 11, 27, 0, 20));
		expect(withStart(night, "2026-12-21T23:20").end).toBe("2026-12-22T00:20");
	});

	it("through a start that is half typed, and a year typed a digit at a time", () => {
		const typed = [
			"",
			"0002-12-24T07:30",
			"0020-12-24T07:30",
			"0202-12-24T07:30",
			"2026-12-24T07:30",
		];
		const after = typed.reduce(withStart, today);
		expect(after.end).toBe("2026-12-24T08:30");
	});

	it("until the person has changed the end themselves", () => {
		const theirs = withEnd(today, "2026-12-27T08:00");
		expect(withStart(theirs, "2026-12-24T07:30").end).toBe("2026-12-27T08:00");
	});
});

describe("readTimes", () => {
	const read = (start: string, end: string) =>
		readTimes(withEnd(withStart(today, start), end), now);

	it.each([
		["2026-12-27T07:00", "2026-12-27T08:00", "fine"],
		["2026-12-27T07:00", "2026-12-27T17:00", "end-to-come"],
		["2026-12-27T21:45", "2026-12-28T06:15", "start-to-come"],
		["2026-12-27T07:00", "2026-12-27T07:00", "backwards"],
		["", "2026-12-27T07:00", "incomplete"],
	])("%s to %s is %s", (start, end, state) => {
		expect(read(start, end)).toBe(state);
	});
});

describe("overMidnight", () => {
	const night = (start: string, end: string) =>
		overMidnight(withEnd(withStart(today, start), end), NOW);

	it("moves the start back a day for a night logged on the day it ended", () => {
		const offer = night("2026-12-27T21:45", "2026-12-27T06:15");
		expect(offer).toMatchObject({ field: "Start", at: "Sat Dec 26, 21:45" });
		expect(offer?.times).toMatchObject({ start: "2026-12-26T21:45", end: "2026-12-27T06:15" });
		expect(offer && minutesOf(offer.times)).toBe(8.5 * 60);
	});

	it("moves the end on instead when the start is on a day that is over", () => {
		expect(night("2026-12-25T21:45", "2026-12-25T06:15")).toMatchObject({
			field: "End",
			at: "Sat Dec 26, 06:15",
		});
	});

	it("offers nothing where that is no night: a day or more, or times that are in order", () => {
		expect(night("2026-12-27T07:00", "2026-12-27T07:00")).toBeNull();
		expect(night("2026-12-27T07:00", "2026-12-25T09:00")).toBeNull();
		expect(night("2026-12-26T21:45", "2026-12-27T06:15")).toBeNull();
	});
});
