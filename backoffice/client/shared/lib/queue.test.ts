import { describe, expect, it } from "vitest";
import type { QueueRow } from "@/shared/api/schema";
import { bucketOf, dueLabel, jobName, KINDS, kindOf, worthKnowing, yours } from "./queue";

const NOW = new Date("2026-11-14T12:00:00Z");
const at = (iso: string) => ({ since: "2026-11-01T00:00:00Z", due: iso });

describe("bucketOf", () => {
	it("is overdue the moment the due instant has passed", () => {
		expect(bucketOf(at("2026-11-14T11:59:59Z"), NOW)).toBe("overdue");
		expect(bucketOf(at("2026-11-14T12:00:00Z"), NOW)).toBe("today");
	});

	it("is today up to the next UTC midnight, later from it", () => {
		expect(bucketOf(at("2026-11-14T23:59:59Z"), NOW)).toBe("today");
		expect(bucketOf(at("2026-11-15T00:00:00Z"), NOW)).toBe("later");
	});

	// Nothing says how long an ownerless organisation has been ownerless.
	it("puts a row with no stored date in today, never overdue", () => {
		expect(bucketOf({ since: null, due: "2026-11-14T11:00:00Z" }, NOW)).toBe("today");
	});
});

describe("dueLabel", () => {
	it("counts overdue days, and hours under a day", () => {
		expect(dueLabel(at("2026-11-11T12:00:00Z"), NOW)).toBe("Overdue 3 d");
		expect(dueLabel(at("2026-11-14T10:00:00Z"), NOW)).toBe("Overdue 2 h");
		expect(dueLabel(at("2026-11-14T11:59:30Z"), NOW)).toBe("Overdue 1 h");
	});

	it("counts days left, rounding up", () => {
		expect(dueLabel(at("2026-11-15T06:00:00Z"), NOW)).toBe("1 day left");
		expect(dueLabel(at("2026-11-19T13:00:00Z"), NOW)).toBe("6 days left");
	});
});

describe("whose a row is", () => {
	const row = (kind: QueueRow["kind"]): QueueRow => ({
		kind,
		subject_id: "x",
		since: null,
		due: "2026-11-20T00:00:00Z",
		count: 1,
		organisation: null,
		command: "account.erase",
	});

	it("is the operator's for what only they can settle, and each row is on one list", () => {
		const rows = (Object.keys(KINDS) as Array<QueueRow["kind"]>).map(row);
		expect(yours(rows, NOW).map(({ kind }) => kind)).toEqual([
			"job_failed",
			"erasure_request_open",
			"account_near_coach_cap",
			"coach_near_ceiling",
			"database_near_storage_limit",
		]);
		expect(yours(rows, NOW).length + worthKnowing(rows, NOW).length).toBe(rows.length);
	});
});

describe("a job's row", () => {
	const job = (due: string): QueueRow => ({
		kind: "job_queued",
		subject_id: "507f1f77bcf86cd799439011",
		since: due,
		due,
		count: 1,
		organisation: null,
		command: "account.erase",
	});

	// The runner takes what is due every 15 minutes.
	it("is in its window until two ticks past its time, and then needs somebody", () => {
		const next = job("2026-11-14T11:31:00Z");
		expect(kindOf(next, NOW).title(next)).toBe(
			"The erasure of an account is waiting out its window",
		);
		expect([bucketOf(next, NOW), yours([next], NOW), worthKnowing([next], NOW)]).toEqual([
			"today",
			[],
			[next],
		]);
		const late = job("2026-11-14T11:29:00Z");
		expect(kindOf(late, NOW).title(late)).toBe(
			"The erasure of an account was to run at 2026-11-14 11:29 UTC and is not done",
		);
		expect([bucketOf(late, NOW), yours([late], NOW), worthKnowing([late], NOW)]).toEqual([
			"overdue",
			[late],
			[],
		]);
	});
});

describe("a control's row", () => {
	const control = (kind: QueueRow["kind"], subject_id: string, count = 1): QueueRow => ({
		kind,
		subject_id,
		since: "2026-11-14T23:00:00Z",
		due: "2026-11-14T23:00:00Z",
		count,
	});
	const title = (row: QueueRow) => KINDS[row.kind].title(row);

	it("says paused only of a control that pauses", () => {
		expect(title(control("control_paused", "coach"))).toBe("Coach is paused for everyone");
		expect(title(control("control_paused", "signups"))).toBe("Sign-ups are paused for everyone");
	});

	it("says slowed of sign-ups held to a ceiling", () => {
		expect(title(control("control_slowed", "signups"))).toBe("Sign-ups are slowed for everyone");
	});

	it("says a network's slow-down covers that network, not everyone", () => {
		expect(title(control("control_slowed_network", "signups"))).toBe(
			"Sign-ups from one network are slowed",
		);
		expect(title(control("control_slowed_network", "signups", 3))).toBe(
			"Sign-ups from 3 networks are slowed",
		);
	});
});

describe("what a job is called", () => {
	it("names an organisation, and never a person", () => {
		const said = (command: string, organisation: string | null) =>
			jobName({ command, organisation });
		expect(said("organisation.delete", "Acme")).toBe("The deletion of Acme");
		expect(said("retention.purge", "Acme")).toBe("The purge of Acme's old records");
		// Of the whole platform, whose subject is no organisation.
		expect(said("retention.purge", null)).toBe("The purge of old records");
		expect(said("account.erase", null)).toBe("The erasure of an account");
		expect(said("made.up", null)).toBe("A job");
	});
});
