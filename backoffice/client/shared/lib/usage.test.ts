import { describe, expect, it } from "vitest";
import type { AccountRow, HoursBucket } from "@/shared/api/schema";
import {
	bucketDays,
	everyBucket,
	everyoneNote,
	hoursHeadline,
	hoursOf,
	hoursSentence,
	loggedLastWeek,
	pageOf,
	peopleHeadline,
	SPANS,
	showing,
	sortRows,
} from "./usage";

describe("bucketDays", () => {
	it("walks days, Mondays and firsts from the API's first bucket", () => {
		expect(bucketDays("2026-11-14", "day", 3)).toEqual(["2026-11-14", "2026-11-15", "2026-11-16"]);
		expect(bucketDays("2026-12-28", "week", 2)).toEqual(["2026-12-28", "2027-01-04"]);
		expect(bucketDays("2025-11-01", "month", 3)).toEqual([
			"2025-11-01",
			"2025-12-01",
			"2026-01-01",
		]);
	});
});

describe("everyBucket", () => {
	it("fills the quiet buckets with nothing and keeps the API's figures", () => {
		const drawn = everyBucket(
			[{ period: "2026-11-16", hours: 2.5, sessions: 3, accounts: 2 }],
			"2026-11-14",
			"day",
			3,
		);
		expect(drawn).toEqual([
			{ day: "2026-11-14", value: 0, sessions: 0, accounts: 0 },
			{ day: "2026-11-15", value: 0, sessions: 0, accounts: 0 },
			{ day: "2026-11-16", value: 2.5, sessions: 3, accounts: 2 },
		]);
	});
});

describe("hoursOf", () => {
	it("reads with a thousands separator and no trailing decimals", () => {
		expect(hoursOf(0)).toBe("0 h");
		expect(hoursOf(0.25)).toBe("0.25 h");
		expect(hoursOf(1234.5)).toBe("1,234.5 h");
		expect(hoursOf(2.004)).toBe("2 h");
	});
});

describe("the sentences", () => {
	it("say what was logged and when the most was, per unit", () => {
		const drawn = everyBucket(
			[
				{ period: "2026-11-02", hours: 4, sessions: 1, accounts: 1 },
				{ period: "2026-11-09", hours: 6, sessions: 2, accounts: 1 },
			],
			"2026-11-02",
			"week",
			2,
		);
		expect(hoursSentence(drawn, "week")).toBe(
			"10 h logged over the last 2 weeks. The busiest week was in the one starting 2026-11-09, with 6 h.",
		);
		expect(hoursSentence(everyBucket([], "2026-11-16", "day", 1), "day")).toBe(
			"Nothing was logged in the last 1 day.",
		);
	});

	it("open on the totals", () => {
		const logged = (hours_last_30d: number, accounts_last_30d: number, total_hours = 9000) =>
			hoursHeadline({ hours_last_30d, accounts_last_30d, total_hours });
		expect(logged(0, 0, 0)).toBe("No hours have been logged yet.");
		// Hours once, and none lately: not the hours of all time by nobody.
		expect(logged(0, 0)).toBe("Nobody logged any hours in the last 30 days.");
		// An erased member's, which an organisation keeps and nobody logged.
		expect(logged(8, 0)).toBe("8 hours in the last 30 days.");
		expect(logged(3691.62, 111)).toBe("3,692 hours in the last 30 days, by 111 people.");
		expect(logged(12.46, 1)).toBe("12.5 hours in the last 30 days, by 1 person.");
		expect(logged(1, 1)).toBe("1 hour in the last 30 days, by 1 person.");
		expect(logged(0.04, 1)).toBe("Less than an hour in the last 30 days, by 1 person.");
	});

	it("say who has an account, and who used it last week once that is known", () => {
		expect(peopleHeadline(0, 0)).toBe("Nobody has an account yet.");
		expect(peopleHeadline(164, undefined)).toBe("164 people have an account.");
		expect(peopleHeadline(164, 75)).toBe("164 people have an account. 75 logged time last week.");
		expect(peopleHeadline(1, 0)).toBe("1 person has an account. Nobody logged time last week.");
	});
});

describe("loggedLastWeek", () => {
	// Two weeks asked for, so the first is last week, whole.
	const report = (buckets: HoursBucket[]) => ({ since: "2026-12-14", buckets });
	const week = (period: string, accounts: number) => ({ period, accounts, hours: 1, sessions: 1 });

	it("is last week's people, and not this week's so far", () => {
		expect(loggedLastWeek(report([week("2026-12-14", 75), week("2026-12-21", 9)]))).toBe(75);
	});

	it("is nobody when only this week has any, and unknown until read", () => {
		expect(loggedLastWeek(report([week("2026-12-21", 9)]))).toBe(0);
		expect(loggedLastWeek(undefined)).toBeUndefined();
	});
});

describe("everyoneNote", () => {
	it("says how many are listed, and what is not an account", () => {
		expect(everyoneNote({ total: 164, unfinished: 0, listed: 164 })).toBe(
			"All 164, newest first unless you sort them.",
		);
		expect(everyoneNote({ total: 164, unfinished: 1, listed: 165 })).toBe(
			"All 164, newest first unless you sort them. One sign-up nobody finished is listed too, and is in no count.",
		);
		expect(everyoneNote({ total: 164, unfinished: 12, listed: 176 })).toBe(
			"All 164, newest first unless you sort them. 12 sign-ups nobody finished are listed too, and are in no count.",
		);
		expect(everyoneNote({ total: 2400, unfinished: 12, listed: 2000 })).toBe(
			"The newest 2,000 of 2,412. 12 sign-ups nobody finished are among the 2,412, and are in no count.",
		);
	});
});

describe("SPANS", () => {
	it("opens on the shortest span of each unit", () => {
		for (const spans of Object.values(SPANS)) {
			expect(spans[0]).toBe(Math.min(...spans));
		}
	});
});

const row = (id: string, over: Partial<AccountRow>): AccountRow => ({
	id,
	email: `${id}@example.test`,
	created_at: null,
	last_seen_on: null,
	suspended: false,
	projects: 0,
	sessions: 0,
	finished: true,
	...over,
});

describe("sortRows", () => {
	const rows = [
		row("a", { created_at: "2026-11-10T00:00:00+00:00", last_seen_on: null, projects: 1 }),
		row("b", { created_at: "2026-11-01T00:00:00+00:00", last_seen_on: "2026-11-15", projects: 3 }),
		row("c", { created_at: null, last_seen_on: "2026-11-12", projects: 3, sessions: 9 }),
	];
	it("puts the largest or newest first, never seen and never created last", () => {
		expect(sortRows(rows, "created").map((r) => r.id)).toEqual(["a", "b", "c"]);
		expect(sortRows(rows, "seen").map((r) => r.id)).toEqual(["b", "c", "a"]);
		expect(sortRows(rows, "sessions").map((r) => r.id)).toEqual(["c", "a", "b"]);
	});
	it("keeps the API's order on a tie", () => {
		expect(sortRows(rows, "projects").map((r) => r.id)).toEqual(["b", "c", "a"]);
	});
});

describe("the list of people cut down", () => {
	const person = (id: string, over: Partial<AccountRow> = {}): AccountRow => ({
		id,
		email: `${id}@example.com`,
		created_at: "2026-01-01T00:00:00Z",
		last_seen_on: null,
		suspended: false,
		finished: true,
		projects: 0,
		sessions: 3,
		...over,
	});
	const now = new Date("2026-12-22T12:00:00Z");
	const rows = [
		person("new", { created_at: "2026-12-15T12:00:00Z" }),
		person("older", { created_at: "2026-12-15T11:59:00Z" }),
		person("unused", { sessions: 0 }),
		person("abandoned", { sessions: 0, created_at: "2026-12-22T09:00:00Z", finished: false }),
		person("held", { suspended: true }),
	];
	const ids = (shown: Parameters<typeof showing>[1]) =>
		showing(rows, shown, now).map(({ id }) => id);

	it("counts a sign-up nobody finished as nobody new", () => {
		expect(ids("new")).toEqual(["new"]);
		expect(ids("unused")).toEqual(["unused"]);
		expect(ids("suspended")).toEqual(["held"]);
		expect(ids("all")).toHaveLength(5);
	});

	it("shows the nearest page for a number that is none", () => {
		const many = Array.from({ length: 101 }, (_, i) => i);
		expect(pageOf(many, 3)).toEqual({ page: 3, pages: 3, rows: [100] });
		expect(pageOf(many, 9).page).toBe(3);
		expect(pageOf(many, Number.NaN).page).toBe(1);
		expect(pageOf([], 1)).toEqual({ page: 1, pages: 1, rows: [] });
	});
});
