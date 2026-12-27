import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
	addIsoDays,
	describeWhen,
	formatDateOnly,
	formatDateShort,
	formatTime,
	getDayName,
	getISOWeek,
	getWeekRange,
	mondayOfIso,
	parseIsoDate,
	parseUtcIso,
	todayIso,
	toIsoDate,
	toLocalDatetimeLocalString,
} from "./date";

describe("date-only round trip (toIsoDate / parseIsoDate / todayIso)", () => {
	it("names the local calendar day, not the UTC one", () => {
		// 23:30 local on the 5th is already the 6th in UTC east of Greenwich
		// (and still the 5th to its west); the local day is the one meant.
		expect(toIsoDate(new Date(2026, 4, 5, 23, 30))).toBe("2026-05-05");
		expect(toIsoDate(new Date(2026, 0, 1, 0, 0))).toBe("2026-01-01");
		expect(todayIso()).toBe(toIsoDate(new Date()));
	});

	it("parses to local noon, so a day's arithmetic clears a DST change", () => {
		// The last Sunday of March is the spring change across Europe.
		const sunday = parseIsoDate("2026-03-29") as Date;
		expect(sunday.getHours()).toBe(12);
		const monday = new Date(sunday);
		monday.setDate(monday.getDate() + 1);
		expect(toIsoDate(monday)).toBe("2026-03-30");
	});

	it("inverts toIsoDate, and refuses anything but 'YYYY-MM-DD'", () => {
		for (const iso of ["2026-01-01", "2026-02-28", "2026-12-31"]) {
			expect(toIsoDate(parseIsoDate(iso) as Date)).toBe(iso);
		}
		expect(parseIsoDate("2026-05-25T10:30:00Z")).toBeNull();
		expect(parseIsoDate("2026/05/25")).toBeNull();
		expect(parseIsoDate("")).toBeNull();
		expect(parseIsoDate(undefined)).toBeNull();
	});
});

describe("parseUtcIso", () => {
	it("parses ISO string with Z suffix", () => {
		const date = parseUtcIso("2026-04-07T10:30:00Z");
		expect(date.getUTCHours()).toBe(10);
		expect(date.getUTCMinutes()).toBe(30);
	});

	it("appends Z to string without timezone", () => {
		const date = parseUtcIso("2026-04-07T10:30:00");
		expect(date.getUTCHours()).toBe(10);
		expect(date.getUTCMinutes()).toBe(30);
	});

	it("preserves explicit timezone offset", () => {
		const date = parseUtcIso("2026-04-07T12:00:00+02:00");
		expect(date.getUTCHours()).toBe(10);
	});

	it("returns invalid date for empty string", () => {
		const date = parseUtcIso("");
		expect(Number.isNaN(date.getTime())).toBe(true);
	});

	it("returns invalid date for non-string input", () => {
		// @ts-expect-error testing invalid input
		const date = parseUtcIso(null);
		expect(Number.isNaN(date.getTime())).toBe(true);
	});

	it("strips fractional seconds when no timezone present", () => {
		const date = parseUtcIso("2026-04-07T10:30:00.123456");
		expect(date.getUTCHours()).toBe(10);
		expect(date.getUTCMinutes()).toBe(30);
	});
});

describe("formatDateOnly", () => {
	it("formats a bare 'YYYY-MM-DD' as the calendar day it names", () => {
		// Locale-tolerant: the exact format depends on Intl, but the day must
		// stay on the named day. Verify the day-of-month + month label appear.
		const out = formatDateOnly("2026-05-25");
		expect(out).toMatch(/\b25\b/);
		expect(out).toMatch(/May/);
		expect(out).toMatch(/2026/);
	});

	it("does NOT shift to the previous day in any timezone (the OverrideManagementPanel bug)", () => {
		// 2026-05-25 must stay May 25 regardless of the runner's local tz —
		// formatDate (the old call) parsed this as UTC midnight and rendered
		// May 24 for any user west of UTC.
		const out = formatDateOnly("2026-05-25");
		expect(out).not.toMatch(/\b24\b/);
	});

	it("returns the configured fallback for null/undefined/empty input", () => {
		expect(formatDateOnly(null)).toBe("—");
		expect(formatDateOnly(undefined)).toBe("—");
		expect(formatDateOnly("")).toBe("—");
		expect(formatDateOnly(null, "n/a")).toBe("n/a");
	});

	it("refuses non 'YYYY-MM-DD' shapes — does not silently format an ISO instant", () => {
		// Full ISO timestamps belong in formatDate, not formatDateOnly.
		expect(formatDateOnly("2026-05-25T10:30:00Z")).toBe("—");
		expect(formatDateOnly("not a date")).toBe("—");
		expect(formatDateOnly("2026/05/25")).toBe("—");
	});

	it("formats December 31 (year-boundary) correctly", () => {
		const out = formatDateOnly("2026-12-31");
		expect(out).toMatch(/\b31\b/);
		expect(out).toMatch(/Dec/);
		expect(out).toMatch(/2026/);
	});
});

describe("toLocalDatetimeLocalString", () => {
	it("formats a date for datetime-local input", () => {
		const date = new Date(2026, 3, 7, 14, 5); // April 7, 2026, 14:05 local
		const result = toLocalDatetimeLocalString(date);
		expect(result).toBe("2026-04-07T14:05");
	});

	it("pads single-digit month, day, hour, minute", () => {
		const date = new Date(2026, 0, 3, 8, 2); // Jan 3, 08:02
		const result = toLocalDatetimeLocalString(date);
		expect(result).toBe("2026-01-03T08:02");
	});

	it("writes the year 2 with four digits, as it is while a year is being typed", () => {
		expect(toLocalDatetimeLocalString(new Date("0002-12-26T21:45"))).toBe("0002-12-26T21:45");
	});
});

describe("getWeekRange", () => {
	it("returns Monday to Sunday for current week", () => {
		const { start, end } = getWeekRange(0);
		expect(start.getDay()).toBe(1); // Monday
		expect(end.getDay()).toBe(0); // Sunday
	});

	it("start is at midnight", () => {
		const { start } = getWeekRange(0);
		expect(start.getHours()).toBe(0);
		expect(start.getMinutes()).toBe(0);
		expect(start.getSeconds()).toBe(0);
	});

	it("end is at 23:59:59", () => {
		const { end } = getWeekRange(0);
		expect(end.getHours()).toBe(23);
		expect(end.getMinutes()).toBe(59);
		expect(end.getSeconds()).toBe(59);
	});

	it("previous week ends before current week starts", () => {
		const prev = getWeekRange(-1);
		const curr = getWeekRange(0);
		expect(prev.end.getTime()).toBeLessThan(curr.start.getTime());
	});

	it("span is exactly 7 days", () => {
		const { start, end } = getWeekRange(0);
		const days = (end.getTime() - start.getTime()) / (1000 * 60 * 60 * 24);
		expect(days).toBeCloseTo(7, 0);
	});
});

describe("getDayName", () => {
	it("returns short day name", () => {
		const monday = new Date(2026, 3, 6); // April 6 2026 = Monday
		expect(getDayName(monday)).toBe("Mon");
	});

	it("returns long day name", () => {
		const monday = new Date(2026, 3, 6);
		expect(getDayName(monday, "long")).toBe("Monday");
	});
});

describe("formatDateShort", () => {
	it("formats as short month and day", () => {
		const date = new Date(2026, 11, 25); // Dec 25
		expect(formatDateShort(date)).toBe("Dec 25");
	});
});

describe("getISOWeek", () => {
	it("returns correct ISO week number", () => {
		// Jan 1 2026 is a Thursday → ISO week 1
		const jan1 = new Date(2026, 0, 1);
		expect(getISOWeek(jan1)).toBe(1);
	});

	it("handles Dec 31 which may be week 1 of next year", () => {
		// Dec 31 2026 is a Thursday → still week 53 or week 1 of 2027
		const dec31 = new Date(2026, 11, 31);
		const week = getISOWeek(dec31);
		expect(week).toBeGreaterThanOrEqual(1);
		expect(week).toBeLessThanOrEqual(53);
	});

	it("returns week 15 for April 7 2026", () => {
		// April 7 2026 is a Tuesday
		const date = new Date(2026, 3, 7);
		expect(getISOWeek(date)).toBe(15);
	});
});

describe("addIsoDays and mondayOfIso", () => {
	it("moves by calendar days across a month end and a DST change", () => {
		expect(addIsoDays("2026-08-31", 6)).toBe("2026-09-06");
		expect(addIsoDays("2026-01-05", -7)).toBe("2025-12-29");
		// Europe's clocks go forward on Sun Mar 29, 2026; the day after Saturday is still Sunday.
		expect(addIsoDays("2026-03-28", 1)).toBe("2026-03-29");
		expect(addIsoDays("2026-03-29", 1)).toBe("2026-03-30");
	});

	it("finds the Monday of any day's ISO week, Sunday included", () => {
		expect(mondayOfIso("2026-09-10")).toBe("2026-09-07");
		expect(mondayOfIso("2026-09-13")).toBe("2026-09-07");
		expect(mondayOfIso("2026-09-07")).toBe("2026-09-07");
	});
});

describe("formatTime", () => {
	it.each([
		[0, "00:05"],
		[12, "12:05"],
		[21, "21:05"],
	])("writes %i o'clock on the 24 h clock", (hour, text) => {
		expect(formatTime(new Date(2026, 11, 15, hour, 5).toISOString())).toBe(text);
	});
});

describe("describeWhen", () => {
	beforeEach(() => {
		vi.useFakeTimers();
		// Local time: the days are the person's own.
		vi.setSystemTime(new Date(2026, 11, 15, 0, 30));
	});
	afterEach(() => {
		vi.useRealTimers();
	});

	const at = (...when: [number, number, number, number, number]) => new Date(...when).toISOString();

	it.each([
		["today", at(2026, 11, 15, 0, 5)],
		["yesterday", at(2026, 11, 14, 23, 55)],
		["yesterday", at(2026, 11, 14, 0, 0)],
	])("says %s by the local calendar", (day, when) => {
		expect(describeWhen(when)).toBe(`${day} at ${formatTime(when)}`);
	});

	it("dates anything older", () => {
		expect(describeWhen(at(2026, 11, 13, 23, 59))).toMatch(/13.*2026 at /);
	});
});
