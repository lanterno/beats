import { describe, expect, it } from "vitest";
import type { ApiAssistantRequest } from "@/shared/api";
import { toAssistantRequest } from "./mappers";
import { daysOffText, spanText, whereItShows } from "./words";

/** An instant on the person's own clock, whatever the zone the test runs in. */
const at = (day: number, hour: number) => new Date(2026, 11, day, hour).toISOString();

describe("spanText", () => {
	it("names the day of an end past midnight", () => {
		expect(spanText("2026-12-14", at(14, 9), at(14, 11))).toBe("09:00 AM → 11:00 AM");
		expect(spanText("2026-12-14", at(14, 23), at(15, 1))).toBe("11:00 PM → 01:00 AM on Tue Dec 15");
	});

	it("names the day of a start before the day asked for, and runs a timer to now", () => {
		expect(spanText("2026-12-14", at(13, 23), undefined)).toBe("11:00 PM on Sun Dec 13 → now");
	});
});

describe("daysOffText", () => {
	it.each([
		[["2026-12-21"], false, "a day off"],
		[["2026-12-21"], true, "half a day off"],
		[["2026-12-21", "2026-12-22"], false, "2 days off"],
		[["2026-12-21", "2026-12-22"], true, "2 half days off"],
	])("%j, half: %s", (days, halfDay, words) => {
		expect(daysOffText({ days, halfDay })).toBe(words);
	});
});

describe("whereItShows", () => {
	const plan = (weekOf: string) => ({
		kind: "plan" as const,
		projectIds: ["a"],
		weekOf,
		targets: [{ projectId: "a", hours: 10 }],
	});

	it("sends another week's plan to the project, since the plan page is this week's", () => {
		expect(whereItShows(plan("2026-12-14"), "2026-12-14")?.to).toBe("/plan");
		expect(whereItShows(plan("2026-12-21"), "2026-12-14")?.to).toBe("/project/a?week=2026-12-21");
	});
});

describe("toAssistantRequest", () => {
	const daysOff = (end: string, days: string[]): ApiAssistantRequest => ({
		id: "r1",
		assistant: "Claude Code",
		state: "pending",
		written: [],
		expires_at: "2026-12-16T10:00:00Z",
		days_off: {
			project_id: "a",
			start: "2026-12-24",
			end,
			days,
			type: "vacation",
			half_day: false,
		},
	});

	it("knows whether the range holds days that are left out", () => {
		const whole = toAssistantRequest(daysOff("2026-12-25", ["2026-12-24", "2026-12-25"]));
		const overWeekend = toAssistantRequest(daysOff("2026-12-28", ["2026-12-24", "2026-12-28"]));
		expect(whole.change).toMatchObject({ kind: "days-off", someLeftOut: false });
		expect(overWeekend.change).toMatchObject({ kind: "days-off", someLeftOut: true });
	});
});
