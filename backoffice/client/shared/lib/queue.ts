/**
 * The queue's rules, apart from Today so they can be tested: which bucket a
 * row is in, how its due date reads, and what each kind of row says and
 * links to. The API answers ids and dates only (`GET /api/operator/queue`);
 * every word here is the control plane's own.
 */

import type { QueueRow } from "@/shared/api/schema";
import { CONTROLS, type ControlName } from "@/shared/commands";
import { minuteOf } from "./format";

export type Bucket = "overdue" | "today" | "later";

const DAY = 24 * 60 * 60 * 1000;

/** How long past its time a job may be and still simply be next: the runner
 * takes what is due every 15 minutes (terraform/operator.tf). */
const TICKS = 30 * 60 * 1000;

/** Whether a job's time came and nothing carried it out: the runner stopped,
 * or its run died. In its window a job needs nothing; this one does. */
export function isLate(runAfter: string, now: Date): boolean {
	return Date.parse(runAfter) + TICKS < now.getTime();
}

type Dated = Pick<QueueRow, "since" | "due"> & Partial<Pick<QueueRow, "kind">>;

/**
 * A row with no stored date (an ownerless organisation, a coach cap in reach)
 * is due when it was read, so it is "today" rather than overdue: nothing says
 * how long it has been true. A dated row is overdue once its due instant has
 * passed, today if it falls before the next UTC midnight, and later after.
 */
export function bucketOf(row: Dated, now: Date): Bucket {
	if (!row.since) return "today";
	const due = Date.parse(row.due);
	if (row.kind === "job_queued" ? isLate(row.due, now) : due < now.getTime()) return "overdue";
	const midnight = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate() + 1);
	return due < midnight ? "today" : "later";
}

/** "Overdue 3 d", "Overdue 2 h", "Today", "5 days left". */
export function dueLabel(row: Dated, now: Date): string {
	const bucket = bucketOf(row, now);
	if (bucket === "today") return "Today";
	const gap = Math.abs(Date.parse(row.due) - now.getTime());
	if (bucket === "overdue") {
		return gap >= DAY
			? `Overdue ${Math.floor(gap / DAY)} d`
			: `Overdue ${Math.max(1, Math.floor(gap / (DAY / 24)))} h`;
	}
	const days = Math.ceil(gap / DAY);
	return days === 1 ? "1 day left" : `${days} days left`;
}

interface Kind {
	/** The row's sentence, given its subject and count. */
	title: (row: QueueRow) => string;
	/** The column under "Kind". */
	label: string;
	why: string;
	next: string;
	to: (row: QueueRow) => string;
	/** The runbook it fits, by id (shared/runbooks.ts). */
	runbook: string;
}

const short = (id: string) => id.slice(-6);

/** The organisation a row is about, by its name. */
const org = (row: QueueRow): string => row.organisation || `Organisation ${short(row.subject_id)}`;

/** What a job does, and to which organisation. Never to whose account: a page
 * of the queue names no person. */
export function jobName({ command, organisation }: Pick<QueueRow, "command" | "organisation">) {
	if (command === "account.erase") return "The erasure of an account";
	if (command === "organisation.delete") {
		return `The deletion of ${organisation || "an organisation"}`;
	}
	if (command === "retention.purge") {
		return `The purge of ${organisation ? `${organisation}'s ` : ""}old records`;
	}
	return "A job";
}

/** "Coach is", "Sign-ups are": a control's title and the verb it takes. */
function controlIs(name: string): string {
	const control = CONTROLS[name as ControlName];
	if (!control) return `${name} is`;
	return `${control.title} ${control.plural ? "are" : "is"}`;
}

export const KINDS: Record<QueueRow["kind"], Kind> = {
	organisation_without_owner: {
		title: (row) => `${org(row)} has no owner`,
		label: "Organisation",
		why: "Nobody can manage its members or close it. You can step in only when the organisation asks.",
		next: "Open the organisation",
		to: (row) => `/organisations/${row.subject_id}`,
		runbook: "organisation-owner",
	},
	organisation_all_owners_suspended: {
		title: (row) => `Every owner of ${org(row)} is suspended`,
		label: "Organisation",
		why: "Its owners are there but cannot sign in, so in practice nobody manages it.",
		next: "Open the organisation",
		to: (row) => `/organisations/${row.subject_id}`,
		runbook: "organisation-owners-suspended",
	},
	job_failed: {
		title: (row) => `${jobName(row)} failed three times`,
		label: "Job",
		why: "It gave up after its third attempt and will not try again. Read its last error, then queue the command again or leave it.",
		next: "Open the job queue",
		to: () => "/jobs",
		runbook: "job-failed",
	},
	job_queued: {
		title: (row) => `${jobName(row)} is waiting out its window`,
		label: "Job",
		why: "It runs when its window ends. Until then it can still be cancelled, which is the reason the window exists.",
		next: "Open the job queue",
		to: () => "/jobs",
		runbook: "job-waiting",
	},
	approvals_superseded: {
		title: (row) =>
			`${row.count === 1 ? "An approved month was" : `${row.count} approved months were`} superseded at ${org(row)}`,
		label: "Organisation",
		why: "A contract change moved figures inside an approved month. The organisation reopens it; this only says it has not, yet. No member is named here.",
		next: "Open the organisation",
		to: (row) => `/organisations/${row.subject_id}`,
		runbook: "organisation-waiting",
	},
	absence_requests_pending: {
		title: (row) =>
			`${row.count === 1 ? "An absence request is" : `${row.count} absence requests are`} waiting at ${org(row)}`,
		label: "Organisation",
		why: "Nobody there has decided them. Usually a decider is away; the organisation answers, not you. No member is named here.",
		next: "Open the organisation",
		to: (row) => `/organisations/${row.subject_id}`,
		runbook: "organisation-waiting",
	},
	control_paused: {
		title: (row) => `${controlIs(row.subject_id)} paused for everyone`,
		label: "Control",
		why: "You, or another operator, paused it on purpose. It lifts itself at the instant shown; clear it sooner from Limits and abuse.",
		next: "Open limits and abuse",
		to: () => "/trust",
		runbook: "control-paused",
	},
	control_slowed: {
		title: (row) => `${controlIs(row.subject_id)} slowed for everyone`,
		label: "Control",
		why: "New accounts past the ceiling an hour are refused, from anywhere; nobody with an account is kept out. It lifts itself at the instant shown; clear it sooner from Limits and abuse.",
		next: "Open limits and abuse",
		to: () => "/trust",
		runbook: "control-paused",
	},
	control_slowed_network: {
		title: (row) =>
			row.count === 1
				? "Sign-ups from one network are slowed"
				: `Sign-ups from ${row.count} networks are slowed`,
		label: "Control",
		why: "Each network has its own ceiling an hour; everyone else signs up as usual, and nobody with an account is kept out. Each lifts itself by UTC midnight at the latest; the date shown is the soonest.",
		next: "Open limits and abuse",
		to: () => "/trust",
		runbook: "control-paused",
	},
	erasure_request_open: {
		title: (row) => `Erasure request ${short(row.subject_id)} has nothing queued`,
		label: "Privacy",
		why: "The law gives one month from the day the request arrived, and the clock runs from the mail, not from when a job is queued. Queue the erasure, or close the request if there is no account.",
		next: "Open privacy and compliance",
		to: () => "/compliance",
		runbook: "erasure-request",
	},
	account_near_coach_cap: {
		title: (row) => `Account ${short(row.subject_id)} has used 80% or more of its coach cap`,
		label: "Cost",
		why: "The coach stops for them once it is spent, until the month turns. The account's page says how much is left. Decide whether that is what you want.",
		next: "Open the account",
		to: (row) => `/accounts/${row.subject_id}`,
		runbook: "coach-cap",
	},
	coach_near_ceiling: {
		title: () => "The coach has used 80% or more of what everybody may cost this month",
		label: "Cost",
		why: "Past the ceiling he stops for everyone until the 1st. Raise it if these are people using him; if a few accounts are far above the rest, lower those instead.",
		next: "Open limits and abuse",
		to: () => "/trust",
		runbook: "many-people",
	},
	database_near_storage_limit: {
		title: () => "The database has used 80% or more of its storage limit",
		label: "Capacity",
		why: "Atlas counts the documents uncompressed with their indexes against the cluster's limit, and does not say what a free cluster does once it is past it. Move to a larger tier before then.",
		next: "Open capacity and cost",
		to: () => "/capacity",
		runbook: "database-limit",
	},
};

/** A queued job past its time, which is another story than one in its window. */
const LATE: Pick<Kind, "title" | "why" | "runbook"> = {
	title: (row) => `${jobName(row)} was to run at ${minuteOf(row.due)} UTC and is not done`,
	why: "Its window is over, and the job runner takes what is due every 15 minutes. So the runner has stopped, or its run of this job died: look at the runs of beats-operator-jobs in Cloud Run. Nothing else that waits will run either while it has stopped.",
	runbook: "job-late",
};

/** What a row says, by its kind and, for a job, by the time. */
export function kindOf(row: QueueRow, now: Date): Kind {
	const kind = KINDS[row.kind];
	return row.kind === "job_queued" && isLate(row.due, now) ? { ...kind, ...LATE } : kind;
}

/** The kinds that are the operator's to act on. The others are somebody
 * else's to settle, or a brake that lifts itself. */
const YOURS: ReadonlySet<QueueRow["kind"]> = new Set([
	"job_failed",
	"erasure_request_open",
	"account_near_coach_cap",
	"coach_near_ceiling",
	"database_near_storage_limit",
]);

/** What is the operator's to do, which the sentence, the list and the badge
 * on Today all count. A job past its time is, since its runner stopped. */
export const yours = (rows: readonly QueueRow[], now: Date): QueueRow[] =>
	rows.filter((row) => YOURS.has(row.kind) || (row.kind === "job_queued" && isLate(row.due, now)));

/** The rest: a job in its window among them, which can still be stopped. */
export const worthKnowing = (rows: readonly QueueRow[], now: Date): QueueRow[] => {
	const own = new Set(yours(rows, now));
	return rows.filter((row) => !own.has(row));
};

/** The jobs on the queue, for the badge of the page that lists them. */
export const jobsOn = (rows: readonly QueueRow[]): number =>
	rows.filter((row) => row.kind === "job_queued" || row.kind === "job_failed").length;
