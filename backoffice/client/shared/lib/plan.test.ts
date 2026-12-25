import { describe, expect, it } from "vitest";
import type { Plan, PlanBet, PlanStep } from "@/shared/api/schema";
import {
	betSays,
	byWeek,
	doneSaid,
	isResting,
	mondayOf,
	planHeadline,
	standsAt,
	weekWords,
} from "./plan";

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

const plan = (steps: PlanStep[]): Plan => ({
	format: 1,
	written_at: "2030-05-13T08:00:00Z",
	minutes_a_week: 90,
	note: [],
	figures: [],
	bets: [],
	steps,
	places: [],
	words: [],
});

const bet = (over: Partial<PlanBet> = {}): PlanBet => ({
	id: "stay",
	title: "People who stay",
	whom: "Whoever comes",
	count: "regulars",
	counts_from: "2030-05-01",
	now: 3,
	go: 8,
	between: "Work on their first week.",
	stop: 2,
	at_least: 50,
	come: 31,
	read_from: "2030-05-14",
	decide_on: "2030-07-01",
	state: "running",
	why: "Because.",
	...over,
});

describe("the plan's sentences", () => {
	it("counts what waits for the owner and adds up its minutes", () => {
		const others = [step("c", { holder: "claude" }), step("later", { state: "waiting" })];
		expect(planHeadline(plan([step("a"), step("b"), ...others]), [], TODAY)).toBe(
			"Two things wait for you, 40 minutes.",
		);
		expect(planHeadline(plan([step("a")]), [], TODAY)).toBe("One thing waits for you, 20 minutes.");
		expect(planHeadline(plan(others), [], TODAY)).toBe("Nothing waits for you.");
	});

	it("stops counting a step once it is answered, and says the answer in its words", () => {
		const answers = [
			{ key: "out", label: "It is out", recommended: true },
			{ key: "later", label: "Not this week", recommended: false },
		];
		const two = plan([step("a", { answers }), step("b", { answers })]);
		const asked = [
			{ step: "a", seen: "1", answer: "later" },
			{ step: "b", seen: "2", answer: null },
		];
		expect(planHeadline(two, asked, TODAY)).toBe("One thing waits for you, 20 minutes.");
		expect(two.steps.map((one) => standsAt(one, two, asked).said)).toEqual([
			"You said: Not this week",
			"Waits for you",
		]);
	});

	it("rests after three weeks, and not on their last day", () => {
		expect(isResting(plan([]), "2030-06-03")).toBe(false);
		expect(isResting(plan([]), "2030-06-04")).toBe(true);
	});

	it("moves what a week gone by left open to this week, and nothing that is done", () => {
		const old = { week: "2030-04-29" };
		expect(weekWords(step("a", { ...old, state: "waiting" }), TODAY)).toBe("This week");
		expect(weekWords(step("a", { ...old, state: "done" }), TODAY)).toBe("Week of 2030-04-29");
		expect(weekWords(step("a", { week: "2030-05-20", state: "waiting" }), TODAY)).toBe("Next week");
		expect(mondayOf("2030-05-19")).toBe("2030-05-13");
	});

	it("reads the roadmap by week, with what waits for a sign last", () => {
		const steps = [
			step("sign", { week: null, state: "waiting" }),
			step("next", { week: "2030-05-20", state: "waiting" }),
			step("late", { week: "2030-04-29", state: "waiting" }),
			step("done", { week: "2030-05-06", state: "done" }),
		];
		expect(byWeek(plan(steps), TODAY).map((s) => s.id)).toEqual(["done", "late", "next", "sign"]);
	});

	it("says what a step waits for only while that is open", () => {
		const first = step("first");
		const then = step("then", { state: "waiting", waits_for: ["first"] });
		expect(standsAt(then, plan([first, then]), []).said).toBe("Waits for another step");
		expect(standsAt(then, plan([{ ...first, state: "done" }, then]), []).said).toBe("Later");
	});

	it("leaves a dropped step out of what is owed", () => {
		const steps = [step("a", { state: "done" }), step("b", { state: "dropped" }), step("c")];
		expect(doneSaid(plan(steps))).toBe("1 of 2 steps done");
	});
});

describe("what a bet's figure says", () => {
	it.each([
		[{}, "Too early to say: 31 of the 50 needed"],
		[{ now: null }, "Not read yet"],
		// Going on needs no number of people; stopping does.
		[{ now: 8 }, "The line to go on is reached"],
		[{ now: 1 }, "Too early to say"],
		[{ now: 1, come: 50 }, "Under the line to stop"],
		[{ now: 2, come: 50 }, "In between: Work on their first week."],
		[{ stop: null, at_least: null }, "It can say yes or not yet"],
		[{ state: "stopped" }, "Decided: we stop."],
		[{ state: "proposed", now: 9 }, "Proposed, and not begun."],
	] as Array<[Partial<PlanBet>, string]>)("%o", (over, said) => {
		expect(betSays(bet(over))).toContain(said);
	});
});
