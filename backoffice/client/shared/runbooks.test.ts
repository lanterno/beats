import { describe, expect, it } from "vitest";
import { KINDS, kindOf } from "./lib/queue";
import { isStale, RUNBOOKS, runbook } from "./runbooks";

describe("isStale", () => {
	it("turns stale six calendar months after the review, not before", () => {
		expect(isStale("2026-05-14", new Date("2026-11-13T23:59:59Z"))).toBe(false);
		expect(isStale("2026-05-14", new Date("2026-11-14T00:00:00Z"))).toBe(true);
	});

	it("treats a date it cannot read as stale", () => {
		expect(isStale("soon", new Date("2026-11-14T00:00:00Z"))).toBe(true);
	});
});

describe("the runbooks", () => {
	// A queue row whose "Read the runbook" link went nowhere would fail in
	// the moment it was needed.
	it("has one for every kind of queue row", () => {
		for (const kind of Object.values(KINDS)) {
			expect(runbook(kind.runbook), kind.runbook).toBeDefined();
		}
	});

	it("tells a job that waits from one past its time", () => {
		const at = "2026-12-22T12:00:00Z";
		const row = {
			kind: "job_queued",
			subject_id: "1",
			since: at,
			due: at,
			count: 1,
			organisation: null,
			command: "account.erase",
		} as const;
		const read = (now: string) => runbook(kindOf(row, new Date(now)).runbook)?.title;
		expect(read("2026-12-22T11:00:00Z")).toBe("A job is waiting out its window");
		expect(read("2026-12-22T13:00:00Z")).toBe("A job is past its time");
	});

	it("has no two with the same id", () => {
		expect(new Set(RUNBOOKS.map((r) => r.id)).size).toBe(RUNBOOKS.length);
	});
});
