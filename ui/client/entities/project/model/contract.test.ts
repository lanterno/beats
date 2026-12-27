import { describe, expect, it } from "vitest";
import {
	balanceTone,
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
		expect(workSince(project, [])).toBe("2026-12-10");
		expect(workSince(project, [beat("2026-12-20T09:00:00Z")])).toBe("2026-12-10");
		expect(
			workSince(project, [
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
		expect(workSince({ id: "p1", organisation: connected }, older)).toBe("2026-11-15");
		const contract: Contract = {
			terms: [{ effectiveFrom: "2026-01-05", scheduleType: "objective" }],
			openingBalanceHours: 0,
			companyHolidays: [],
			holidaysNotGiven: [],
		};
		expect(workSince({ id: "p1", organisation: connected, contract }, older)).toBe("2026-11-15");
		expect(workSince({ id: "p1", organisation, contract }, older)).toBe("2026-01-05");
	});

	it("goes back to what the organisation reads from before a merge's day or the contract's", () => {
		const stamped = [beat("2026-10-05T09:00:00Z")];
		const merged = { ...organisation, privateBefore: "2026-12-10" };
		expect(workSince({ id: "p1", organisation: merged }, stamped)).toBe("2026-10-05");
		const contract: Contract = {
			terms: [{ effectiveFrom: "2026-12-14", scheduleType: "objective" }],
			openingBalanceHours: 0,
			companyHolidays: [],
			holidaysNotGiven: [],
		};
		expect(workSince({ id: "p1", organisation, contract }, stamped)).toBe("2026-10-05");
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
