/**
 * Contract arithmetic the UI needs before the API answers: which term a day
 * falls under, what a term owes a week, and how to say so. The API owns the
 * expectation and the balance (docs/work-contracts.md); this is only
 * enough to label a term and to know whether the contract is time-based
 * today, which decides whether the personal goal is shown.
 */

import type { ApiBeat } from "@/shared/api";
import { earlierIso, formatDateOnly, isoDayIn, laterIso, parseUtcIso } from "@/shared/lib";
import type { Contract, ContractTerm, CountedBy, Project, ScheduleType } from "./types";

const WORKDAYS_PER_WEEK = 5;

export const SCHEDULE_TYPE_LABELS: Record<ScheduleType, string> = {
	full_time: "Full time",
	part_time: "Part time",
	custom: "Custom",
	objective: "Objective",
};

/** Whether a term owes hours at all — false only for an objective term. */
export function isTimeBased(scheduleType: ScheduleType): boolean {
	return scheduleType !== "objective";
}

/**
 * Hours the week owes under a term; null for an objective term, and for a
 * time-based term missing its numbers (the API would have refused it). With
 * `formatHours`, the coach's twin is `fmt_hours` in
 * api/src/beats/coach/repos.py, which prints a term's hours as the page does;
 * a change to the rounding here is made there too.
 */
export function termHoursPerWeek(term: ContractTerm): number | null {
	if (term.scheduleType === "objective") return null;
	if (term.scheduleType === "custom") return term.weeklyHours ?? null;
	if (term.fullTimeHours == null || term.percentage == null) return null;
	// Round away the float noise of 42 × 0.8 so the label reads 33.6, not 33.600000000000001.
	return Math.round(term.fullTimeHours * term.percentage * 100) / 100;
}

/** What one weekday owes under a term, and what a day off costs. */
export function termHoursPerDay(term: ContractTerm): number | null {
	const weekly = termHoursPerWeek(term);
	return weekly == null ? null : Math.round((weekly / WORKDAYS_PER_WEEK) * 100) / 100;
}

/**
 * The term in force on a day: the one with the latest effectiveFrom on or
 * before it. Undefined before the first term starts. Terms are kept sorted
 * by the API, but a contract under edit may not be, so this does not rely
 * on order.
 */
export function termOn(contract: Contract, isoDate: string): ContractTerm | undefined {
	let found: ContractTerm | undefined;
	for (const term of contract.terms) {
		if (term.effectiveFrom <= isoDate && (!found || term.effectiveFrom > found.effectiveFrom)) {
			found = term;
		}
	}
	return found;
}

/**
 * Whether the contract, not the personal goal, is a week's goal: the project
 * is a day job whose term in force on the week's Monday is time-based. This
 * is the API's `Project.goal_term` rule, and it decides what the API ignores
 * on such a week — the personal goal and every override — so the UI must not
 * offer to edit them there. Before the first term, under an objective term,
 * without a contract and on every other kind, the personal goal applies.
 *
 * Not the same question as `isTimeBasedOn`, which also counts a contract
 * that has not started yet, so a form can hide the goal a contract being
 * set up will replace.
 */
export function contractGovernsWeek(
	project: { kind: string; contract?: Contract },
	mondayIso: string,
): boolean {
	if (project.kind !== "day_job" || !project.contract) return false;
	const term = termOn(project.contract, mondayIso);
	return term !== undefined && isTimeBased(term.scheduleType);
}

/**
 * The term the UI should describe as "the contract" on a day: the one in
 * force, or — before the contract has started — the first one to come.
 */
export function displayTermOn(contract: Contract, isoDate: string): ContractTerm | undefined {
	return termOn(contract, isoDate) ?? sortTerms(contract.terms)[0];
}

/**
 * Whether the contract owes hours on a day — its term in force (or, before
 * it starts, the first to come) is time-based. False without a contract:
 * nothing but the personal goal applies then. Decides whether the goal is
 * shown, in the form and on the project page alike.
 */
export function isTimeBasedOn(contract: Contract | undefined, isoDate: string): boolean {
	const term = contract ? displayTermOn(contract, isoDate) : undefined;
	return term !== undefined && isTimeBased(term.scheduleType);
}

/**
 * Whether the contract's balance is final on a day: its `endedOn` is behind
 * it. The last day itself is still live — its hours count, and its
 * expectation is charged the next morning — so the balance, the week and the
 * projection stay live through it, and the ledger's `endedBalance` waits for
 * the day after too. The coach reads the end the same way (`contract_standing`
 * in api/src/beats/coach/contract_section.py); a change to either is made in
 * both.
 */
export function balanceIsFinal(contract: Contract, isoDate: string): boolean {
	return contract.endedOn !== undefined && contract.endedOn < isoDate;
}

/**
 * The API's bound, either way, on the figures typed into a balance: an
 * adjustment's hours and the opening (`_BALANCE_HOURS_BOUND` in
 * api/src/beats/domain/models.py).
 */
export const MAX_BALANCE_HOURS = 10_000;

/** Terms in ascending order of effectiveFrom, as the API keeps them. */
export function sortTerms(terms: ContractTerm[]): ContractTerm[] {
	return [...terms].sort((a, b) => a.effectiveFrom.localeCompare(b.effectiveFrom));
}

/**
 * A percentage stored as a fraction (0.8), shown as a percent (80). The
 * coach's twin is `fmt_percent` in api/src/beats/coach/repos.py, which names
 * a part-time term as the page does; a change to either is made in both.
 */
export function toPercent(fraction: number): number {
	return Math.round(fraction * 10000) / 100;
}

/** A percent as typed (80), sent as the fraction the API stores (0.8). */
export function fromPercent(percent: number): number {
	return Math.round(percent * 100) / 10000;
}

/**
 * "42 h", "33.6 h" — a term's figure, to the hundredth. The coach's twin is
 * `fmt_hours` in api/src/beats/coach/repos.py; a change to either is made in
 * both.
 */
export function formatHours(hours: number): string {
	return `${Math.round(hours * 100) / 100} h`;
}

/** Which way a balance leans, judged on the figure as shown (one decimal). */
export type BalanceTone = "over" | "owed" | "even";

/** A balance rounded to the decimal it is shown at, so tone and text agree at ±0.04. */
function roundedBalance(hours: number): number {
	return Number(hours.toFixed(1));
}

export function balanceTone(hours: number): BalanceTone {
	const rounded = roundedBalance(hours);
	if (rounded > 0) return "over";
	if (rounded < 0) return "owed";
	return "even";
}

/**
 * A balance with its sign made unmistakable: "+4.5 h over", "−2.0 h owed"
 * or "even" — never a bare signed number, whose minus is easy to miss.
 * The coach words the balance with its twin, `describe_balance` in
 * api/src/beats/coach/contract_section.py; a change to either is made in both.
 */
export function describeBalance(hours: number): string {
	const tone = balanceTone(hours);
	if (tone === "even") return "even";
	const magnitude = Math.abs(roundedBalance(hours)).toFixed(1);
	return tone === "over" ? `+${magnitude} h over` : `−${magnitude} h owed`;
}

/** The short form for a chip: "+4.5 h", "−2.0 h", or "even". */
export function formatSignedHours(hours: number): string {
	const tone = balanceTone(hours);
	if (tone === "even") return "even";
	const magnitude = Math.abs(roundedBalance(hours)).toFixed(1);
	return tone === "over" ? `+${magnitude} h` : `−${magnitude} h`;
}

/**
 * One line for a term: "Part time · 80% of 42 h · 33.6 h/week". Objective
 * terms have no numbers to show.
 */
export function describeTerm(term: ContractTerm): string {
	const label = SCHEDULE_TYPE_LABELS[term.scheduleType];
	const weekly = termHoursPerWeek(term);
	switch (term.scheduleType) {
		case "objective":
			return `${label} · no weekly expectation`;
		case "custom":
			return weekly == null ? label : `${label} · ${formatHours(weekly)}/week`;
		case "full_time":
			return weekly == null ? label : `${label} · ${formatHours(weekly)}/week`;
		case "part_time": {
			if (weekly == null || term.fullTimeHours == null || term.percentage == null) return label;
			const pct = toPercent(term.percentage);
			return `${label} · ${pct}% of ${formatHours(term.fullTimeHours)} · ${formatHours(weekly)}/week`;
		}
	}
}

/**
 * The first day the project's contract counts the hours on the organisation's
 * other projects: the one the employer chose, and never before its own first.
 */
export function reachesFrom({
	contract,
	organisation,
}: Pick<Project, "contract" | "organisation">): string | undefined {
	const first = contract && sortTerms(contract.terms)[0]?.effectiveFrom;
	if (!first || !organisation?.reach) return undefined;
	return laterIso(first, organisation.reach.fromDay ?? first);
}

/**
 * The contract on another project that takes the days off of somebody on this one
 * today: a contract is owed less by its own project's days off alone, so the API
 * refuses a new one here. Not while this project's own contract is still to end.
 */
export function daysOffOn(
	{ contract, organisation }: Pick<Project, "contract" | "organisation">,
	todayIso: string,
): CountedBy | undefined {
	const countedBy = organisation?.countedBy;
	if (!countedBy || countedBy.fromDay > todayIso) return undefined;
	return contract && !balanceIsFinal(contract, todayIso) ? undefined : countedBy;
}

/**
 * The project whose contract counts the hours worked on this one on a day, where
 * another of the organisation's does: never on a day this project's own contract
 * covers. What `countedBy` says of today, for any day; the rule is the API's
 * (`holder_of` in api/src/beats/domain/contract_reach.py).
 */
export function countingProject<P extends Pick<Project, "id" | "contract" | "organisation">>(
	project: Pick<Project, "id" | "contract" | "organisation">,
	projects: P[],
	isoDate: string,
): P | undefined {
	const term = (contract: Contract | undefined) =>
		contract && !balanceIsFinal(contract, isoDate) ? termOn(contract, isoDate) : undefined;
	if (!project.organisation || term(project.contract)) return undefined;
	// Of two, the one that began to last, then the one with the greater id.
	let counting: { by: P; since: string } | undefined;
	for (const other of projects) {
		const from = reachesFrom(other);
		const inForce = term(other.contract);
		const counts =
			other.id !== project.id &&
			other.organisation?.id === project.organisation?.id &&
			from !== undefined &&
			from <= isoDate &&
			inForce !== undefined &&
			(termHoursPerWeek(inForce) ?? 0) > 0;
		if (!counts) continue;
		const since = `${from} ${other.id}`;
		if (!counting || since > counting.since) counting = { by: other, since };
	}
	return counting?.by;
}

/** "From Dec 27, 2026, the contract on Harbour Books counts these hours too." */
export function describeCountedBy(countedBy: CountedBy): string {
	return `From ${formatDateOnly(countedBy.fromDay)}, the contract on ${countedBy.name} counts these hours too${butNotKept(countedBy)}.`;
}

/** What it does not count of them, where the person kept some back when they connected the project. */
export function butNotKept({ keptBefore }: CountedBy): string {
	return keptBefore
		? `, but not those you kept back from before ${formatDateOnly(keptBefore)}`
		: "";
}

type StampedBeat = Pick<ApiBeat, "project_id" | "start" | "end" | "organisation_id">;

/**
 * When the member's first finished session on the project that its organisation
 * reads began, an ISO datetime. The stamp is what it reads by, and the only thing
 * that says so for a session from before a connect: a merge brings in rows that
 * were its record already (docs/organisations.md, decisions 7 and 28).
 */
export function firstRecordedAt(
	project: Pick<Project, "id" | "organisation">,
	beats: StampedBeat[],
): string | undefined {
	const owner = project.organisation;
	if (!owner) return undefined;
	let first: string | undefined;
	for (const beat of beats) {
		if (beat.project_id !== project.id || beat.organisation_id !== owner.id || !beat.end) continue;
		if (!first || parseUtcIso(beat.start) < parseUtcIso(first)) first = beat.start;
	}
	return first;
}

/**
 * The first day an organisation's project can hold a working month to submit:
 * the contract's first, or without one the day the member was put on it, and
 * neither before the day they connected it from. A session the organisation
 * reads from before that day comes first: one logged from before the assignment
 * or before the contract counts from is its record too. So are the months of a
 * contract that counts other projects' hours, from the day it does: what was kept
 * back on this one is not in them. The days are those of the organisation's
 * timezone, whose months these are.
 */
export function workSince(
	project: Pick<Project, "id" | "contract" | "organisation">,
	beats: StampedBeat[],
	timezone: string,
): string | undefined {
	const owner = project.organisation;
	if (!owner) return undefined;
	let since = project.contract
		? sortTerms(project.contract.terms)[0]?.effectiveFrom
		: isoDayIn(timezone, parseUtcIso(owner.sharedFrom));
	if (since && owner.privateBefore) {
		const reaches = reachesFrom(project);
		since = laterIso(
			since,
			reaches ? earlierIso(reaches, owner.privateBefore) : owner.privateBefore,
		);
	}
	const first = firstRecordedAt(project, beats);
	if (!first) return since;
	const day = isoDayIn(timezone, parseUtcIso(first));
	return since ? earlierIso(since, day) : day;
}
