/**
 * The audit log's entries about the caller in plain words (`/audit/me`):
 * who acted, what they did to the caller's record, and the particulars the
 * API lets a member read. Every phrase reads after "You" as well as after a
 * name, because some acts are the member's own (joining, submitting a
 * month, asking for a day off) and a decider can be their own subject.
 */

import { APP_NAME } from "@/shared/config";
import { formatDate, formatDateOnly, formatTime, hoursText } from "@/shared/lib";
import { ROLE_LABELS } from "./roles";
import { sheetMonthTitle } from "./timesheets";
import type { MyAuditEvent, OrgRole } from "./types";

/** What happened, as a verb phrase about the caller. */
export const MY_AUDIT_EVENT_WORDS: Record<string, string> = {
	"contract.managed": "wrote your contract",
	"contract.released": "handed your contract back to you",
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

function detailOf(event: MyAuditEvent): string | undefined {
	const d = event.details;
	switch (event.event) {
		case "time.entered": {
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
			const parts = [terms ? plural(terms, "term", "terms") : undefined, monthsMoved(d)];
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
			return from ? `shared from ${formatDateOnly(from)}` : undefined;
		}
		default:
			return undefined;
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
		detail: detailOf(event),
	};
}
