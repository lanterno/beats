/**
 * The rules of logging a past session by hand: where the two times start out, how End
 * follows Start, and what is wrong with a pair of them. The times are local ones as
 * <input type="datetime-local"> has them, 'YYYY-MM-DDTHH:mm', or '' while half typed.
 */

import {
	addIsoDays,
	formatShortDate,
	parseIsoDate,
	startOfDay,
	toIsoDate,
	toLocalDatetimeLocalString,
} from "@/shared/lib";

const HOUR = 60 * 60 * 1000;
const DAY = 24 * HOUR;

export interface LogTimes {
	start: string;
	end: string;
	/** The last day Start had: while it is half typed it has none, and End must not move for that. */
	startDay: string;
	/** Once the person has changed End it stays where they put it. */
	endIsTheirs: boolean;
}

const dayOf = (local: string) => local.split("T")[0];
const instant = (local: string) => new Date(local).getTime();
const moveDays = (local: string, days: number) =>
	`${addIsoDays(dayOf(local), days)}T${local.split("T")[1]}`;

function daysBetween(from: string, to: string): number {
	const [a, b] = [parseIsoDate(from), parseIsoDate(to)];
	return a && b ? Math.round((b.getTime() - a.getTime()) / DAY) : 0;
}

/** A working day on a past `day`; the hour up to now on today, or when no day was chosen. */
export function openingTimes(day: string | undefined, now: Date): LogTimes {
	const today = toIsoDate(now);
	if (day && day < today) {
		return { start: `${day}T09:00`, end: `${day}T17:00`, startDay: day, endIsTheirs: false };
	}
	const hourAgo = new Date(now.getTime() - HOUR);
	// Just after midnight an hour ago is yesterday, which is not the day they chose.
	const from = day && toIsoDate(hourAgo) !== today ? startOfDay(now) : hourAgo;
	return {
		start: toLocalDatetimeLocalString(from),
		end: toLocalDatetimeLocalString(now),
		startDay: toIsoDate(from),
		endIsTheirs: false,
	};
}

/**
 * Start as typed or picked. When its day changes, End goes along by as many days, so a night
 * stays one night. A change of the time alone moves nothing: "from eight until now" is common.
 */
export function withStart(times: LogTimes, start: string): LogTimes {
	if (!start) return { ...times, start };
	const startDay = dayOf(start);
	const days = daysBetween(times.startDay, startDay);
	const follows = days !== 0 && !times.endIsTheirs;
	return { ...times, start, startDay, end: follows ? moveDays(times.end, days) : times.end };
}

export function withEnd(times: LogTimes, end: string): LogTimes {
	return { ...times, end, endIsTheirs: true };
}

/** "end-to-come" may be saved: people fill in a day before it is over. */
export type LogState = "incomplete" | "backwards" | "start-to-come" | "end-to-come" | "fine";

export function readTimes(times: LogTimes, now: number): LogState {
	if (!times.start || !times.end) return "incomplete";
	const [start, end] = [instant(times.start), instant(times.end)];
	if (!(end > start)) return "backwards";
	if (start > now) return "start-to-come";
	return end > now ? "end-to-come" : "fine";
}

/** Its length in minutes, by the instants, so that a night the clocks change in is right. */
export function minutesOf(times: LogTimes): number {
	return (instant(times.end) - instant(times.start)) / 60_000;
}

export interface OverMidnight {
	/** The field to move, and where to: "Sat Dec 26, 21:45". */
	field: "Start" | "End";
	at: string;
	times: LogTimes;
}

/**
 * For an end that is not after its start: the same times as one night, when that is under 24
 * hours. A start on a day that is over is meant, and the end goes on a day. One on today, where
 * it stands until it is changed, goes back a day instead, since what is logged is over.
 */
export function overMidnight(times: LogTimes, now: Date): OverMidnight | null {
	if (readTimes(times, now.getTime()) !== "backwards") return null;
	const meant = times.startDay < toIsoDate(now);
	const start = meant ? times.start : moveDays(times.start, -1);
	const end = meant ? moveDays(times.end, 1) : times.end;
	const length = instant(end) - instant(start);
	if (!(length > 0 && length < DAY)) return null;
	const moved = meant ? end : start;
	return {
		field: meant ? "End" : "Start",
		at: `${formatShortDate(dayOf(moved))}, ${moved.split("T")[1]}`,
		times: { start, end, startDay: dayOf(start), endIsTheirs: true },
	};
}
