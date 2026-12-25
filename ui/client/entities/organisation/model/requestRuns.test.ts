import { describe, expect, it } from "vitest";
import { requestRuns } from "./requestRuns";
import type { AbsenceRequest } from "./types";

function ask(date: string, over: Partial<AbsenceRequest> = {}): AbsenceRequest {
	return {
		id: `${over.userId ?? "u1"}-${date}`,
		projectId: "p1",
		userId: "u1",
		date,
		type: "vacation",
		halfDay: false,
		status: "pending",
		requestedAt: "2026-11-01T09:00:00Z",
		...over,
	};
}
const days = (requests: AbsenceRequest[]) =>
	requestRuns(requests).map((run) => run.requests.map((r) => r.date));

describe("requestRuns", () => {
	it("joins days across a weekend, whatever order they come in", () => {
		// Thu, Fri, then Mon.
		expect(days([ask("2026-12-14"), ask("2026-12-10"), ask("2026-12-11")])).toEqual([
			["2026-12-10", "2026-12-11", "2026-12-14"],
		]);
	});

	it("never covers a working day nobody asked for", () => {
		expect(days([ask("2026-12-07"), ask("2026-12-09")])).toEqual([["2026-12-07"], ["2026-12-09"]]);
	});

	it("keeps apart two people, two kinds and two answers", () => {
		const runs = days([
			ask("2026-12-07"),
			ask("2026-12-08", { userId: "u2" }),
			ask("2026-12-08", { type: "sick" }),
			ask("2026-12-08", { status: "declined" }),
		]);
		expect(runs).toHaveLength(4);
	});
});
