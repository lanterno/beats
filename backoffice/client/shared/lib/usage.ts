/**
 * The People and Results pages' arithmetic and sentences, pure and tested:
 * every bucket of a span filled in (the API sends only the ones something
 * was logged in, and a chart that closed the gaps would draw a quiet quarter
 * as a busy week), the figures the page opens on, and how the rows sort.
 */

import type {
	AccountRow,
	AccountsReport,
	HoursBucket,
	HoursReport,
	HoursUnit,
	OnlyDoor,
	SheetPresses,
} from "@/shared/api/schema";
import { whole } from "./format";

/** The spans a reader can pick per unit, in buckets; the first is the
 * page's default. Each is within the API's bound for the unit
 * (`HOURS_MAX_PERIODS`). */
export const SPANS: Record<HoursUnit, readonly number[]> = {
	day: [30, 90, 365],
	week: [12, 26, 52, 104],
	month: [6, 12, 24, 60],
};

export const UNITS: ReadonlyArray<{ id: HoursUnit; label: string; one: string; many: string }> = [
	{ id: "day", label: "By day", one: "day", many: "days" },
	{ id: "week", label: "By week", one: "week", many: "weeks" },
	{ id: "month", label: "By month", one: "month", many: "months" },
];

const isoDay = (y: number, m: number, d: number): string =>
	new Date(Date.UTC(y, m, d)).toISOString().slice(0, 10);

/** The first day of each of `periods` buckets from `since` (the API's own
 * first bucket), oldest first, so the two agree on where a bucket starts. */
export function bucketDays(since: string, unit: HoursUnit, periods: number): string[] {
	const [y, m, d] = since.split("-").map(Number);
	return Array.from({ length: periods }, (_, i) => {
		if (unit === "month") return isoDay(y, m - 1 + i, 1);
		return isoDay(y, m - 1, d + i * (unit === "week" ? 7 : 1));
	});
}

export interface Drawn {
	day: string;
	value: number;
	sessions: number;
	accounts: number;
}

/** Every bucket of the report's span, the quiet ones at nothing. */
export function everyBucket(
	buckets: ReadonlyArray<HoursBucket>,
	since: string,
	unit: HoursUnit,
	periods: number,
): Drawn[] {
	const by = new Map(buckets.map((b) => [b.period, b]));
	return bucketDays(since, unit, periods).map((day) => {
		const b = by.get(day);
		return { day, value: b?.hours ?? 0, sessions: b?.sessions ?? 0, accounts: b?.accounts ?? 0 };
	});
}

/** 1234.5 → "1,234.5 h"; 0.25 → "0.25 h". Two decimals at most, none
 * trailing. */
export function hoursOf(hours: number): string {
	const rounded = Math.round(hours * 100) / 100;
	return `${rounded.toLocaleString("en-US", { maximumFractionDigits: 2 })} h`;
}

/** The chart's sentence: what was logged over the span and when the most was. */
export function hoursSentence(drawn: Drawn[], unit: HoursUnit): string {
	const spec = UNITS.find((u) => u.id === unit) ?? UNITS[0];
	const span = `${drawn.length} ${drawn.length === 1 ? spec.one : spec.many}`;
	const total = drawn.reduce((sum, d) => sum + d.value, 0);
	if (total === 0) return `Nothing was logged in the last ${span}.`;
	const busiest = drawn.reduce((best, d) => (d.value > best.value ? d : best), drawn[0]);
	const from = unit === "day" ? "on" : "in the one starting";
	return `${hoursOf(total)} logged over the last ${span}. The busiest ${spec.one} was ${from} ${busiest.day}, with ${hoursOf(busiest.value)}.`;
}

/** 3691.6 → "3,692 hours", 12.46 → "12.5 hours": as much as a title needs. */
function inHours(hours: number): string {
	if (hours < 1) return "Less than an hour";
	const shown = hours >= 100 ? Math.round(hours) : Math.round(hours * 10) / 10;
	return `${whole(shown)} ${shown === 1 ? "hour" : "hours"}`;
}

/** The hours' own sentence: the hours and the people of the same 30 days. */
export function hoursHeadline(
	report: Pick<HoursReport, "total_hours" | "hours_last_30d" | "accounts_last_30d">,
): string {
	if (report.total_hours === 0) return "No hours have been logged yet.";
	if (report.hours_last_30d === 0) return "Nobody logged any hours in the last 30 days.";
	const people = report.accounts_last_30d;
	const hours = `${inHours(report.hours_last_30d)} in the last 30 days`;
	// Hours and nobody: an erased member's, which an organisation keeps.
	if (people === 0) return `${hours}.`;
	return `${hours}, by ${whole(people)} ${people === 1 ? "person" : "people"}.`;
}

export type SortKey = "created" | "seen" | "projects" | "sessions";

const stamp = (value: string | null | undefined): number => (value ? Date.parse(value) : -1);

/** Rows by a column, largest or newest first; the API's order is newest
 * created first. Ties keep the API's order. */
export function sortRows(rows: ReadonlyArray<AccountRow>, key: SortKey): AccountRow[] {
	const by: Record<SortKey, (r: AccountRow) => number> = {
		created: (r) => stamp(r.created_at),
		seen: (r) => stamp(r.last_seen_on),
		projects: (r) => r.projects,
		sessions: (r) => r.sessions,
	};
	return rows
		.map((r, i) => ({ r, i }))
		.sort((a, b) => by[key](b.r) - by[key](a.r) || a.i - b.i)
		.map(({ r }) => r);
}

/** How many accounts logged any time last week, Monday to Sunday UTC, off a
 * report of two weeks: the first is last week, whole, and the other this one,
 * so far. A week nothing was logged in has no bucket. */
export function loggedLastWeek(
	report: Pick<HoursReport, "since" | "buckets"> | undefined,
): number | undefined {
	if (!report) return undefined;
	return report.buckets.find((b) => b.period === report.since)?.accounts ?? 0;
}

/** The People page's first sentence: who has an account, and who used it. Not
 * who was seen, which a daemon left running is, nor who came lately, which
 * after a good month is mostly everybody who signed up in it. */
export function peopleHeadline(total: number, lastWeek: number | undefined): string {
	if (total === 0) return "Nobody has an account yet.";
	const have = `${whole(total)} ${total === 1 ? "person has" : "people have"} an account.`;
	if (lastWeek === undefined) return have;
	return `${have} ${lastWeek === 0 ? "Nobody" : whole(lastWeek)} logged time last week.`;
}

/** What the list can be cut down to, from what a row already holds. Who came
 * back or went quiet is not one: that would read each person's working days
 * (docs/backoffice.md § The pages, People). */
export const SHOWN = [
	{ id: "all", label: "Everyone" },
	{ id: "new", label: "New this week" },
	{ id: "unused", label: "No session yet" },
	{ id: "suspended", label: "Suspended" },
] as const;
export type Shown = (typeof SHOWN)[number]["id"];

/** The rows of one of them. A sign-up nobody finished is among everyone and in
 * no other, as it is in no count. */
export function showing(rows: readonly AccountRow[], shown: Shown, now: Date): AccountRow[] {
	const weekAgo = now.getTime() - 7 * 86_400_000;
	const of: Record<Shown, (row: AccountRow) => boolean> = {
		all: () => true,
		new: (row) => row.finished && stamp(row.created_at) >= weekAgo,
		unused: (row) => row.finished && row.sessions === 0,
		suspended: (row) => row.suspended,
	};
	return rows.filter(of[shown]);
}

export const PER_PAGE = 50;

/** One page of a list, by a number out of the address: any that is none of
 * its pages is the nearest that is. */
export function pageOf<T>(rows: readonly T[], asked: number) {
	const pages = Math.max(1, Math.ceil(rows.length / PER_PAGE));
	const page = Math.min(pages, Math.max(1, Math.trunc(asked) || 1));
	return { page, pages, rows: rows.slice((page - 1) * PER_PAGE, page * PER_PAGE) };
}

/** Over the list of everyone: how many it shows, and that a sign-up nobody
 * finished is a row in it and not an account. */
export function everyoneNote({
	total,
	unfinished,
	listed,
}: Pick<AccountsReport, "total" | "unfinished"> & { listed: number }): string {
	const rows = total + unfinished;
	const cut = listed < rows;
	const shown = cut
		? `The newest ${whole(listed)} of ${whole(rows)}.`
		: `All ${whole(total)}, newest first unless you sort them.`;
	if (unfinished === 0) return shown;
	const one = unfinished === 1;
	const what = one
		? "One sign-up nobody finished is"
		: `${whole(unfinished)} sign-ups nobody finished are`;
	return `${shown} ${what} ${cut ? `among the ${whole(rows)}` : "listed too"}, and ${one ? "is" : "are"} in no count.`;
}

/** What a door is called on People, where it is the only one an account has. */
export function doorName({ kind, provider }: Pick<OnlyDoor, "kind" | "provider">): string {
	if (kind === "passkey") return "Passkeys";
	return kind === "address" ? "Codes by email" : `Single sign-on: ${provider}`;
}

/** The API's places (domain/heard_of.py) as a reader says them. */
const PLACES: Record<string, string> = {
	friend: "a friend",
	report: "a report or sheet sent to them",
	work: "work",
	search: "a search",
	assistant: "an AI assistant",
	forum: "a forum or social network",
	article: "an article or video",
	github: "GitHub",
	obsidian: "Obsidian",
	store: "an app store",
	elsewhere: "somewhere else",
};

export const placeName = (place: string): string => PLACES[place] ?? place;

/** A line a week, in the API's order: newest first, the largest leading. */
function byWeek<T extends { week: string }>(rows: readonly T[], say: (row: T) => string) {
	const weeks = new Map<string, string[]>();
	for (const row of rows) weeks.set(row.week, [...(weeks.get(row.week) ?? []), say(row)]);
	return [...weeks].map(([week, said]) => ({ week, said: said.join(", ") }));
}

/** The month sheet's links and languages (domain/presses.py). */
const LINKS: Record<string, string> = {
	account: "to an account",
	german: "want it in German",
	phone: "want it on a phone",
};
const SHEETS: Record<string, string> = { de: "German", en: "English" };

export const pressedByWeek = (rows: readonly SheetPresses[]) =>
	byWeek(rows, ({ presses, link, language }) => {
		const sheet = SHEETS[language] ?? language;
		return `${whole(presses)} ${LINKS[link] ?? link} (${sheet} sheet)`;
	});
