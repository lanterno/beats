/**
 * The standing: what the open week makes of the balance, in figures and in
 * one sentence (docs/project-page.md, "The arithmetic"). Pure and
 * clock-free — `todayIso` is an argument — so every branch is a plain
 * function of a week and a day, and a branch that does not match gives null:
 * the page then shows the figures and no sentence, never a guessed one.
 *
 * Every figure is rounded as the balance is shown (one decimal, through
 * `balanceTone`), so a remaining of −0.04 h reads as met and a projection
 * never disagrees with the balance on a sign.
 */

import { addIsoDays, mondayOfIso } from "@/shared/lib";
import { balanceTone, sortTerms, termHoursPerDay, termHoursPerWeek } from "./contract";
import type { Contract, ContractDay, ContractTerm, ContractWeek, ProjectKind } from "./types";
import {
	hours1,
	isoWeek,
	isWeekday,
	nameDays,
	sundayOf,
	weekdayLong,
	weekdayShort,
} from "./weekDates";

export { weekNumber, weekRange } from "./weekDates";

/** "This week" for the week `todayIso` is in, else "Week 36" (ISO week number). */
export function weekLabel(weekOf: string, todayIso: string): string {
	if (weekOf === mondayOfIso(todayIso)) return "This week";
	return `Week ${isoWeek(weekOf)}`;
}

/**
 * The first seven days under the contract (Decision 2): the balance is
 * charged a day at a time and has not had a full week to settle, so the page
 * shows it muted with the first-week line. False before the contract starts
 * — that is another state — and without a term. False too from the
 * contract's last day on: a full week will never come in, and on that day
 * the projection is where the contract closes, so the page shows it instead.
 * The coach's twin is `_is_first_week` in
 * api/src/beats/coach/contract_section.py; a change to either is made in
 * both.
 */
export function isFirstWeek(contract: Contract, todayIso: string): boolean {
	if (contract.endedOn !== undefined && contract.endedOn <= todayIso) return false;
	const first = sortTerms(contract.terms)[0];
	if (!first) return false;
	return first.effectiveFrom <= todayIso && todayIso < addIsoDays(first.effectiveFrom, 7);
}

/** Two decimals, as the API rounds every hour figure, so float noise never reaches a sign. */
function roundHours(hours: number): number {
	return Math.round(hours * 100) / 100;
}

function inWeek(weekOf: string, todayIso: string): boolean {
	return todayIso >= weekOf && todayIso <= sundayOf(weekOf);
}

export interface Projection {
	/** The balance on Monday morning if no more hours are worked this week. */
	stopNow: number;
	/** The balance on Monday morning if the week's expectation is met. */
	met: number;
}

/**
 * "By Sunday: +5.7 h if the week is met, +3.8 h if you stop now" (Decision 3).
 * `stopNow` charges every day from today through Sunday against today's
 * balance — today's hours already count, today's expectation is charged as
 * the day closes; `met` adds what is still to go. Null without a balance or
 * an expectation, and when `todayIso` is not in the week: the balance is
 * pinned to today whatever week is open, so only the current week projects.
 * On the week a contract ends, the days after `endedOn` expect nothing and
 * the balance freezes at its close, so through the last day the projection
 * is where the contract closes.
 * The coach's twin is `_by_sunday` in api/src/beats/coach/contract_section.py;
 * a change to either is made in both.
 */
export function projection(week: ContractWeek, todayIso: string): Projection | null {
	if (week.balance === undefined || week.expected === undefined) return null;
	if (!inWeek(week.weekOf, todayIso)) return null;
	const ahead = week.days.filter((d) => d.date >= todayIso).reduce((sum, d) => sum + d.expected, 0);
	const stopNow = week.balance - ahead;
	const remaining = week.remaining ?? week.expected - week.worked;
	return { stopNow: roundHours(stopNow), met: roundHours(stopNow + Math.max(remaining, 0)) };
}

/**
 * "vacation", "sick", "other", or the holiday's name — why a day owed less;
 * undefined otherwise. Undefined too after `endedOn`: the week route still
 * names a holiday or an absence there, but the contract owed nothing that
 * day to take off, so it is no day off under it. The coach asks the same of
 * a day (`could_shorten`, through `within_contract`).
 */
function dayOffReason(day: ContractDay, endedOn: string | undefined): string | undefined {
	if (endedOn !== undefined && day.date > endedOn) return undefined;
	if (day.holiday) return day.holiday;
	if (day.absence) return day.absence.type;
	return undefined;
}

/** Past this many days off the nominal line counts them by kind instead of naming each. */
const NAMED_DAYS_OFF = 2;

/**
 * "2", "2½", "½": a count of days, to the half day. For a count that is not
 * negative: a negative one rounds toward the larger magnitude (−2.5 reads
 * "−3½"), so a caller with a signed figure formats its size and words the sign.
 */
export function halfDays(days: number): string {
	const halves = Math.round(days * 2);
	const whole = Math.floor(halves / 2);
	if (halves % 2 === 0) return String(whole);
	return `${whole === 0 ? "" : whole}½`;
}

/**
 * "33.6 h nominal − Fri vacation 6.7 h": the term's hours and what each
 * holiday and absence took off them, only when the week expects less than
 * the term says (a half day takes half). Past two days off it counts them by
 * kind — "− 3 days vacation 20.2 h − 2 holidays 13.4 h" — so a week of
 * Christmas stays one line. Null when they agree, when there is no
 * expectation, and when the named days do not account for the whole
 * difference (a term change or the contract's first or last day mid-week —
 * the ledger's rule row says so there). `endedOn` is the contract's last
 * day: a holiday after it is not one of the week's days off.
 */
export function nominalLine(
	week: ContractWeek,
	term: ContractTerm,
	endedOn?: string,
): string | null {
	const nominal = termHoursPerWeek(term);
	if (nominal == null || week.expected === undefined) return null;
	if (Math.abs(week.expected - nominal) < 0.005) return null;
	const perDay = termHoursPerDay(term) ?? 0;
	const daysOff: { date: string; reason: string; kind: string; cut: number }[] = [];
	for (const day of week.days) {
		if (!isWeekday(day.date)) continue;
		const reason = dayOffReason(day, endedOn);
		if (!reason) continue;
		const cut = roundHours(perDay - day.expected);
		if (cut < 0.005) continue;
		const kind = day.holiday ? "holiday" : reason;
		daysOff.push({ date: day.date, reason, kind, cut });
	}
	if (daysOff.length === 0) return null;
	// The named days must account for the whole difference: a term change
	// mid-week moves the per-day hours, and a line that does not add up to
	// Expected is worse than none.
	const cuts = daysOff.reduce((sum, d) => sum + d.cut, 0);
	if (Math.abs(nominal - cuts - week.expected) > 0.05) return null;
	if (daysOff.length <= NAMED_DAYS_OFF) {
		const named = daysOff.map((d) => `${weekdayShort(d.date)} ${d.reason} ${hours1(d.cut)}`);
		return `${hours1(nominal)} nominal − ${named.join(" − ")}`;
	}
	const byKind = new Map<string, (typeof daysOff)[number][]>();
	for (const d of daysOff) byKind.set(d.kind, [...(byKind.get(d.kind) ?? []), d]);
	const counted = [...byKind].map(([kind, group]) => {
		const cut = group.reduce((sum, d) => sum + d.cut, 0);
		// A kind with a single day keeps its day and name.
		if (group.length === 1) {
			return `${weekdayShort(group[0].date)} ${group[0].reason} ${hours1(cut)}`;
		}
		const days = halfDays(perDay > 0 ? cut / perDay : group.length);
		const one = days === "1" || days === "½";
		const noun =
			kind === "holiday" ? (one ? "holiday" : "holidays") : `${one ? "day" : "days"} ${kind}`;
		return `${days} ${noun} ${hours1(roundHours(cut))}`;
	});
	return `${hours1(nominal)} nominal − ${counted.join(" − ")}`;
}

/**
 * The week the standing speaks about. A `ContractWeek` fits; on a project
 * the contract does not govern the page passes the ledger's worked figure
 * and the goal, and there are no days to read.
 */
export interface StandingWeek {
	weekOf: string;
	worked: number;
	expected?: number;
	remaining?: number;
	days?: ContractDay[];
}

export interface WeekSentenceInput {
	week: StandingWeek;
	/** The following week against the contract, for "then Mon 6.7 h". */
	nextWeek?: ContractWeek | null;
	/** The contract's last day, where it has one: no day after it is off under the contract. */
	endedOn?: string;
	todayIso: string;
	kind: ProjectKind;
	/** The personal goal in force, where the contract does not govern; null for "no goal". */
	personalGoal?: number | null;
	goalType?: "target" | "cap";
}

/** "The week is met." / "The week is done — 0.4 h over."; null while hours are still to go. */
function doneSentence(remaining: number): string | null {
	const over = -remaining;
	const tone = balanceTone(over);
	if (tone === "owed") return null;
	if (tone === "even") return "The week is met.";
	return `The week is done — ${hours1(Number(over.toFixed(1)))} over.`;
}

/** "about 6.2 h a day" / "about 50 min a day", to the five minutes under an hour. */
function perDay(hours: number): string {
	if (hours >= 1) return hours1(Number(hours.toFixed(1)));
	const minutes = Math.max(5, Math.round((hours * 60) / 5) * 5);
	return `${minutes} min`;
}

function capitalise(word: string): string {
	return word.charAt(0).toUpperCase() + word.slice(1);
}

function contractSentence(
	week: StandingWeek,
	expected: number,
	nextWeek: ContractWeek | null | undefined,
	endedOn: string | undefined,
	todayIso: string,
): string | null {
	const remaining = week.remaining ?? expected - week.worked;
	const done = doneSentence(remaining);
	if (done) return done;
	const days = week.days ?? [];
	const today = days.find((d) => d.date === todayIso);
	const todayExpected = today?.expected ?? 0;
	const later = days.filter((d) => d.date > todayIso && d.expected > 0);
	const toGo = `${hours1(remaining)} to go`;

	if (later.length === 0) {
		if (todayExpected === 0) return `The week closes ${hours1(remaining)} short.`;
		// "1.9 h to go, all today. Friday is off, then Mon 6.7 h."
		const off = days.filter(
			(d) => d.date > todayIso && isWeekday(d.date) && d.expected === 0 && dayOffReason(d, endedOn),
		);
		const offText =
			off.length > 0
				? `${nameDays(
						off.map((d) => d.date),
						weekdayLong,
					)} ${off.length === 1 ? "is" : "are"} off`
				: null;
		const next = nextWeek?.days.find((d) => d.expected > 0);
		const nextText = next ? `then ${weekdayShort(next.date)} ${hours1(next.expected)}` : null;
		const base = `${toGo}, all today.`;
		if (offText && nextText) return `${base} ${offText}, ${nextText}.`;
		if (offText) return `${base} ${offText}.`;
		if (nextText) return `${base} ${capitalise(nextText)}.`;
		return base;
	}

	const lead =
		todayExpected > 0
			? ""
			: `Nothing due today${today && dayOffReason(today, endedOn) ? ` (${capitalise(dayOffReason(today, endedOn) ?? "")})` : ""}. `;
	const due = todayExpected > 0 && today ? [today, ...later] : later;
	if (due.length === 1) return `${lead}${toGo} on ${weekdayLong(due[0].date)}.`;
	const spread = `about ${perDay(remaining / due.length)} a day`;
	return `${lead}${toGo} over ${nameDays(due.map((d) => d.date))} — ${spread}.`;
}

function goalSentence(
	week: StandingWeek,
	todayIso: string,
	goal: number | null | undefined,
	goalType: "target" | "cap",
): string | null {
	// A cap has nothing "to go"; the label reads "Under cap" or "Over cap" and says it.
	if (goal == null || goalType === "cap") return null;
	const remaining = goal - week.worked;
	const done = doneSentence(remaining);
	if (done) return done;
	const sunday = sundayOf(week.weekOf);
	const left: string[] = [];
	for (let d = todayIso; d <= sunday; d = addIsoDays(d, 1)) left.push(d);
	const toGo = `${hours1(remaining)} to go`;
	if (left.length === 1) return `${toGo}, all today.`;
	return `${toGo} over ${nameDays(left)} — about ${perDay(remaining / left.length)} a day.`;
}

/**
 * The one sentence under the week's figures, or null when no branch matches.
 * On a day job with an expectation the week runs against the contract:
 * met · all today (with the days off and next week's first day) · nothing
 * due today · N days with about-per-day · closes short. Anywhere else —
 * another kind, an objective term, before the first term — it runs against
 * the personal goal over the calendar days left. Null outside the week:
 * a past week open shows "closed" and no sentence.
 */
export function weekSentence(input: WeekSentenceInput): string | null {
	const { week, todayIso, kind } = input;
	if (!inWeek(week.weekOf, todayIso)) return null;
	if (kind === "day_job" && week.expected !== undefined) {
		return contractSentence(week, week.expected, input.nextWeek, input.endedOn, todayIso);
	}
	return goalSentence(week, todayIso, input.personalGoal, input.goalType ?? "target");
}
