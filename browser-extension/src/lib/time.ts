/**
 * Days, weeks and durations. An instant is milliseconds since the epoch; a day
 * is the local "YYYY-MM-DD", and a session belongs to the day it started on, as
 * everywhere else in the product.
 */

const pad = (n: number) => String(n).padStart(2, "0");

/** The local day an instant falls on. */
export function dayOf(at: number): string {
	const d = new Date(at);
	return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

/** The local instant a day begins at, `offset` days from the one `at` is on. */
export function startOfDay(at: number, offset = 0): number {
	const d = new Date(at);
	// By the calendar, not by adding 24 hours: two days a year are 23 and 25.
	return new Date(d.getFullYear(), d.getMonth(), d.getDate() + offset).getTime();
}

/** The seven days of the week `at` is in, or of one `back` before it, Monday first. */
export function weekOf(at: number, back = 0): string[] {
	const sinceMonday = (new Date(at).getDay() + 6) % 7;
	return Array.from({ length: 7 }, (_, i) => dayOf(startOfDay(at, i - sinceMonday - 7 * back)));
}

export function minutesBetween(start: number, end: number): number {
	return Math.max(0, end - start) / 60_000;
}

/** "0:05:09", "12:40:00": the running timer. */
export function clock(ms: number): string {
	const s = Math.max(0, Math.floor(ms / 1000));
	return `${Math.floor(s / 3600)}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}`;
}

/** "45m", "2h", "2h 5m". */
export function duration(minutes: number): string {
	const total = Math.round(minutes);
	const h = Math.floor(total / 60);
	const m = total % 60;
	if (h === 0) return `${m}m`;
	return m === 0 ? `${h}h` : `${h}h ${m}m`;
}

/** The timer in the four characters a toolbar badge has: "7m", "1:05", "12h". */
export function badge(ms: number): string {
	const minutes = Math.floor(Math.max(0, ms) / 60_000);
	if (minutes < 60) return `${minutes}m`;
	const h = Math.floor(minutes / 60);
	return h < 10 ? `${h}:${pad(minutes % 60)}` : `${h}h`;
}

/** The time of day, as the person's own locale writes it. */
export function timeOfDay(at: number): string {
	return new Date(at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

/** The time of day, seen `from` another instant: with its weekday when that is another day. */
export function timeFrom(from: number, at: number): string {
	if (dayOf(from) === dayOf(at)) return timeOfDay(at);
	return `${new Date(at).toLocaleDateString([], { weekday: "short" })} ${timeOfDay(at)}`;
}

/** An instant the API sent. It writes UTC, sometimes without saying so. */
export function parseInstant(iso: string): number {
	return Date.parse(/(Z|[+-]\d{2}:?\d{2})$/.test(iso) ? iso : `${iso}Z`);
}
