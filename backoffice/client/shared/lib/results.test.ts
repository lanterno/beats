import { describe, expect, it } from "vitest";
import type { GrowthReport, SignupGroup } from "@/shared/api/schema";
import { cameBack, forClaude, groupSentence, heardAllTold, leftOut, weekOf } from "./results";

const group = (over: Partial<SignupGroup> = {}): SignupGroup => ({
	since: "2026-12-07",
	until: "2026-12-13",
	people: 64,
	logged: 41,
	second_day: { people: 29, closes: "2026-12-20" },
	second_week: { people: null, closes: "2026-12-27" },
	fifth_week: { people: null, closes: "2027-01-17" },
	...over,
});

const report = (over: Partial<GrowthReport> = {}): GrowthReport => ({
	own_left_out: 2,
	members_left_out: 8,
	everybody: { people: 80, regulars: 3 },
	since: null,
	since_then: null,
	groups: [group()],
	waiting: 0,
	waiting_since: null,
	day_jobs: null,
	freelancers: null,
	apps: [],
	...over,
});

describe("results", () => {
	it("says how many of how many, and of a window still open the day it is known", () => {
		expect(cameBack(group().second_day, 64)).toBe("29 of 64");
		expect(cameBack({ people: 0, closes: "2026-12-20" }, 64)).toBe("0 of 64");
		expect(cameBack(group().second_week, 64)).toBe("from 2026-12-27");
	});

	it("names one week by its Monday and joined weeks by both ends", () => {
		expect(weekOf(group())).toBe("the week of 2026-12-07");
		expect(weekOf(group({ since: "2026-11-23" }))).toBe("2026-11-23 to 2026-12-13");
	});

	it("speaks of the newest group whose first week is over", () => {
		const young = group({ people: 9, second_day: { people: null, closes: "2026-12-27" } });
		expect(groupSentence([young, group()])).toBe(
			"Of the 64 who signed up in the week of 2026-12-07, 29 came back on a second day.",
		);
		expect(groupSentence([young])).toBeNull();
	});

	it("adds up a place over the weeks before it holds it against five", () => {
		const told = heardAllTold([
			{ week: "2026-12-14", place: "friend", people: 3 },
			{ week: "2026-12-07", place: "friend", people: 2 },
			{ week: "2026-12-07", place: "github", people: 4 },
		]);
		expect(told).toEqual({ places: [{ place: "a friend", people: 5 }], others: 4 });
	});

	it("never says that the owner's accounts are left out when none is set", () => {
		expect(leftOut({ own_left_out: 0, members_left_out: 0 })).toMatch(/yours are counted/);
		expect(leftOut({ own_left_out: 0, members_left_out: 1 })).toMatch(/one person who is or was/);
	});

	it("copies no count of people under five but the regulars'", () => {
		const text = forClaude({
			report: report({ since: "2026-12-20", since_then: { people: 4, regulars: null } }),
			heard: [{ week: "2026-12-14", place: "github", people: 3 }],
			presses: [],
			weeks: [
				{ period: "2026-12-07", hours: 12, sessions: 9, accounts: 4 },
				{ period: "2026-12-14", hours: 80, sessions: 40, accounts: 11 },
			],
			today: "2026-12-22",
		});
		expect(text).toContain("3 of 80");
		expect(text).toContain("4 came, too few to say");
		expect(text).toContain("week of 2026-12-14: 80 h by 11 people");
		expect(text).not.toContain("by 4 people");
		expect(text).not.toContain("GitHub");
	});
});
