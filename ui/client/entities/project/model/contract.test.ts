import { describe, expect, it } from "vitest";
import {
	balanceTone,
	countingProject,
	describeBalance,
	describeTerm,
	formatSignedHours,
	fromPercent,
	isTimeBasedOn,
	termHoursPerDay,
	termHoursPerWeek,
	termOn,
	toPercent,
	workSince,
} from "./contract";
import type { Contract, ContractTerm, ProjectOrganisation } from "./types";

describe("term arithmetic", () => {
	it("owes percentage × basis a week, and a fifth of that a day", () => {
		const term: ContractTerm = {
			effectiveFrom: "2026-01-05",
			scheduleType: "part_time",
			fullTimeHours: 42,
			percentage: 0.8,
		};
		expect(termHoursPerWeek(term)).toBe(33.6);
		expect(termHoursPerDay(term)).toBe(6.72);
		expect(describeTerm(term)).toBe("Part time · 80% of 42 h · 33.6 h/week");
	});

	it("takes a custom term's hours as stated and an objective term's as none", () => {
		expect(
			termHoursPerWeek({ effectiveFrom: "2026-01-05", scheduleType: "custom", weeklyHours: 32 }),
		).toBe(32);
		expect(termHoursPerWeek({ effectiveFrom: "2026-01-05", scheduleType: "objective" })).toBeNull();
		expect(termHoursPerDay({ effectiveFrom: "2026-01-05", scheduleType: "objective" })).toBeNull();
	});

	it("round-trips a percent through the fraction the API stores", () => {
		expect(fromPercent(80)).toBe(0.8);
		expect(toPercent(0.8)).toBe(80);
		// 33.33% is not a clean binary fraction either way.
		expect(toPercent(fromPercent(33.33))).toBe(33.33);
		expect(toPercent(1)).toBe(100);
	});
});

describe("termOn", () => {
	const contract: Contract = {
		terms: [
			{ effectiveFrom: "2026-01-05", scheduleType: "full_time", fullTimeHours: 40, percentage: 1 },
			{
				effectiveFrom: "2026-04-01",
				scheduleType: "part_time",
				fullTimeHours: 40,
				percentage: 0.8,
			},
		],
		openingBalanceHours: 0,
		companyHolidays: [],
		holidaysNotGiven: [],
	};

	it("picks the latest term starting on or before the day", () => {
		expect(termOn(contract, "2026-03-31")?.percentage).toBe(1);
		// A change on a Wednesday applies from that Wednesday.
		expect(termOn(contract, "2026-04-01")?.percentage).toBe(0.8);
		expect(termOn(contract, "2026-12-31")?.percentage).toBe(0.8);
	});

	it("finds nothing before the first term", () => {
		expect(termOn(contract, "2026-01-04")).toBeUndefined();
	});

	it("does not depend on the terms being in order", () => {
		const reversed: Contract = { ...contract, terms: [...contract.terms].reverse() };
		expect(termOn(reversed, "2026-02-01")?.percentage).toBe(1);
	});
});

describe("isTimeBasedOn", () => {
	it("follows the term in force, the first to come before it, and nothing without a contract", () => {
		const contract: Contract = {
			terms: [
				{
					effectiveFrom: "2026-01-05",
					scheduleType: "full_time",
					fullTimeHours: 40,
					percentage: 1,
				},
				{ effectiveFrom: "2026-04-01", scheduleType: "objective" },
			],
			openingBalanceHours: 0,
			companyHolidays: [],
			holidaysNotGiven: [],
		};
		expect(isTimeBasedOn(contract, "2026-01-04")).toBe(true);
		expect(isTimeBasedOn(contract, "2026-02-01")).toBe(true);
		expect(isTimeBasedOn(contract, "2026-04-01")).toBe(false);
		expect(isTimeBasedOn(undefined, "2026-02-01")).toBe(false);
	});
});

describe("workSince", () => {
	const organisation: ProjectOrganisation = {
		id: "o1",
		name: "Acme",
		sharedFrom: "2026-12-10T09:00:00Z",
		contractManaged: false,
	};
	const sinceIn = (project: Parameters<typeof workSince>[0], beats: ReturnType<typeof beat>[]) =>
		workSince(project, beats, "Europe/Zurich");
	const beat = (
		start: string,
		over: Partial<{ project_id: string; organisation_id: string | null; end: string | null }> = {},
	) => ({
		project_id: "p1",
		organisation_id: "o1",
		start,
		end: start,
		...over,
	});

	it("goes back from the assignment to the member's first finished session on the project", () => {
		const project = { id: "p1", organisation };
		expect(sinceIn(project, [])).toBe("2026-12-10");
		expect(sinceIn(project, [beat("2026-12-20T09:00:00Z")])).toBe("2026-12-10");
		expect(
			sinceIn(project, [
				beat("2026-12-02T09:00:00Z"),
				beat("2026-11-25T09:00:00Z"),
				beat("2026-10-01T09:00:00Z", { project_id: "p2" }),
				beat("2026-09-01T09:00:00Z", { end: null }),
			]),
		).toBe("2026-11-25");
	});

	it("never reaches a day kept back on a connected project, with a contract or without", () => {
		const connected = {
			...organisation,
			sharedFrom: "2026-08-01T09:00:00Z",
			privateBefore: "2026-11-15",
		};
		const older = [beat("2026-08-03T09:00:00Z", { organisation_id: null })];
		expect(sinceIn({ id: "p1", organisation: connected }, older)).toBe("2026-11-15");
		const contract: Contract = {
			terms: [{ effectiveFrom: "2026-01-05", scheduleType: "objective" }],
			openingBalanceHours: 0,
			companyHolidays: [],
			holidaysNotGiven: [],
		};
		expect(sinceIn({ id: "p1", organisation: connected, contract }, older)).toBe("2026-11-15");
		expect(sinceIn({ id: "p1", organisation, contract }, older)).toBe("2026-01-05");
	});

	it("goes back past a day kept back to where the contract counts the other projects' hours", () => {
		const connected = { ...organisation, privateBefore: "2026-11-15" };
		const contract: Contract = {
			terms: [{ effectiveFrom: "2026-01-05", scheduleType: "custom", weeklyHours: 40 }],
			openingBalanceHours: 0,
			companyHolidays: [],
			holidaysNotGiven: [],
		};
		const since = (reach: ProjectOrganisation["reach"]) =>
			sinceIn({ id: "p1", organisation: { ...connected, reach }, contract }, []);
		expect(since({})).toBe("2026-01-05");
		expect(since({ fromDay: "2026-09-01" })).toBe("2026-09-01");
		expect(since({ fromDay: "2026-12-01" })).toBe("2026-11-15");
	});

	it("goes back to what the organisation reads from before a merge's day or the contract's", () => {
		const stamped = [beat("2026-10-05T09:00:00Z")];
		const merged = { ...organisation, privateBefore: "2026-12-10" };
		expect(sinceIn({ id: "p1", organisation: merged }, stamped)).toBe("2026-10-05");
		const contract: Contract = {
			terms: [{ effectiveFrom: "2026-12-14", scheduleType: "objective" }],
			openingBalanceHours: 0,
			companyHolidays: [],
			holidaysNotGiven: [],
		};
		expect(sinceIn({ id: "p1", organisation, contract }, stamped)).toBe("2026-10-05");
	});

	it("reads the days in the organisation's timezone, whose months they are", () => {
		const project = { id: "p1", organisation };
		const turn = [beat("2026-11-30T23:30:00Z")];
		expect(workSince(project, turn, "Europe/Zurich")).toBe("2026-12-01");
		expect(workSince(project, turn, "America/New_York")).toBe("2026-11-30");
	});
});

describe("countingProject", () => {
	const contract = (effectiveFrom: string, endedOn?: string): Contract => ({
		terms: [{ effectiveFrom, scheduleType: "custom", weeklyHours: 40 }],
		openingBalanceHours: 0,
		companyHolidays: [],
		holidaysNotGiven: [],
		endedOn,
	});
	const of = (id: string): ProjectOrganisation => ({
		id,
		name: "Acme",
		sharedFrom: "2026-01-01T00:00:00Z",
		contractManaged: true,
	});
	const office = {
		id: "office",
		organisation: { ...of("o1"), reach: { fromDay: "2026-11-02" } },
		contract: contract("2026-01-05", "2026-12-24"),
	};
	const on = (day: string, own?: Contract, org = "o1") =>
		countingProject({ id: "team", organisation: of(org), contract: own }, [office], day)?.id;

	it("is the contract that counts all projects, from its day to its last", () => {
		expect(["2026-11-01", "2026-11-02", "2026-12-24", "2026-12-25"].map((d) => on(d))).toEqual([
			undefined,
			"office",
			"office",
			undefined,
		]);
		expect(on("2026-11-02", undefined, "o2")).toBeUndefined();
	});

	it("is none on the days the project's own contract covers, and it is before and after", () => {
		const own = contract("2026-11-23", "2026-12-20");
		expect(["2026-11-22", "2026-11-23", "2026-12-20", "2026-12-21"].map((d) => on(d, own))).toEqual(
			["office", undefined, undefined, "office"],
		);
	});

	it("is of two the one that began to last, wherever it is in the list", () => {
		const project = { id: "team", organisation: of("o1") };
		const older = {
			id: "yard",
			organisation: { ...of("o1"), reach: {} },
			contract: contract("2026-01-05"),
		};
		for (const both of [
			[older, office],
			[office, older],
		]) {
			expect(countingProject(project, both, "2026-11-01")?.id).toBe("yard");
			expect(countingProject(project, both, "2026-11-02")?.id).toBe("office");
		}
	});

	it("is none under a term without weekly hours", () => {
		const objective = contract("2026-01-05");
		objective.terms = [{ effectiveFrom: "2026-01-05", scheduleType: "objective" }];
		const project = { id: "team", organisation: of("o1") };
		expect(
			countingProject(project, [{ ...office, contract: objective }], "2026-12-01"),
		).toBeUndefined();
	});
});

describe("balance wording", () => {
	it("says the sign in words on both surfaces, and judges it at the decimal shown", () => {
		expect([balanceTone(4.5), describeBalance(4.5), formatSignedHours(4.5)]).toEqual([
			"over",
			"+4.5 h over",
			"+4.5 h",
		]);
		expect([balanceTone(-2), describeBalance(-2), formatSignedHours(-2)]).toEqual([
			"owed",
			"−2.0 h owed",
			"−2.0 h",
		]);
		// −0.04 h rounds to the 0.0 shown, so it is even — never "−0.0 h owed".
		for (const hours of [-0.04, 0, 0.04]) {
			expect([balanceTone(hours), describeBalance(hours), formatSignedHours(hours)]).toEqual([
				"even",
				"even",
				"even",
			]);
		}
	});
});
