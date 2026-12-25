import { describe, expect, it } from "vitest";
import type { PlanState, PlanStep } from "@/shared/api/schema";
import { growing, loggedTime, nextStep, signedUp } from "./growing";

const TODAY = "2030-05-15"; // a Wednesday

const step = (id: string, over: Partial<PlanStep> = {}): PlanStep => ({
	id,
	title: id,
	why: "Because.",
	holder: "owner",
	minutes: 20,
	week: "2030-05-13",
	waits_for: [],
	words: [],
	facts: [],
	answers: [],
	state: "ready",
	...over,
});
const state = (steps: PlanStep[], asked: PlanState["asked"] = []): PlanState => ({
	available: true,
	problem: null,
	answers: "kept",
	asked,
	plan: {
		format: 1,
		written_at: "2030-05-13T08:00:00Z",
		minutes_a_week: 90,
		note: [],
		figures: [],
		bets: [],
		steps,
		places: [],
		words: [],
	},
});

describe("the growing half's sentence", () => {
	it("leads with a post or a listing that went out today or yesterday", () => {
		const post = (out_on: string) =>
			growing(state([step("Post", { state: "done", place: "forum", out_on }), step("b")]), TODAY);
		expect(post("2030-05-15")).toBe("“Post” went out today.");
		expect(post("2030-05-14")).toBe("“Post” went out yesterday.");
		expect(post("2030-05-13")).toBe("One step of the plan waits for you.");
		const ours = step("Our page", { state: "done", out_on: TODAY });
		expect(growing(state([ours]), TODAY)).toBe("No step of the plan waits for you.");
	});

	it("counts the steps that wait, without the one that was answered", () => {
		const steps = [step("a", { answers: [] }), step("b"), step("c")];
		expect(growing(state(steps), TODAY)).toBe("Three steps of the plan wait for you.");
		const answered = state(steps, [{ step: "a", seen: "1", answer: "out" }]);
		expect(growing(answered, TODAY)).toBe("Two steps of the plan wait for you.");
		expect(nextStep(answered)?.id).toBe("b");
	});

	it("says nothing where no plan was read", () => {
		expect(growing(undefined, TODAY)).toBeNull();
		expect(growing({ ...state([]), plan: null, problem: "unreachable" }, TODAY)).toBeNull();
	});
});

describe("its figures", () => {
	it("counts today among the last seven days, and the eighth in those before", () => {
		const perDay = [
			{ day: "2030-05-15", value: 1 },
			{ day: "2030-05-09", value: 2 },
			{ day: "2030-05-08", value: 4 },
			{ day: "2030-05-02", value: 8 },
			{ day: "2030-05-01", value: 16 },
		];
		expect(signedUp(perDay, TODAY)).toBe("3 in the last 7 days, 12 in the 7 before");
	});

	it("reads last week and the one before, and not this one, which is not over", () => {
		const bucket = (period: string, accounts: number) => ({
			period,
			accounts,
			hours: 1,
			sessions: 1,
		});
		const buckets = [bucket("2030-05-06", 1), bucket("2030-05-13", 7)];
		// Nothing was logged in the week before, which has no bucket.
		expect(loggedTime({ since: "2030-04-29", buckets })).toBe(
			"1 person last week, 0 the week before",
		);
	});
});
