/**
 * The month sheet's arithmetic: what a day owes, what was worked and the balance after
 * it. The product's own is in Python (`api/src/beats/domain/contracts.py`), and this
 * second copy is held to it by `parity.json` in the tests. Two things are its own: a day
 * nobody has confirmed is in no figure, and one contract holds for the whole sheet.
 *
 * Days are the calendar's, "YYYY-MM-DD", counted in UTC so that no clock change moves
 * one. Times are minutes since midnight.
 */
import calendar from "./holidays.json";

export type Off = "vacation" | "sick" | "other";
export type Span = [from: number, to: number];

export interface Times {
	start: number;
	/** At or before `start` when the work went over midnight. */
	end: number;
	breaks: Span[];
}

export interface Day {
	/** Null when nothing was worked. */
	times: Times | null;
	off?: Off;
	/** Half the day off, and half of it owed. */
	half?: boolean;
}

export interface Settings {
	/** Hours in a full week. */
	fullWeek: number;
	percent: number;
	/** The region's code. It was called so when there were cantons alone, and sheets are kept
	 * under that name: "BE" is Bern, and Berlin is "DE-BE". */
	canton: string;
	/** The weekdays usually worked, Monday 0. */
	weekdays: number[];
	usual: Times;
	/** The balance before the sheet's first day, in minutes. */
	opening: number;
	/** The sheet's first month, "YYYY-MM". */
	from: string;
}

export interface Sheet {
	version: 1;
	settings: Settings | null;
	/** The days somebody confirmed or changed. */
	days: Record<string, Day>;
}

export const EMPTY: Sheet = { version: 1, settings: null, days: {} };

interface Region {
	code: string;
	name: string;
	/** The holiday that sets some of its towns apart from the rest, by its place in `names`. */
	with?: number;
	days: Record<string, number | undefined>;
}

export const COUNTRIES = calendar.countries as { code: "CH" | "DE"; regions: Region[] }[];
const REGIONS = new Map(
	COUNTRIES.flatMap(({ regions }) => regions).map((region) => [region.code, region]),
);

export const inGermany = (canton: string) => canton.startsWith("DE-");

/** The region's name, and the holiday it is offered with, in English and in German. */
export function regionOf(code: string): { name: string; extra?: [en: string, de: string] } {
	const region = REGIONS.get(code);
	if (!region) return { name: code };
	const extra = region.with === undefined ? undefined : calendar.names[region.with];
	return { name: region.name, extra: extra as [string, string] | undefined };
}

const DAY_MS = 86_400_000;
const FULL_DAY = 1440;

export const addDays = (day: string, n: number) =>
	new Date(Date.parse(day) + n * DAY_MS).toISOString().slice(0, 10);
export const weekday = (day: string) => (new Date(day).getUTCDay() + 6) % 7;
export const mondayOf = (day: string) => addDays(day, -weekday(day));

export function addMonths(month: string, n: number): string {
	const [year, at] = month.split("-").map(Number);
	return new Date(Date.UTC(year!, at! - 1 + n, 1)).toISOString().slice(0, 7);
}

export function daysOf(month: string): string[] {
	const days: string[] = [];
	for (let day = `${month}-01`; day.startsWith(month); day = addDays(day, 1)) days.push(day);
	return days;
}

/** The holiday's name in English and in German. */
export function holidayOn(canton: string, day: string): [en: string, de: string] | null {
	const at = REGIONS.get(canton)?.days[day];
	return at === undefined ? null : (calendar.names[at] as [string, string]);
}

export function holidaysKnown(month: string): boolean {
	const year = Number(month.slice(0, 4));
	return year >= calendar.first && year <= calendar.last;
}

/** The time after `start`, on the next day when the clock says earlier. */
const after = (start: number, at: number) => (at <= start ? at + FULL_DAY : at);

export function worked({ times }: Day): number {
	if (!times) return 0;
	const { start } = times;
	const end = after(start, times.end);
	let minutes = end - start;
	let counted = start;
	for (const [from, to] of times.breaks
		.map(([a, b]): Span => [a < start ? a + FULL_DAY : a, b < start ? b + FULL_DAY : b])
		.sort((a, b) => a[0] - b[0])) {
		// Two breaks that overlap are one, and one outside the day is none.
		const begins = Math.max(from, counted);
		const ends = Math.min(to, end);
		if (ends > begins) {
			minutes -= ends - begins;
			counted = ends;
		}
	}
	return minutes;
}

/** Whether the contract owes hours on this day before anybody takes it off. */
export const owesOn = (settings: Settings, day: string) =>
	weekday(day) < 5 && !holidayOn(settings.canton, day);

export function owed(settings: Settings, date: string, day?: Day): number {
	if (!owesOn(settings, date)) return 0;
	const base = (settings.fullWeek * 60 * settings.percent) / 100 / 5;
	if (!day?.off) return base;
	return day.half ? base / 2 : 0;
}

/** What a day looks like until somebody says how it was. */
export function planned(settings: Settings, date: string): Day {
	const works = owesOn(settings, date) && settings.weekdays.includes(weekday(date));
	return { times: works ? settings.usual : null };
}

/** The balance at the close of each day of `month`, over every confirmed day since the
 * sheet began. A day still waiting for a word changes nothing. */
export function closes({ settings, days }: Sheet, month: string): Record<string, number> {
	if (!settings) return {};
	let balance = settings.opening;
	const found: Record<string, number> = {};
	for (let at = settings.from; at <= month; at = addMonths(at, 1)) {
		for (const date of daysOf(at)) {
			const day = days[date];
			if (day) balance += worked(day) - owed(settings, date, day);
			if (at === month) found[date] = balance;
		}
	}
	return found;
}

/** The days of the week from `monday` that wait for a word, none later than `today`. */
export function waiting({ settings, days }: Sheet, monday: string, today: string): string[] {
	if (!settings) return [];
	return Array.from({ length: 7 }, (_, i) => addDays(monday, i)).filter(
		(date) =>
			date <= today && date >= `${settings.from}-01` && owesOn(settings, date) && !days[date],
	);
}

export function confirm(sheet: Sheet, dates: string[]): Sheet {
	const { settings } = sheet;
	if (!settings) return sheet;
	const days = { ...sheet.days };
	for (const date of dates) days[date] ??= planned(settings, date);
	return { ...sheet, days };
}

export function setDay(sheet: Sheet, date: string, day: Day | null): Sheet {
	const { [date]: _, ...days } = sheet.days;
	return { ...sheet, days: day ? { ...days, [date]: day } : days };
}

// ── What a backup file or the browser hands back, which may be anything ────────────

const isObject = (x: unknown): x is Record<string, unknown> =>
	typeof x === "object" && x !== null && !Array.isArray(x);
const between = (x: unknown, low: number, high: number): x is number =>
	typeof x === "number" && x >= low && x <= high;
const isTime = (x: unknown) => between(x, 0, FULL_DAY) && Number.isInteger(x);

function isTimes(x: unknown): x is Times {
	return (
		isObject(x) &&
		isTime(x.start) &&
		isTime(x.end) &&
		Array.isArray(x.breaks) &&
		x.breaks.every((b) => Array.isArray(b) && b.length === 2 && b.every(isTime))
	);
}

const isDay = (x: unknown): x is Day =>
	isObject(x) &&
	(x.times === null || isTimes(x.times)) &&
	(x.off === undefined || ["vacation", "sick", "other"].includes(x.off as string)) &&
	(x.half === undefined || typeof x.half === "boolean");

const isSettings = (x: unknown): x is Settings =>
	isObject(x) &&
	between(x.fullWeek, 1, 80) &&
	between(x.percent, 1, 100) &&
	REGIONS.has(x.canton as string) &&
	Array.isArray(x.weekdays) &&
	x.weekdays.every((d) => between(d, 0, 6)) &&
	isTimes(x.usual) &&
	between(x.opening, -600_000, 600_000) &&
	typeof x.from === "string" &&
	/^20\d\d-(0[1-9]|1[0-2])$/.test(x.from);

/** The sheet in a text, or null when it holds none. */
export function readSheet(text: string): Sheet | null {
	try {
		const x: unknown = JSON.parse(text);
		if (!isObject(x) || x.version !== 1 || !isObject(x.days)) return null;
		if (x.settings !== null && !isSettings(x.settings)) return null;
		const dated = Object.entries(x.days).every(
			([date, day]) => /^\d{4}-\d\d-\d\d$/.test(date) && isDay(day),
		);
		return dated ? { version: 1, settings: x.settings, days: x.days as Sheet["days"] } : null;
	} catch {
		return null;
	}
}
