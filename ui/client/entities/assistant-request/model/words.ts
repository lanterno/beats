/**
 * What an assistant asks for, in words: a line for the lists that lead to the
 * page it is decided on, and the pieces that page is made of.
 */
import {
	calculateDurationMinutes,
	formatDuration,
	formatShortDate,
	formatTime,
	longDate,
	parseUtcIso,
	toIsoDate,
} from "@/shared/lib";
import type { ChangeAsked } from "./types";

/** The calendar day an instant falls on, on the person's clock. */
export function dayOf(at: string): string {
	return toIsoDate(parseUtcIso(at));
}

/**
 * "09:00 AM → 11:30 AM", naming the day of an end that is not on `day`:
 * "11:00 PM → 01:00 AM on Tue Dec 15". No end is the running timer.
 */
export function spanText(day: string, start: string, end: string | undefined): string {
	const time = (at: string) =>
		dayOf(at) === day ? formatTime(at) : `${formatTime(at)} on ${formatShortDate(dayOf(at))}`;
	return end ? `${time(start)} → ${time(end)}` : `${time(start)} → now`;
}

export function lengthText(start: string, end: string): string {
	return formatDuration(calculateDurationMinutes(start, end));
}

/** "a day off", "half a day off", "3 days off", "3 half days off". */
export function daysOffText({ days, halfDay }: { days: string[]; halfDay: boolean }): string {
	if (days.length === 1) return halfDay ? "half a day off" : "a day off";
	return `${days.length} ${halfDay ? "half days" : "days"} off`;
}

/** To follow "asks to": "add a session on Acme". */
export function describeAsked(change: ChangeAsked, nameOf: (projectId: string) => string): string {
	switch (change.kind) {
		case "session":
			return `add a session on ${nameOf(change.projectIds[0])}`;
		case "days-off":
			return `mark ${daysOffText(change)} on ${nameOf(change.projectIds[0])}`;
		case "plan":
			return change.targets.length === 1
				? `set a week's target for ${nameOf(change.projectIds[0])}`
				: `set a week's targets for ${change.targets.length} projects`;
		case "unknown":
			return "make a change";
	}
}

/** When it is about, in a line; null for a change this release cannot show. */
export function describeWhenAsked(change: ChangeAsked): string | null {
	switch (change.kind) {
		case "session": {
			const day = dayOf(change.start);
			return `${longDate(day)}, ${spanText(day, change.start, change.end)} (${lengthText(change.start, change.end)})`;
		}
		case "days-off": {
			const [first, last] = [change.days[0], change.days[change.days.length - 1]];
			return first === last ? longDate(first) : `${longDate(first)} – ${longDate(last)}`;
		}
		case "plan":
			return `The week of ${longDate(change.weekOf)}`;
		case "unknown":
			return null;
	}
}

/** Where the change shows once it is written, with the words of the link. */
export function whereItShows(
	change: ChangeAsked,
	thisMonday: string,
): { to: string; label: string } | null {
	const week = (projectId: string, day: string) => `/project/${projectId}?week=${day}`;
	switch (change.kind) {
		case "session":
			return { to: week(change.projectIds[0], dayOf(change.start)), label: "Open the week" };
		case "days-off":
			return { to: week(change.projectIds[0], change.days[0]), label: "Open the week" };
		case "plan":
			// The plan page is this week's. Another week's target is on its project's page.
			return change.weekOf === thisMonday
				? { to: "/plan", label: "Open the plan" }
				: { to: week(change.projectIds[0], change.weekOf), label: "Open the week" };
		case "unknown":
			return null;
	}
}
