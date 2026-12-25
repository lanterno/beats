/**
 * The growing half of Today (docs/backoffice.md § The pages, Today), pure and
 * tested: one sentence off the marketing plan, and two figures against the
 * same span before. Running it is `today.ts`. What was not read is null, and
 * never a zero.
 */

import type { DayFigure, HoursReport, PlanState, PlanStep } from "@/shared/api/schema";
import { daysBetween } from "./deadline";
import { whole } from "./format";
import { isResting, waitingForOwner } from "./plan";
import { bucketDays } from "./usage";

const COUNTED = ["No", "One", "Two", "Three"];

/** What went out in the last two days, which is what to look at first: a post
 * or a listing, so a step that has a place. */
const outLately = (steps: PlanStep[], today: string): PlanStep | undefined =>
	steps.find(({ state, place, out_on }) => {
		if (state !== "done" || !place || !out_on) return false;
		const ago = daysBetween(out_on, today);
		return ago === 0 || ago === 1;
	});

/** Null where there is no plan, or none that could be read. */
export function growing(state: PlanState | undefined, today: string): string | null {
	const plan = state?.plan;
	if (!plan) return null;
	const out = outLately(plan.steps, today);
	if (out) return `“${out.title}” went out ${out.out_on === today ? "today" : "yesterday"}.`;
	if (isResting(plan, today)) return "The plan rests.";
	const n = waitingForOwner(plan, state.asked).length;
	const steps = `${COUNTED[n] ?? n} ${n < 2 ? "step" : "steps"}`;
	return `${steps} of the plan ${n < 2 ? "waits" : "wait"} for you.`;
}

/** The step to do next: the first that waits, in the plan's own order. */
export function nextStep(state: PlanState | undefined): PlanStep | null {
	return state?.plan ? (waitingForOwner(state.plan, state.asked)[0] ?? null) : null;
}

/** "13 in the last 7 days, 41 in the 7 before", today included. */
export function signedUp(perDay: readonly DayFigure[], today: string): string {
	const within = (from: number, to: number) =>
		perDay.reduce((sum, { day, value }) => {
			const ago = daysBetween(day, today);
			return ago >= from && ago < to ? sum + value : sum;
		}, 0);
	return `${whole(within(0, 7))} in the last 7 days, ${whole(within(7, 14))} in the 7 before`;
}

/** "75 people last week, 85 the week before", off a report of three weeks, the
 * last of which is this one, so far. */
export function loggedTime(report: Pick<HoursReport, "since" | "buckets">): string {
	const [before, last] = bucketDays(report.since, "week", 2).map(
		(week) => report.buckets.find(({ period }) => period === week)?.accounts ?? 0,
	);
	return `${whole(last)} ${last === 1 ? "person" : "people"} last week, ${whole(before)} the week before`;
}
