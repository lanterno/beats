/**
 * The small rules the organisation pages share: which role may do what,
 * what the roles and week starts are called, how an invite becomes a URL,
 * and what a member's place on a project says about their hours.
 */

import { formatDate, formatDateOnly, formatTime, parseUtcIso } from "@/shared/lib";
import type { OrgRole, WeekStart } from "./types";

const RANK: Record<OrgRole, number> = { member: 0, viewer: 1, manager: 2, admin: 3, owner: 4 };

function roleAtLeast(role: OrgRole, needed: OrgRole): boolean {
	return RANK[role] >= RANK[needed];
}

/** Whether a role runs the organisation: members, projects, invites, settings. */
export function canAdminister(role: OrgRole): boolean {
	return roleAtLeast(role, "admin");
}

export const ROLE_LABELS: Record<OrgRole, string> = {
	owner: "Owner",
	admin: "Admin",
	manager: "Manager",
	viewer: "Viewer",
	member: "Member",
};

/** What each role is for, where one is picked. */
export const ROLE_HINTS: Record<OrgRole, string> = {
	owner: "Runs the organisation; the last one stays",
	admin: "Members, projects, invites and settings",
	manager: "Decides absences and timesheets for their teams",
	viewer: "Reads the record; changes nothing",
	member: "Tracks on assigned projects",
};

/** Whether a role decides absence requests and timesheets (a manager: their teams'). */
export function decides(role: OrgRole): boolean {
	return role === "owner" || role === "admin" || role === "manager";
}

/** Whether a role reads the record at all. */
export function readsRecord(role: OrgRole): boolean {
	return role !== "member";
}

export const WEEK_START_LABELS: Record<WeekStart, string> = {
	monday: "Monday",
	saturday: "Saturday",
	sunday: "Sunday",
};

/** The URL a joiner opens: the join page, on this origin, with the token
 * where the browser sends it to nobody. */
export function inviteUrl(token: string, origin: string = window.location.origin): string {
	return `${origin}/organisations/join#${encodeURIComponent(token)}`;
}

/**
 * "since Mar 4, 2026" — the day a member was put on a project, or the one they
 * shared from when they connected it, in the reader's own zone. It says how
 * long they have been on it and never what is shared: on an ordinary
 * assignment a day logged from before it is shared as well.
 */
export function describeShareFrom(sharedFrom: string): string {
	return `since ${formatDate(sharedFrom)}`;
}

/**
 * Which of a member's hours on a project its organisation reads, told to the
 * member (decision 7): all of them, unless they connected the project and kept
 * back what was before. `earlierToo` is whether it reads some from before all the
 * same, as after a merge; left out while that is not known, and then not said.
 */
export function describeHoursSeen(
	{ privateBefore, privateBeforeAt }: { privateBefore?: string; privateBeforeAt?: string },
	earlierToo?: boolean,
): string {
	if (!privateBefore) return "every hour you log on it, earlier days included";
	const since = `your hours on it since ${describeKeptUntil(privateBefore, privateBeforeAt)}`;
	if (earlierToo === undefined) return since;
	return earlierToo
		? `${since}, and those from before that were already its record`
		: `${since}, and nothing from before`;
}

/**
 * The day shared from, with the time where it was shared from the middle of it:
 * that day's earlier hours were kept back. A day starts on a whole minute in
 * every timezone, and the moment of a click practically never is one.
 */
function describeKeptUntil(day: string, at: string | undefined): string {
	const instant = at ? parseUtcIso(at) : undefined;
	return at && instant && instant.getTime() % 60_000 !== 0
		? `${formatDate(at)} at ${formatTime(at)}`
		: formatDateOnly(day);
}
