/**
 * What the Plan page says (docs/backoffice.md § The plan), pure and tested.
 * Nothing here turns red: a week that went by moves its open steps to this
 * one, and a plan nobody touched for three weeks rests.
 */

import type { Plan, PlanAsked, PlanBet, PlanStep } from "@/shared/api/schema";
import { daysBetween } from "./deadline";

const REST_AFTER_DAYS = 21;
const COUNTED = ["Nothing", "One", "Two", "Three"];

const isAsked = (step: PlanStep): boolean => step.holder === "owner" && step.state === "ready";

/** What the owner answered to a step, in the answer's own words, or null. The
 * API says which answer still counts. */
export function answeredWith(step: PlanStep, asked: PlanAsked[]): string | null {
	const key = asked.find((one) => one.step === step.id)?.answer;
	return key ? (step.answers.find((answer) => answer.key === key)?.label ?? key) : null;
}

/** What waits for the owner: a step of theirs that everything is ready for
 * and that they have not answered. */
export const waitingForOwner = (plan: Plan, asked: PlanAsked[]): PlanStep[] =>
	plan.steps.filter((step) => isAsked(step) && !answeredWith(step, asked));

/** What they answered, which is Claude's to act on. */
export const answeredByOwner = (plan: Plan, asked: PlanAsked[]): PlanStep[] =>
	plan.steps.filter((step) => isAsked(step) && answeredWith(step, asked));

export const isResting = (plan: Plan, today: string): boolean =>
	daysBetween(plan.written_at.slice(0, 10), today) > REST_AFTER_DAYS;

export function planHeadline(plan: Plan, asked: PlanAsked[], today: string): string {
	const waiting = waitingForOwner(plan, asked);
	if (waiting.length === 0) return "Nothing waits for you.";
	if (isResting(plan, today)) return "The plan rests. Start again with one thing.";
	const minutes = waiting.reduce((sum, step) => sum + (step.minutes ?? 0), 0);
	const n = COUNTED[waiting.length] ?? String(waiting.length);
	return waiting.length === 1
		? `${n} thing waits for you, ${minutes} minutes.`
		: `${n} things wait for you, ${minutes} minutes.`;
}

export function writtenWhen(plan: Plan, today: string): string {
	const days = daysBetween(plan.written_at.slice(0, 10), today);
	if (days <= 0) return "today";
	return days === 1 ? "yesterday" : `${days} days ago`;
}

/** The Monday of a day's week, both YYYY-MM-DD. */
export function mondayOf(day: string): string {
	const at = new Date(`${day}T00:00:00Z`);
	at.setUTCDate(at.getUTCDate() - ((at.getUTCDay() + 6) % 7));
	return at.toISOString().slice(0, 10);
}

const isOpen = (step: PlanStep): boolean => step.state === "waiting" || step.state === "ready";

/** The week a step stands in: what a week gone by left open is this week's. */
function weekNow(step: PlanStep, today: string): string | null {
	const monday = mondayOf(today);
	if (!isOpen(step)) return step.week ?? null;
	if (step.state === "ready") return monday;
	return step.week && step.week < monday ? monday : (step.week ?? null);
}

export function weekWords(step: PlanStep, today: string): string {
	const week = weekNow(step, today);
	if (!week) return isOpen(step) ? "No week yet" : "";
	const away = daysBetween(mondayOf(today), week) / 7;
	if (away === 0) return "This week";
	return away === 1 ? "Next week" : `Week of ${week}`;
}

/** Every step by its week, and those that wait for a sign and no week last. */
export function byWeek(plan: Plan, today: string): PlanStep[] {
	const key = (step: PlanStep) => weekNow(step, today) ?? "9999";
	return [...plan.steps].sort((a, b) => key(a).localeCompare(key(b)));
}

export const holderOf = (step: PlanStep): string =>
	step.holder === "owner" ? "You" : step.holder === "claude" ? "Claude" : (step.other ?? "Others");

export interface Stands {
	said: string;
	tone: "yours" | "done" | "quiet";
}

export function standsAt(step: PlanStep, plan: Plan, asked: PlanAsked[]): Stands {
	if (step.state === "done")
		return { said: step.out_on ? `Out ${step.out_on}` : "Done", tone: "done" };
	if (step.state === "dropped") return { said: "Dropped", tone: "quiet" };
	if (isAsked(step)) {
		const answer = answeredWith(step, asked);
		return answer
			? { said: `You said: ${answer}`, tone: "quiet" }
			: { said: "Waits for you", tone: "yours" };
	}
	if (step.stands) return { said: step.stands, tone: "quiet" };
	if (step.state === "ready")
		return { said: step.holder === "claude" ? "Being made" : "With them", tone: "quiet" };
	const held = plan.steps.some((other) => step.waits_for.includes(other.id) && isOpen(other));
	return { said: held ? "Waits for another step" : "Later", tone: "quiet" };
}

/** The steps this one still waits for, by title. */
export const waitsFor = (step: PlanStep, plan: Plan): string[] =>
	plan.steps
		.filter((other) => step.waits_for.includes(other.id) && isOpen(other))
		.map((other) => other.title);

/** "4 of 11 steps done": what was dropped was never owed. */
export function doneSaid(plan: Plan): string {
	const kept = plan.steps.filter((step) => step.state !== "dropped");
	const done = kept.filter((step) => step.state === "done").length;
	return `${done} of ${kept.length} steps done`;
}

/** What a bet's figure says by the lines it was given, and when it is decided. */
export function betSays(bet: PlanBet): string {
	if (bet.state === "kept") return "Decided: we go on.";
	if (bet.state === "changed") return "Decided: we change it.";
	if (bet.state === "stopped") return "Decided: we stop.";
	if (bet.state === "proposed") return `Proposed, and not begun. Why: ${bet.why}`;
	const decided = `Decided on ${bet.decide_on}.`;
	const { now, stop, at_least: needed, come } = bet;
	if (now == null) return `Not read yet. First read on ${bet.read_from}. ${decided}`;
	if (now >= bet.go) return `The line to go on is reached. ${decided}`;
	if (stop == null || needed == null) return `It can say yes or not yet, and not no. ${decided}`;
	if ((come ?? 0) < needed)
		return `Too early to say: ${come ?? 0} of the ${needed} needed have come. ${decided}`;
	return now < stop
		? `Under the line to stop, and enough have come. ${decided}`
		: `In between: ${bet.between} ${decided}`;
}

/** Where a figure and its lines stand on the bar, in percent of it. */
export function betScale(bet: PlanBet): { now: number; stop: number | null; go: number } {
	const top = Math.max(bet.go, bet.now ?? 0, 1) * 1.25;
	const at = (n: number) => (n / top) * 100;
	return { now: at(bet.now ?? 0), stop: bet.stop == null ? null : at(bet.stop), go: at(bet.go) };
}
