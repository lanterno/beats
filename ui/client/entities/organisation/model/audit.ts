/**
 * The audit log in plain words: the particulars of any entry (`auditDetail`),
 * which the organisation's own log shows too, and the whole of an entry about
 * the caller (`/audit/me`): who acted, what they did to the caller's record,
 * and the particulars the API lets a member read. Every phrase reads after "You" as well as after a
 * name, because some acts are the member's own (joining, submitting a
 * month, asking for a day off) and a decider can be their own subject.
 */

import { APP_NAME } from "@/shared/config";
import { formatDate, formatDateOnly, formatTime, hoursText } from "@/shared/lib";
import { ROLE_LABELS } from "./roles";
import { sheetMonthTitle } from "./timesheets";
import type { AuditEvent, MyAuditEvent, OrgRole } from "./types";

/** What happened, as a verb phrase about the caller. */
export const MY_AUDIT_EVENT_WORDS: Record<string, string> = {
	"contract.managed": "wrote your contract",
	"contract.released": "handed your contract back to you",
	"timer.stopped_on_leave": "stopped your timer",
	"contract.holidays": "changed the company holidays on your contract",
	"adjustment.entered": "adjusted your balance",
	"time.entered": "entered time on your timeline",
	"absence.requested": "asked for a day off",
	"absence.approved": "approved your day off",
	"absence.declined": "declined your day off",
	"absence.withdrawn": "withdrew a day-off request",
	"timesheet.submitted": "submitted a timesheet",
	"timesheet.approved": "approved your timesheet",
	"timesheet.changes_requested": "asked for changes to your timesheet",
	"timesheet.reopened": "reopened your approved timesheet",
	"member.role_changed": "changed your role",
	"member.joined": "joined",
	"member.left": "left",
	"member.removed": "removed you",
	"member.requested": "asked to join",
	"request.approved": "let you in",
	"request.declined": "turned down your request to join",
	"project.assigned": "put you on a project",
	"project.unassigned": "took you off a project",
	"project.connected": "connected your project",
};

export interface MyAuditWords {
	/** Who acted: "You", a member's name, the platform or the organisation. */
	who: string;
	/** What they did. */
	what: string;
	/** The project it was on, where there was one. */
	project?: string;
	/** The particulars — a date, a month, hours, a role — where there are any. */
	detail?: string;
}

function text(details: Record<string, unknown>, key: string): string | undefined {
	const value = details[key];
	return typeof value === "string" && value !== "" ? value : undefined;
}

function count(details: Record<string, unknown>, key: string): number | undefined {
	const value = details[key];
	return typeof value === "number" && Number.isFinite(value) ? value : undefined;
}

function role(value: string | undefined): string | undefined {
	return value && value in ROLE_LABELS ? ROLE_LABELS[value as OrgRole] : value;
}

function plural(n: number, one: string, many: string): string {
	return `${n} ${n === 1 ? one : many}`;
}

/** "1 approved month changed by it", where a contract write moved any. */
function monthsMoved(details: Record<string, unknown>): string | undefined {
	const moved = count(details, "superseded_timesheets");
	return moved ? `${plural(moved, "approved month", "approved months")} changed by it` : undefined;
}

/** Which hours the contract counts: `reach` is "own", "all" or the day it begins. */
function reachWords(details: Record<string, unknown>): string | undefined {
	const reach = text(details, "reach");
	if (!reach) return undefined;
	if (reach === "own") return "counts this project's hours alone";
	const from = reach === "all" ? "" : ` from ${formatDateOnly(reach)}`;
	return `counts the hours on all projects${from}`;
}

/** The contract's last day, where the write set one or took it away. */
function endWords(details: Record<string, unknown>): string | undefined {
	const end = text(details, "ended_on");
	if (!end) return undefined;
	return end === "none" ? "no end date any more" : `ends on ${formatDateOnly(end)}`;
}

/** An event nobody has written words for: what it says, but for ids. */
function rawDetail(details: Record<string, unknown>): string | undefined {
	return (
		Object.entries(details)
			.filter(([key, value]) => !key.endsWith("_id") && value !== null && typeof value !== "object")
			.map(([key, value]) => `${key.split("_").join(" ")}: ${String(value)}`)
			.join(" · ") || undefined
	);
}

/** The particulars of an entry: a date, a month, hours, a role, a name. */
export function auditDetail(
	event: Pick<AuditEvent | MyAuditEvent, "event" | "details">,
): string | undefined {
	const d = event.details;
	switch (event.event) {
		case "time.entered":
		case "timer.stopped_on_leave": {
			const start = text(d, "start");
			const end = text(d, "end");
			if (!start || !end) return undefined;
			return `${formatDate(start)}, ${formatTime(start)}–${formatTime(end)}`;
		}
		case "adjustment.entered": {
			const hours = count(d, "hours");
			const day = text(d, "date");
			if (hours === undefined || !day) return undefined;
			const on = `on ${formatDateOnly(day)}`;
			if (d.kind === "reset") return `reset to ${hoursText(hours)} ${on}`;
			if (d.kind === "cap") return `capped at ${hoursText(hours)} ${on}`;
			return `${hours > 0 ? "+" : ""}${hoursText(hours)} ${on}`;
		}
		case "absence.requested":
		case "absence.approved":
		case "absence.declined": {
			const day = text(d, "date");
			return day ? formatDateOnly(day) : undefined;
		}
		case "timesheet.submitted":
		case "timesheet.approved":
		case "timesheet.changes_requested":
		case "timesheet.reopened": {
			const month = text(d, "month");
			if (!month) return undefined;
			const reason = text(d, "reason");
			return reason ? `${sheetMonthTitle(month)} — “${reason}”` : sheetMonthTitle(month);
		}
		case "member.role_changed": {
			const to = role(text(d, "role"));
			const was = role(text(d, "was"));
			if (!to) return undefined;
			return was ? `from ${was} to ${to}` : `to ${to}`;
		}
		case "member.joined": {
			const as = role(text(d, "role"));
			return as ? `as ${as}` : undefined;
		}
		case "contract.managed":
		case "contract.released": {
			const terms = count(d, "terms");
			const parts = [
				terms ? plural(terms, "term", "terms") : undefined,
				reachWords(d),
				endWords(d),
				monthsMoved(d),
			];
			return parts.filter(Boolean).join(" · ") || undefined;
		}
		case "contract.holidays": {
			const year = count(d, "year");
			const changes = (["added", "renamed", "removed"] as const).flatMap((done) => {
				const n = count(d, done);
				return n ? [`${plural(n, "day", "days")} ${done}`] : [];
			});
			const what = [changes.join(", "), year && `in ${year}`].filter(Boolean).join(" ");
			return [what, monthsMoved(d)].filter(Boolean).join(" · ") || undefined;
		}
		case "project.connected": {
			const from = text(d, "shared_from");
			if (!from) return undefined;
			// The day that was chosen; an entry from before that was written has the instant.
			return `shared from ${from.includes("T") ? formatDate(from) : formatDateOnly(from)}`;
		}
		case "member.invited": {
			const to = text(d, "email") ?? "by a link";
			const as = role(text(d, "role"));
			return as ? `${to}, as ${as}` : to;
		}
		case "organisation.closing": {
			const day = text(d, "closes_on");
			return day ? `closes on ${formatDateOnly(day)}` : undefined;
		}
		case "project.merged": {
			const source = text(d, "source");
			const target = text(d, "target");
			if (!source || !target) return undefined;
			// What the merge deleted, which is in no other record.
			const days = Object.values(d.dropped_days ?? {}).reduce<number>(
				(sum, n) => sum + (typeof n === "number" ? n : 0),
				0,
			);
			const sheets = count(d, "dropped_timesheets");
			return [
				`${source} into ${target}`,
				days &&
					`${plural(days, "day off or adjustment", "days off or adjustments")} on both deleted`,
				sheets && `${plural(sheets, "timesheet", "timesheets")} not yet approved deleted`,
			]
				.filter(Boolean)
				.join(" · ");
		}
		case "project.created":
		case "team.created":
		case "team.updated":
			return text(d, "name");
		// These carry the whole form, changed or not, which says nothing.
		case "organisation.updated":
		case "project.updated":
			return undefined;
		default:
			return rawDetail(d);
	}
}

/**
 * The entry in words. `organisation` is the organisation's name, for an act
 * no member made (the system's) or one whose member's name is gone.
 */
export function describeMyAuditEvent(event: MyAuditEvent, organisation: string): MyAuditWords {
	const who = event.byYou
		? "You"
		: event.actorKind === "operator"
			? APP_NAME
			: event.actorKind === "member" && event.actorName
				? event.actorName
				: organisation;
	const words = event.event.split(".").join(" ").split("_").join(" ");
	return {
		who,
		what: MY_AUDIT_EVENT_WORDS[event.event] ?? `recorded “${words}”`,
		project:
			event.projectName ??
			(event.event === "project.connected" ? text(event.details, "name") : undefined),
		detail: auditDetail(event),
	};
}
