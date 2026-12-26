/**
 * What a day owes, what was worked and the balance after it. LifePete works the same out in
 * Python, and `test/parity.json` holds this copy to it.
 *
 * Days are the calendar's, "YYYY-MM-DD", counted in UTC so that no clock change moves one.
 * Times are minutes since midnight, by the clock on the wall.
 */
import { COUNTRY_CODES, FIRST_DAY, holidayOn, regionsOf } from "./calendar.ts";

export type Off = "vacation" | "sick" | "other";
export const OFFS: Off[] = ["vacation", "sick", "other"];

export interface Span {
	from: number;
	/** Before `from` when the work went over midnight; null while the clock runs. */
	to: number | null;
}

export interface Day {
	spans: Span[];
	off?: Off;
	/** Half the day off, and half of it owed. */
	half?: boolean;
}

export type Days = ReadonlyMap<string, Day>;

/** The hours agreed on, from a day until the next term's. */
export interface Term {
	from: string;
	/** Hours in a full week. */
	hours: number;
	percent: number;
}

export interface Contract {
	/** By their first day. The first one's is where counting starts. */
	terms: Term[];
	/** The balance before that, in minutes. */
	opening: number;
	/** "" for no public holidays. */
	country: string;
	/** "" for what the whole country has. */
	region: string;
	/** The weekdays usually worked, Monday 0. */
	weekdays: number[];
	/** Vacation days in a year, or null where they aren't counted. */
	vacation: number | null;
}

const DAY_MS = 86_400_000;
export const FULL_DAY = 1440;

export const addDays = (day: string, n: number) =>
	new Date(Date.parse(day) + n * DAY_MS).toISOString().slice(0, 10);
export const weekday = (day: string) => (new Date(day).getUTCDay() + 6) % 7;
export const mondayOf = (day: string) => addDays(day, -weekday(day));

export function daysBetween(first: string, last: string): string[] {
	const days: string[] = [];
	for (let day = first; day <= last; day = addDays(day, 1)) days.push(day);
	return days;
}

export function daysOf(month: string): string[] {
	return daysBetween(`${month}-01`, `${month}-31`).filter((day) => day.startsWith(month));
}

/** Whether a text is a day the calendar has: February has no 30th. */
export function isDay(text: string): boolean {
	const at = /^\d{4}-\d\d-\d\d$/.test(text) ? Date.parse(text) : Number.NaN;
	return !Number.isNaN(at) && new Date(at).toISOString().startsWith(text);
}

/** The minutes of the finished spans. Two that overlap count once. */
export function worked(day: Day | undefined): number {
	let minutes = 0;
	let counted = 0;
	const ended = (day?.spans ?? [])
		.filter((span): span is { from: number; to: number } => span.to !== null)
		.map(({ from, to }) => [from, to < from ? to + FULL_DAY : to] as const)
		.sort((a, b) => a[0] - b[0]);
	for (const [from, to] of ended) {
		minutes += Math.max(0, to - Math.max(from, counted));
		counted = Math.max(counted, to);
	}
	return minutes;
}

export function termOn(contract: Contract, day: string): Term | null {
	return contract.terms.findLast(({ from }) => from <= day) ?? null;
}

/** A Monday to Friday without a holiday, whatever the contract asks for then. */
export const isWorkingDay = (contract: Contract, day: string) =>
	weekday(day) < 5 && !holidayOn(contract.country, contract.region, day);

/** What the contract asks for on a day before anybody takes it off, in minutes. */
export function fullDay(contract: Contract, day: string): number {
	const term = termOn(contract, day);
	if (!term || !isWorkingDay(contract, day)) return 0;
	return (term.hours * 60 * term.percent) / 100 / 5;
}

export function owed(contract: Contract, date: string, day: Day | undefined): number {
	const full = fullDay(contract, date);
	if (!day?.off) return full;
	return day.half ? full / 2 : 0;
}

/** The balance at the close of each day through `last`. A day nothing was written about
 * owes its hours like any other. */
export function closes(contract: Contract, days: Days, last: string): Map<string, number> {
	const found = new Map<string, number>();
	let balance = contract.opening;
	for (const date of daysBetween(contract.terms[0]?.from ?? "9", last)) {
		const day = days.get(date);
		balance += worked(day) - owed(contract, date, day);
		found.set(date, balance);
	}
	return found;
}

/** The working days of `dates` before `today` that nothing was written about. */
export function empty(contract: Contract, days: Days, dates: string[], today: string): string[] {
	return dates.filter(
		(date) =>
			date < today &&
			!days.has(date) &&
			contract.weekdays.includes(weekday(date)) &&
			fullDay(contract, date) > 0,
	);
}

/** The vacation days of a year: how many are in the notes, those from before the contract's
 * first day too, and how many of them are yet to come. One on a holiday costs none. */
export function vacationIn(contract: Contract, days: Days, year: string, today: string) {
	let taken = 0;
	let ahead = 0;
	for (const [date, day] of days) {
		if (!date.startsWith(year) || day.off !== "vacation" || !isWorkingDay(contract, date)) continue;
		const cost = day.half ? 0.5 : 1;
		taken += cost;
		if (date > today) ahead += cost;
	}
	return { taken, ahead };
}

export function nextHoliday(contract: Contract, today: string): string | null {
	const ahead = daysBetween(addDays(today, 1), addDays(today, 366));
	return ahead.find((day) => holidayOn(contract.country, contract.region, day)) ?? null;
}

// ── The clock ──────────────────────────────────────────────────────────────────────

export interface Running {
	date: string;
	from: number;
}

/** Every span without an end, the latest first. That one runs; an older one was forgotten. */
export function unended(days: Days): Running[] {
	return [...days]
		.flatMap(([date, { spans }]) =>
			spans.flatMap(({ from, to }) => (to === null ? [{ date, from }] : [])),
		)
		.sort((a, b) => (a.date === b.date ? b.from - a.from : a.date < b.date ? 1 : -1));
}

export interface Now {
	today: string;
	minute: number;
}

/** Longer than anybody works at a stretch: a clock from another day that has run for this
 * long was forgotten, and when the work ended has to be asked. */
export const FORGOTTEN = 16 * 60;

/** How long it has run, in minutes. */
export const elapsed = ({ date, from }: Running, { today, minute }: Now) =>
	((Date.parse(today) - Date.parse(date)) / DAY_MS) * FULL_DAY + minute - from;

export const isForgotten = (running: Running, now: Now) =>
	elapsed(running, now) < 0 || (running.date !== now.today && elapsed(running, now) > FORGOTTEN);

/** The day once the clock that started at `from` stops. One stopped in the minute it was
 * started in leaves nothing behind. */
export function stopped(day: Day, from: number, to: number): Day {
	const spans = day.spans.flatMap((span) =>
		span.to === null && span.from === from ? (from === to ? [] : [{ from, to }]) : [span],
	);
	return { ...day, spans };
}

// ── What the settings file holds, which may be anything ────────────────────────────

const isObject = (x: unknown): x is Record<string, unknown> => typeof x === "object" && x !== null;
const between = (x: unknown, low: number, high: number): x is number =>
	typeof x === "number" && x >= low && x <= high;

export const isHours = (x: unknown): x is number => between(x, 1, 80);
export const isPercent = (x: unknown): x is number => between(x, 1, 100);
export const isVacation = (x: unknown): x is number => between(x, 0, 366);

export const isStart = (day: string) => isDay(day) && day >= FIRST_DAY && day < "2100";

const isTerm = (x: unknown): x is Term =>
	isObject(x) &&
	typeof x.from === "string" &&
	isStart(x.from) &&
	isHours(x.hours) &&
	isPercent(x.percent);

export const inOrder = (terms: Term[]) =>
	[...terms].sort((a, b) => (a.from < b.from ? -1 : a.from > b.from ? 1 : 0));

export function readContract(x: unknown): Contract | null {
	if (!isObject(x) || !Array.isArray(x.terms) || !x.terms.length || !x.terms.every(isTerm)) {
		return null;
	}
	const country = COUNTRY_CODES.find((code) => code === x.country) ?? "";
	return {
		terms: inOrder(x.terms),
		opening: between(x.opening, -600_000, 600_000) ? x.opening : 0,
		country,
		region: regionsOf(country).find(({ code }) => code === x.region)?.code ?? "",
		weekdays: Array.isArray(x.weekdays)
			? x.weekdays.filter((d): d is number => between(d, 0, 4))
			: [0, 1, 2, 3, 4],
		vacation: isVacation(x.vacation) ? x.vacation : null,
	};
}
