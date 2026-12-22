/**
 * Today's sentence (docs/backoffice.md § The pages, Today), apart from the
 * page so it can be tested. In this order: what is wrong, in its figures; a
 * check that did not answer, by name; what the queue holds; and only then that
 * nothing needs anybody.
 *
 * That last one is said only while every check behind it has answered in the
 * last two minutes. A page that says all is well when it does not know is
 * worse than one that says nothing.
 */

import type {
	DeployStateReport,
	HealthReport,
	PublicStatus,
	QueueRow,
	ReleasesReport,
} from "@/shared/api/schema";
import { minuteOf, whole } from "./format";
import { healthHeadline, percent } from "./health";
import { bucketOf, dueLabel, kindOf, needing, waitingOut } from "./queue";
import { isBad, rerunAdvice, short } from "./releases";

/** One read behind the sentence, as TanStack Query holds it. */
export interface Check<T> {
	data: T | undefined;
	/** When `data` came, and when a try last failed, in ms; 0 for never. */
	dataUpdatedAt: number;
	errorUpdatedAt: number;
	isError: boolean;
	/** `paused` is TanStack's word for a read that waits for the network. */
	fetchStatus: "fetching" | "paused" | "idle";
}

export interface Checks {
	health: Check<HealthReport>;
	deploy: Check<DeployStateReport>;
	releases: Check<ReleasesReport>;
	status: Check<PublicStatus>;
	queue: Check<QueueRow[]>;
}

export interface Said {
	/** What it is about: something wrong, a check that did not answer, the
	 * checks still being read, the queue, or nothing at all. */
	about: "trouble" | "silence" | "reading" | "queue" | "nothing";
	title: string;
	lead: string;
	/** The runbook that says what to do, by id, where there is one. */
	runbook?: string;
}

/** How old an answer may be and still count; each is read once a minute. */
const FRESH = 2 * 60_000;

/** The lines the owner is paged at (terraform/alerts.tf), read here over the
 * hour the figures cover: more than this share failing, and at least this many. */
const ERROR_SHARE = 0.02;
const ERRORS = 3;
const SLOW_MS = 5_000;

const NAMES: Record<keyof Checks, string> = {
	health: "live health",
	deploy: "the newest release",
	releases: "Cloud Build",
	status: "the status page",
	queue: "the work queue",
};
const CHECKS = Object.keys(NAMES) as Array<keyof Checks>;

/** "a", "a and b", "a, b and c". */
const listed = (names: string[]): string =>
	names.length < 2
		? names.join("")
		: `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;

type Standing = "answered" | "reading" | "silent" | "offline";

function standing(check: Check<unknown>, now: Date): Standing {
	// Either way: an answer from the future is one from before the clock was set
	// back, of no known age.
	if (Math.abs(now.getTime() - check.dataUpdatedAt) <= FRESH) return "answered";
	if (check.fetchStatus === "paused") return "offline";
	// A first read being tried again is no longer an error to TanStack.
	if (check.isError || check.errorUpdatedAt > check.dataUpdatedAt) return "silent";
	return "reading";
}

/** The checks whose answer, if there is one, is that they do not know. */
function unknowing({ health, deploy, releases, status }: Checks): ReadonlySet<keyof Checks> {
	const unknown = new Set<keyof Checks>();
	const figures = health.data?.state === "live" ? health.data.figures : null;
	// The uptime checks alone make requests all hour, so no share of failed ones
	// is a figure that was not read, and not an hour in which nobody called.
	if (typeof figures?.availability !== "number" || typeof figures.error_share !== "number")
		unknown.add("health");
	if (deploy.data?.state !== "live" || !deploy.data.deploy?.newest) unknown.add("deploy");
	if (!releases.data?.builds.length || releases.data.unavailable?.includes("builds"))
		unknown.add("releases");
	// A deployment with no status page has nothing to ask.
	if (status.data?.available && status.data.problem === "unreachable") unknown.add("status");
	return unknown;
}

interface Trouble {
	/** The check that said so. */
	by: keyof Checks;
	title: string;
	/** What else is known of it. */
	more?: string;
	runbook?: string;
}

const TOLD: Record<string, string> = {
	degraded: "that something is degraded",
	outage: "of an outage",
	maintenance: "of maintenance",
};

/** What is wrong, the worst first, off the last answer of each check. A build
 * the freeze held back is wrong once there is no freeze: `frozen` is undefined
 * for as long as nobody has said. */
function troubles(
	{ health, deploy, releases, status }: Checks,
	frozen: boolean | undefined,
): Trouble[] {
	const found: Trouble[] = [];
	const figures = health.data?.figures;
	if (health.data && figures) {
		const by = "health";
		for (const { host, places } of figures.hosts_down ?? [])
			found.push({
				by,
				title: `${host} is failing its uptime checks.`,
				more: `${places} of the places it is tried from could not reach it.`,
				runbook: "uptime",
			});
		if ((figures.error_share ?? 0) > ERROR_SHARE && (figures.errors ?? 0) >= ERRORS)
			found.push({
				by,
				title: `${percent(figures.error_share, 1)} of requests failed in the last hour.`,
				runbook: "api-5xx",
			});
		const slowest = figures.p95_latency_ms ?? 0;
		if (slowest > SLOW_MS)
			found.push({
				by,
				title: `One request in twenty took longer than ${(slowest / 1000).toFixed(1)} s in the last hour.`,
				runbook: "api-latency",
			});
		if ((figures.availability ?? 1) < health.data.availability_target)
			found.push({ by, title: healthHeadline(health.data), runbook: "uptime" });
		if (figures.mails_failed > 0)
			found.push({
				by,
				title: `${figures.mails_failed === 1 ? "One mail" : `${whole(figures.mails_failed)} mails`} did not go out in the last hour.`,
				runbook: "mail-failing",
			});
	}
	const newest = deploy.data?.deploy;
	if (newest?.newest === "failed")
		found.push({
			by: "deploy",
			title: "The API's newest release did not start.",
			more: newest.serving_revision
				? "An earlier one still serves."
				: "Nothing serves in its place.",
			runbook: "bad-release",
		});
	const build = releases.data?.builds[0];
	const rerun = releases.data?.rerun;
	// A revision that did not start fails its build too, and was said above.
	const toldAlready = newest?.newest === "failed" && newest.newest_commit === build?.sha;
	if (build && isBad(build) && !toldAlready) {
		const serves = releases.data?.api_commit;
		found.push({
			by: "releases",
			title: "The API's newest build failed.",
			more: `${short(build.sha)}${build.subject ? ` (${build.subject})` : ""} is not deployed${serves ? `; ${short(serves)} still serves` : ""}.`,
			runbook: "build-failed",
		});
	} else if (rerun && frozen === false)
		found.push({
			by: "releases",
			title: "A build of the API waits to be deployed.",
			more: rerunAdvice(rerun, false) ?? undefined,
		});
	if (status.data?.available && status.data.problem === "unreadable")
		found.push({
			by: "status",
			title: "The public status file can't be read.",
			more: "What customers see is unknown until somebody puts it right by hand.",
		});
	const told = status.data?.available ? status.data.state : null;
	if (told && told !== "operational")
		found.push({ by: "status", title: `Customers are being told ${TOLD[told] ?? `“${told}”`}.` });
	return found;
}

/** When a check last knew what it says: the report's own instant, or ours. */
function lastKnown(checks: Checks, name: keyof Checks): string {
	const own = name === "health" || name === "deploy" ? checks[name].data?.as_of : null;
	return minuteOf(own ?? new Date(checks[name].dataUpdatedAt).toISOString());
}

function queueTitle(rows: QueueRow[], now: Date): string {
	const over = rows.filter((row) => bucketOf(row, now) === "overdue").length;
	if (over > 0) return over === 1 ? "One thing is overdue." : `${over} things are overdue.`;
	return rows.length === 1 ? "One thing needs you." : `${rows.length} things need you.`;
}

/** What failed in the last hour, when it is nothing to be alarmed by. */
function failures(figures: HealthReport["figures"]): string {
	return figures?.errors
		? `${whole(figures.errors)} of the last hour's requests failed (${percent(figures.error_share)})`
		: "no request failed in the last hour";
}

const joined = (parts: Array<string | null | undefined>): string => parts.filter(Boolean).join(" ");

const unansweredBy = (names: Array<keyof Checks>): string =>
	`${names.length === 1 ? "One check" : `${names.length} checks`} did not answer: ${listed(names.map((name) => NAMES[name]))}.`;

export function today(checks: Checks, now: Date, frozen?: boolean): Said {
	const unknown = unknowing(checks);
	const stands = (name: keyof Checks) => standing(checks[name], now);
	const silent = CHECKS.filter(
		(name) =>
			["silent", "offline"].includes(stands(name)) ||
			(stands(name) === "answered" && unknown.has(name)),
	);
	/** Said after what a check that no longer answers said last. The releases
	 * don't say since when Cloud Build has been silent, only that it is. */
	const dated = (name: keyof Checks): string | null =>
		stands(name) === "answered" && (name === "releases" || !unknown.has(name))
			? null
			: `That is as of ${lastKnown(checks, name)} UTC.`;

	const rows = needing(checks.queue.data ?? [], now);
	const first = rows[0] ? `${kindOf(rows[0], now).title(rows[0])}. ${dueLabel(rows[0], now)}.` : "";
	const inQueue = first ? [`First in the queue: ${first}`, dated("queue")] : [];

	const wrong = troubles(checks, frozen);
	const worst = wrong[0];
	if (worst) {
		// By check, so that each check's sentences are dated together.
		const lead = CHECKS.flatMap((name) => {
			const its = wrong.filter((trouble) => trouble.by === name);
			return its.length === 0
				? []
				: [
						...its.flatMap((trouble) => [trouble === worst ? null : trouble.title, trouble.more]),
						dated(name),
					];
		});
		return {
			about: "trouble",
			title: worst.title,
			lead: joined([...lead, ...inQueue, silent.length > 0 ? unansweredBy(silent) : null]),
			runbook: worst.runbook,
		};
	}
	if (CHECKS.some((name) => stands(name) === "offline")) {
		return {
			about: "silence",
			title: "This computer is offline.",
			lead: joined(["The checks are read again once it is back.", ...inQueue]),
		};
	}
	if (CHECKS.every((name) => stands(name) === "silent")) {
		return {
			about: "silence",
			title: "No check answered.",
			lead: "Your Google sign-in may have lapsed: reload the page to sign in again.",
		};
	}
	if (silent.length > 0) {
		return {
			about: "silence",
			title: unansweredBy(silent),
			lead: joined(["What the others say is below.", ...inQueue]),
		};
	}
	if (CHECKS.some((name) => stands(name) === "reading")) {
		return {
			about: "reading",
			title: "Reading the checks…",
			lead: "Live health, the newest release and its build, the status page and the work queue.",
		};
	}

	const figures = checks.health.data?.figures ?? null;
	const up = `Up ${percent(figures?.availability)} over the last day`;
	if (first) {
		return {
			about: "queue",
			title: queueTitle(rows, now),
			lead: `First: ${first} ${up}.`,
		};
	}
	const waiting = waitingOut(checks.queue.data ?? [], now).length;
	return {
		about: "nothing",
		title: "Nothing needs you right now.",
		lead: joined([
			`${up}, and ${failures(figures)}.`,
			checks.deploy.data?.deploy?.newest === "starting" ? "A new release is starting." : null,
			waiting === 0
				? null
				: `${waiting === 1 ? "One job is waiting out its window, and needs" : `${waiting} jobs are waiting out their windows, and need`} nothing until you want to stop ${waiting === 1 ? "it" : "one"}.`,
		]),
	};
}
