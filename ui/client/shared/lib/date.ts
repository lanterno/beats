/**
 * Date and time utilities
 * All date handling follows UTC-first principle: API sends UTC, we display in local timezone.
 */

/** Return a new Date set to midnight (00:00:00.000) of the same calendar day. */
export function startOfDay(d: Date = new Date()): Date {
	const copy = new Date(d);
	copy.setHours(0, 0, 0, 0);
	return copy;
}

/**
 * Parse an ISO string from the API as UTC (append Z if no timezone).
 * Use when the API sends UTC timestamps; ensures correct instant for comparison and local display.
 */
export function parseUtcIso(iso: string): Date {
	if (!iso || typeof iso !== "string") return new Date(NaN);
	const hasTimezone = iso.endsWith("Z") || /[+-]\d{2}:\d{2}$/.test(iso) || /[+-]\d{4}$/.test(iso);
	const normalized = hasTimezone ? iso : `${iso.replace(/\.\d+$/, "")}Z`;
	return new Date(normalized);
}

/**
 * Format a date for display in the user's local timezone (e.g., "Dec 11, 2024").
 * In English like the text around it, whatever the browser's language.
 */
export function formatDate(dateString: string): string {
	const date = parseUtcIso(dateString);
	return date.toLocaleDateString("en-US", {
		month: "short",
		day: "numeric",
		year: "numeric",
	});
}

/**
 * Format a bare 'YYYY-MM-DD' as the literal calendar day it names, with no
 * timezone translation. Use this for fields the API treats as date-only
 * (a Monday-of-week, an effective_from boundary, a planned-day key) — running
 * those through formatDate would parse them as UTC midnight, then shift them
 * to the previous day for any user west of UTC.
 *
 * Returns a fallback ('—' by default) when the string isn't a parseable
 * 'YYYY-MM-DD'. Does NOT accept full ISO timestamps — those still belong in
 * formatDate / parseUtcIso.
 */
export function formatDateOnly(yyyyMmDd: string | null | undefined, fallback = "—"): string {
	if (!yyyyMmDd || typeof yyyyMmDd !== "string") return fallback;
	const m = yyyyMmDd.match(/^(\d{4})-(\d{2})-(\d{2})$/);
	if (!m) return fallback;
	const [, y, mo, d] = m;
	const date = new Date(Number(y), Number(mo) - 1, Number(d), 12, 0, 0, 0);
	if (Number.isNaN(date.getTime())) return fallback;
	return date.toLocaleDateString("en-US", {
		month: "short",
		day: "numeric",
		year: "numeric",
	});
}

/**
 * The browser's IANA timezone (e.g. "Europe/Zurich"). Sent as `tz=` to every
 * route that buckets by local day, so the API's calendar is the user's.
 */
export function browserTimeZone(): string {
	return Intl.DateTimeFormat().resolvedOptions().timeZone;
}

/**
 * The local calendar day a Date falls on, as 'YYYY-MM-DD' — the inverse of
 * parseIsoDate. For fields the API treats as date-only (an effective_from,
 * an absence date): toISOString() would name the UTC day instead, which is
 * yesterday for an evening user east of Greenwich.
 */
export function toIsoDate(d: Date): string {
	const y = String(d.getFullYear()).padStart(4, "0");
	const m = String(d.getMonth() + 1).padStart(2, "0");
	const day = String(d.getDate()).padStart(2, "0");
	return `${y}-${m}-${day}`;
}

/** The calendar day of an instant in an IANA timezone; the browser's for one it does not know. */
export function isoDayIn(timezone: string, at: Date): string {
	try {
		// en-CA formats as YYYY-MM-DD.
		return at.toLocaleDateString("en-CA", { timeZone: timezone });
	} catch {
		return toIsoDate(at);
	}
}

/** Today's local calendar day as 'YYYY-MM-DD'. */
export function todayIso(): string {
	return toIsoDate(new Date());
}

/**
 * Parse a bare 'YYYY-MM-DD' as local noon of that day, so adding days or
 * months to the result never lands on the wrong side of a DST change.
 * null when the string is not a 'YYYY-MM-DD'.
 */
export function parseIsoDate(yyyyMmDd: string | null | undefined): Date | null {
	if (!yyyyMmDd || typeof yyyyMmDd !== "string") return null;
	const m = yyyyMmDd.match(/^(\d{4})-(\d{2})-(\d{2})$/);
	if (!m) return null;
	const [, y, mo, d] = m;
	const date = new Date(2000, 0, 1, 12, 0, 0, 0);
	// Not through the constructor, which reads the years 0 to 99 as 1900 to 1999.
	date.setFullYear(Number(y), Number(mo) - 1, Number(d));
	return Number.isNaN(date.getTime()) ? null : date;
}

/**
 * A 'YYYY-MM-DD' moved by whole days — the day after a Sunday is the next
 * Monday whatever the clock did in between. Noon-anchored via parseIsoDate,
 * so a DST change on the way cannot land the result on the wrong day.
 */
export function addIsoDays(yyyyMmDd: string, days: number): string {
	const d = parseIsoDate(yyyyMmDd);
	if (!d) return yyyyMmDd;
	d.setDate(d.getDate() + days);
	return toIsoDate(d);
}

/**
 * The earlier of two 'YYYY-MM-DD's. The format orders as text, so this is a
 * string comparison: Math.min would read the dates as NaN.
 */
export function earlierIso(a: string, b: string): string {
	return a < b ? a : b;
}

/** The later of two 'YYYY-MM-DD's; see earlierIso. */
export function laterIso(a: string, b: string): string {
	return a > b ? a : b;
}

/** The Monday of the ISO week a 'YYYY-MM-DD' falls in, as 'YYYY-MM-DD'. */
export function mondayOfIso(yyyyMmDd: string): string {
	const d = parseIsoDate(yyyyMmDd);
	if (!d) return yyyyMmDd;
	return addIsoDays(yyyyMmDd, -((d.getDay() + 6) % 7));
}

/**
 * Format a time for display in the user's local timezone: "14:30", the 24 h clock,
 * which the whole app writes, whatever the browser's language (docs/project-page.md).
 */
export function formatTime(dateString: string): string {
	const date = parseUtcIso(dateString);
	return date.toLocaleTimeString("en-US", {
		hour: "2-digit",
		minute: "2-digit",
		hourCycle: "h23",
	});
}

/**
 * "today at 14:03", "yesterday at …", "Dec 3, 2026 at …", on the person's
 * clock: `time` writes the hour, for a page that writes its hours another way.
 */
export function describeWhen(at: string, time: (at: string) => string = formatTime): string {
	const day = toIsoDate(parseUtcIso(at));
	const today = todayIso();
	const words =
		day === today ? "today" : day === addIsoDays(today, -1) ? "yesterday" : formatDate(at);
	return `${words} at ${time(at)}`;
}

/**
 * Format a Date as "YYYY-MM-DDTHH:mm" in local time for <input type="datetime-local">.
 * The year always has four digits: while one is typed it is 2, then 20, and the input
 * empties itself on a shorter one.
 */
export function toLocalDatetimeLocalString(date: Date): string {
	const y = String(date.getFullYear()).padStart(4, "0");
	const m = String(date.getMonth() + 1).padStart(2, "0");
	const d = String(date.getDate()).padStart(2, "0");
	const h = String(date.getHours()).padStart(2, "0");
	const min = String(date.getMinutes()).padStart(2, "0");
	return `${y}-${m}-${d}T${h}:${min}`;
}

/**
 * Get start and end of current week (Monday to Sunday)
 */
export function getCurrentWeekRange(): { start: Date; end: Date } {
	return getWeekRange(0);
}

/**
 * Get start (Monday 00:00) and end (Sunday 23:59:59) of a week.
 * @param weekOffset 0 = current week, -1 = last week, 1 = next week, etc.
 */
export function getWeekRange(weekOffset: number): { start: Date; end: Date } {
	const now = new Date();
	const day = now.getDay();
	const diff = now.getDate() - day + (day === 0 ? -6 : 1);
	const monday = new Date(now);
	monday.setDate(diff + weekOffset * 7);
	monday.setHours(0, 0, 0, 0);

	const sunday = new Date(monday);
	sunday.setDate(monday.getDate() + 6);
	sunday.setHours(23, 59, 59, 999);

	return { start: monday, end: sunday };
}

export function getDayName(date: Date, format: "short" | "long" = "short"): string {
	return date.toLocaleDateString("en-US", { weekday: format });
}

export function formatDateShort(date: Date): string {
	return date.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

/**
 * "Mon Aug 3, 2026" for a bare 'YYYY-MM-DD'. The weekday is always there, so a
 * mid-week date says which. A malformed date falls to the epoch rather than
 * throwing mid-render.
 */
export function longDate(yyyyMmDd: string): string {
	const d = parseIsoDate(yyyyMmDd) ?? new Date(0);
	return `${getDayName(d)} ${formatDateShort(d)}, ${d.getFullYear()}`;
}

/** "Tue Aug 18"; see longDate. */
export function formatShortDate(yyyyMmDd: string): string {
	const d = parseIsoDate(yyyyMmDd) ?? new Date(0);
	return `${getDayName(d)} ${formatDateShort(d)}`;
}

/** Whether a bare 'YYYY-MM-DD' is a Monday to Friday. */
export function isWeekdayIso(yyyyMmDd: string): boolean {
	const dow = (parseIsoDate(yyyyMmDd) ?? new Date(0)).getDay();
	return dow >= 1 && dow <= 5;
}

/**
 * Get the Monday of the week that is `weeksAgo` weeks before the current week.
 */
export function getMondayOfWeeksAgo(weeksAgo: number): Date {
	const { start } = getCurrentWeekRange();
	const d = new Date(start);
	d.setDate(start.getDate() - 7 * weeksAgo);
	return d;
}

/**
 * Get ISO week number (1–53) for a date. Week starts on Monday.
 */
export function getISOWeek(date: Date): number {
	const d = new Date(date);
	d.setHours(0, 0, 0, 0);
	d.setDate(d.getDate() + 4 - (d.getDay() || 7));
	const yearStart = new Date(d.getFullYear(), 0, 1);
	return Math.ceil(((d.getTime() - yearStart.getTime()) / 86400000 + 1) / 7);
}
