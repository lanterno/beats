import { describe, expect, it } from "vitest";
import { jobsHeadline as headline, inState } from "./Jobs";

const NOW = new Date("2026-12-22T12:00:00Z");
const job = (state: string, over = {}) => ({ state, run_after: "2026-12-28T12:00:00Z", ...over });
const jobsHeadline = (rows: Array<Record<string, unknown>>) => headline(rows, NOW);

describe("inState", () => {
	it("keeps everything for all", () => {
		expect(inState([job("queued"), job("done")], "all")).toHaveLength(2);
	});

	it("keeps one state", () => {
		expect(inState([job("queued"), job("done"), job("queued")], "queued")).toHaveLength(2);
	});

	// A document written before a state existed, or by a hand in mongosh.
	it("drops a row whose state is missing or not a string", () => {
		expect(inState([{}, { state: 3 }, job("failed")], "failed")).toHaveLength(1);
	});
});

describe("jobsHeadline", () => {
	it("says so when there is nothing to do", () => {
		expect(jobsHeadline([])).toBe("Nothing is waiting, and nothing has failed.");
		expect(jobsHeadline([job("done"), job("cancelled")])).toBe(
			"Nothing is waiting, and nothing has failed.",
		);
	});

	it("counts one of each in the singular", () => {
		expect(jobsHeadline([job("failed"), job("queued")])).toBe(
			"One job has failed and needs you. One is waiting out a window.",
		);
	});

	it("counts more than one in the plural", () => {
		expect(jobsHeadline([job("failed"), job("failed"), job("queued"), job("queued")])).toBe(
			"2 jobs have failed and need you. 2 are waiting out a window.",
		);
	});

	it("leaves out the half that is empty", () => {
		expect(jobsHeadline([job("failed")])).toBe("One job has failed and needs you.");
		expect(jobsHeadline([job("queued"), job("queued")])).toBe("2 jobs are waiting out a window.");
	});

	it("lets a failure rest that was dealt with since", () => {
		const settled = job("failed", { needs_somebody: false });
		expect(jobsHeadline([settled])).toBe(
			"Nothing is waiting, and what failed has been dealt with.",
		);
		expect(jobsHeadline([settled, job("failed", { needs_somebody: true })])).toBe(
			"One job has failed and needs you.",
		);
	});

	it("does not call a job past its time waiting", () => {
		const late = job("queued", { run_after: "2026-12-19T12:00:00Z" });
		expect(jobsHeadline([late])).toBe("One job is past its time and not done.");
		expect(jobsHeadline([late, job("queued")])).toBe(
			"One job is past its time and not done. One is waiting out a window.",
		);
	});

	// A running job is neither: it is not waiting, and it has not failed. But for
	// one whose run died, which the queue sends here as late.
	it("counts a running job as neither, unless its run died", () => {
		const running = job("running", { needs_somebody: false });
		expect(jobsHeadline([running])).toBe("Nothing is waiting, and nothing has failed.");
		const died = job("running", { needs_somebody: true });
		expect(jobsHeadline([running, died])).toBe("One job is past its time and not done.");
	});
});
