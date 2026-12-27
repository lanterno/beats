/**
 * Three days of the back office, as the operator API would answer them: a
 * quiet one, a busy one, and one on which the database is away and the
 * product is failing. Everything in them is made up.
 *
 * A day holds an answer for every read the API has, whole, typed by the schema
 * the pages are typed by, so a route or a field added there is asked for here.
 */

import type { FieldProblem } from "@/shared/api/client";
import type { paths } from "@/shared/api/generated";
import type { CommandPreview, QueueRow } from "@/shared/api/schema";
import { plan } from "./plan";

export const NOW = new Date("2026-12-22T12:00:00Z");

/** A read that fails, as the API says so when Mongo does not answer. */
export const AWAY = Symbol("away");

/** An answer as it comes, with every field: the schema calls one that has a
 * default optional, and the API sends it all the same. */
export type Whole<T> =
	T extends Array<infer One>
		? Array<Whole<One>>
		: T extends object
			? { [K in keyof T]-?: Whole<T[K]> }
			: T;

type Reads = {
	[P in keyof paths]: paths[P] extends {
		get: { responses: { 200: { content: { "application/json": infer T } } } };
	}
		? Whole<T>
		: never;
};
type ReadPath = { [P in keyof Reads]: [Reads[P]] extends [never] ? never : P }[keyof Reads];
type Answer<T> = T | ((query: URLSearchParams) => T) | typeof AWAY;

/** A refusal in the API's own words, as it gave them on being asked. */
export interface Refusal {
	status: number;
	detail: string;
	code: string;
	fields?: FieldProblem[];
}

export interface Day {
	reads: { [P in ReadPath]: Answer<Reads[P]> };
	/** What each review that is opened finds. Two of them want something typed
	 * first, and are refused until it is: how anybody meets them. */
	previews: Record<
		"account.suspend" | "account.erase" | "job.cancel" | "control.set" | "status.publish",
		Partial<CommandPreview> | Refusal | typeof AWAY
	>;
}

const refused = (detail: string, ...fields: FieldProblem[]): Refusal => ({
	status: 422,
	code: "INVALID_COMMAND_ARGS",
	detail,
	fields,
});
const unfilled = (...boxes: string[]): Refusal =>
	refused(
		boxes.map((path) => `${path}: Field required`).join("; "),
		...boxes.map((path) => ({ path, message: "Field required", type: "missing" })),
	);
const TYPED_FIRST = {
	"account.suspend": unfilled("reason"),
	"control.set": { before: { set: false } },
	"status.publish": unfilled("state", "message"),
};

const DAY = 86_400_000;
const at = (days: number): string => new Date(NOW.getTime() + days * DAY).toISOString();
const on = (days: number): string => at(days).slice(0, 10);

export const ACCOUNT = "6730f1a2b3c4d5e6f7a8b9c0";
const OTHER = "6730f1a2b3c4d5e6f7a8b9c1";
export const ORGANISATION = "67a0c4d2e6f8a1b3c5d7e9f0";
export const JOB = "6942b0a19f8e7d6c5b4a3f2e";
const REQUEST = "6942b0a19f8e7d6c5b4a3f2f";
/** As long as an address gets, with nowhere to break it. */
const LONG = "maximiliane.oberhuber-schwarzenbacher@verwaltung.stadtwerke-musterstadt.example";
const SHA = "3f2a9c1e5b7d8f6a4c2e0b9d7f5a3c1e8b6d4f2a";
const OLD = "b1d3f5a7c9e0b2d4f6a8c0e1d3f5b7a9c2e4d6f8";

const health = {
	state: "live",
	as_of: at(0),
	age_seconds: 12,
	max_instances: 2,
	availability_target: 0.995,
	figures: {
		availability: 0.9997,
		error_share: 0.0004,
		errors: 2,
		p95_latency_ms: 412,
		instances: 1,
		hosts_down: [],
		mails_failed: 0,
		refused_writes: [],
	},
} satisfies Reads["/api/operator/health"];

const deploy = {
	serving_revision: "beats-api-00412-kxq",
	serving_commit: SHA,
	serving_since: at(-0.2),
	newest_revision: "beats-api-00412-kxq",
	newest_commit: SHA,
	newest: "serving",
	problem: null,
} satisfies Reads["/api/operator/deploy-state"]["deploy"];

const status = {
	available: true,
	published: true,
	state: "operational",
	message: "",
	affected: [],
	updated_at: at(-9),
	problem: null,
} satisfies Reads["/api/operator/status"];

const build = (hours: number, sha: string, subject: string, over = {}) => ({
	sha,
	status: "SUCCESS",
	subject,
	created_at: at(-hours / 24),
	finished_at: at(-hours / 24 + 0.004),
	live: false,
	held: false,
	log_url: "https://console.cloud.google.com/cloud-build/builds/1",
	...over,
});

const releases = {
	repository: "lanterno/beats",
	api_commit: SHA,
	web_commit: SHA,
	web_subject: "feat(ui): what the daemon sends, shown and deleted",
	builds: [
		build(5, SHA, "feat(api): delete everything the daemon sent, and say how much", { live: true }),
		build(30, OLD, "chore(deps): update python dependencies"),
	],
	rerun: null,
	unavailable: [],
} satisfies Reads["/api/operator/releases"];

/** What one bucket holds, so many back from today's: some, and a quiet one. */
const held = (back: number, each: number): number => (back % 6 === 5 ? 0 : each * (1 + (back % 4)));

/** Hours for whichever unit and span the page asks. */
const hours =
	(accounts: number, each: number) =>
	(query: URLSearchParams): Reads["/api/operator/hours"] => {
		const unit = (query.get("unit") ?? "day") as "day" | "week" | "month";
		const periods = Number(query.get("periods") ?? 30);
		const first = (back: number): string => {
			const d = new Date(NOW);
			if (unit === "month") {
				d.setUTCDate(1);
				d.setUTCMonth(d.getUTCMonth() - back);
			} else if (unit === "week") d.setUTCDate(d.getUTCDate() - 1 - back * 7);
			else d.setUTCDate(d.getUTCDate() - back);
			return d.toISOString().slice(0, 10);
		};
		const buckets = Array.from({ length: periods }, (_, i) => periods - 1 - i)
			.filter((back) => held(back, each) > 0)
			.map((back) => ({
				period: first(back),
				hours: held(back, each),
				sessions: accounts * 2,
				accounts,
			}));
		return {
			unit,
			periods,
			since: first(periods - 1),
			total_hours: each * 900,
			total_sessions: accounts * 400,
			accounts_ever: accounts * 2,
			accounts_last_30d: accounts,
			hours_last_30d: Array.from({ length: 30 }, (_, i) => held(i, each)).reduce((a, b) => a + b),
			this_month_hours: each * 50,
			buckets,
		};
	};

/** Who signed up from one day to another, and who came back when. */
const group = (
	since: string,
	until: string,
	people: number,
	[day, week, month]: Array<number | null>,
): Reads["/api/operator/growth"]["groups"][number] => {
	const known = (days: number): string =>
		new Date(Date.parse(until) + days * DAY).toISOString().slice(0, 10);
	return {
		since,
		until,
		people,
		logged: Math.round(people * 0.7),
		second_day: { people: day, closes: known(7) },
		second_week: { people: week, closes: known(14) },
		fifth_week: { people: month, closes: known(35) },
	};
};

/** A collection too young for its pace to be known. */
const still = { growth_bytes_a_month: null, growth_share_a_month: null };

const nobody: Reads["/api/operator/attention"] = {
	absence_requests_pending_over_14d: 0,
	accounts_near_coach_cap: 0,
	coach_near_ceiling: 0,
	approvals_superseded_over_30d: 0,
	controls_paused: 0,
	database_near_storage_limit: 0,
	erasure_requests_overdue: 0,
	jobs_failed: 0,
	jobs_queued: 0,
	organisations_all_owners_suspended: 0,
	organisations_without_owner: 0,
};

const account: Reads["/api/operator/accounts/{user_id}"] = {
	id: ACCOUNT,
	email: "maya@example.com",
	addresses: [{ address: "maya@example.com", proved_at: at(-80), removed_at: null }],
	created_at: at(-80),
	last_seen_on: on(0),
	finished: true,
	suspended_at: null,
	suspended_kind: null,
	suspended_by: null,
	sessions_valid_after: null,
	passkeys: 1,
	email_sign_ins: 0,
	sso_providers: [],
	devices: [],
	assistant_tokens: [],
	organisations: [],
	integrations: [],
	projects: 2,
	sessions: 41,
	biometric_rows: 0,
	storage_bytes: 48_210,
	limits_overridden: false,
	coach_budget_usd: 5,
	coach_spend_usd: 0,
};

const person = (n: number, over = {}) => ({
	id: `6730f1a2b3c4d5e6f7a8${String(n).padStart(4, "0")}`,
	email: n % 7 === 3 ? `${n}.${LONG}` : `person${n}@example.com`,
	created_at: at(-n * 1.7),
	last_seen_on: n % 5 === 4 ? null : on(-(n % 40)),
	suspended: n === 6,
	finished: true,
	projects: n % 9,
	sessions: (n * 37) % 410,
	...over,
});

export const quiet: Day = {
	reads: {
		"/api/operator/me": { sub: "accounts.google.com:1", email: "me@example.com", role: "operator" },
		"/api/operator/access": [{ email: "me@example.com", role: "operator" }],
		"/api/operator/deployment": { project: "beats-example", api_service: "beats-api" },
		"/api/operator/health": health,
		"/api/operator/deploy-state": { state: "live", as_of: at(0), deploy },
		"/api/operator/status": status,
		"/api/operator/releases": releases,
		"/api/operator/deploy-freeze": {
			available: true,
			frozen: false,
			reason: null,
			set_by: null,
			until: null,
			problem: null,
		},
		"/api/operator/attention": nobody,
		"/api/operator/queue": [],
		"/api/operator/controls": [],
		"/api/operator/jobs": [],
		"/api/operator/audit": [],
		"/api/operator/erasure-requests": [],
		"/api/operator/plan": {
			available: true,
			plan: null,
			problem: null,
			answers: "kept",
			asked: [],
		},
		"/api/operator/growth": {
			own_left_out: 0,
			members_left_out: 0,
			everybody: { people: 1, regulars: 0 },
			since: null,
			since_then: null,
			groups: [],
			waiting: 1,
			waiting_since: "2026-09-28",
			day_jobs: null,
			freelancers: null,
			apps: [],
		},
		"/api/operator/heard-of": [],
		"/api/operator/sheet-presses": [],
		"/api/operator/accounts": {
			total: 1,
			unfinished: 0,
			created_last_30d: 0,
			seen_last_7d: 1,
			seen_last_30d: 1,
			suspended: 0,
			only_door: [],
			rows: [person(1, { id: ACCOUNT, email: "maya@example.com" })],
		},
		"/api/operator/accounts/{user_id}": account,
		"/api/operator/accounts/{user_id}/audit": [],
		"/api/operator/accounts/{user_id}/coach": [],
		"/api/operator/organisations": [],
		"/api/operator/organisations/{organisation_id}": {
			summary: {
				id: ORGANISATION,
				name: "Northwind",
				created_at: at(-40),
				members_by_role: { owner: 1 },
				active_assignments: 0,
				retention_years: null,
				closes_on: null,
				months_approved: 0,
				last_act_on: null,
				owners: 1,
				all_owners_suspended: false,
			},
			projects: 0,
			connected_projects: 0,
			timesheets_by_status: {},
			seats_by_month: [{ month: on(0).slice(0, 8).concat("01"), seats: 1 }],
		},
		"/api/operator/organisations/{organisation_id}/audit": [],
		"/api/operator/hours": hours(0, 0),
		"/api/operator/abuse": {
			coach_spend_per_account: [],
			devices_per_account: [],
			flow_windows_per_account_today: [],
			report_links_per_account: [],
			sessions_created_7d_per_account: [],
			signups_per_day: [],
			webhook_domains: [],
			signup_wave: {
				hour: at(0),
				completed: 0,
				usual: 0,
				above_usual: false,
				accounts_with_writes: 0,
				largest_group: null,
				largest_key: null,
			},
		},
		"/api/operator/capacity": {
			coach_cost: [],
			collections: [
				{ name: "timeLogs", documents: 41, storage_bytes: 36_864, index_bytes: 20_480, ...still },
				{ name: "users", documents: 1, storage_bytes: 20_480, index_bytes: 20_480, ...still },
			],
			sizes: [],
			growth: null,
			connections: null,
			counted_bytes: null,
			storage_limit_bytes: null,
			storage_limit_share: null,
		},
	},
	previews: {
		...TYPED_FIRST,
		"account.erase": {
			before: { suspended: false, suspended_kind: null, sessions_valid_after: null },
			subject_id: ACCOUNT,
			confirmation_required: true,
			runs_after: at(7),
			window_days: 7,
		},
		"job.cancel": { status: 404, code: "JOB_NOT_FOUND", detail: "No queued job with that id" },
	},
};

const LONG_NAME = "Bundesverband der Zeiterfassungsfreunde";
const due = (
	kind: QueueRow["kind"],
	days: number,
	over: Partial<Whole<QueueRow>> = {},
): Whole<QueueRow> => ({
	kind,
	subject_id: ORGANISATION,
	since: at(days - 14),
	due: at(days),
	count: 1,
	organisation: kind.startsWith("organisation") || kind.startsWith("approvals") ? LONG_NAME : null,
	command: kind.startsWith("job") ? "account.erase" : null,
	...over,
});

const act = (hoursAgo: number, command: string, over = {}) => ({
	id: `act-${hoursAgo}`,
	at: at(-hoursAgo / 24),
	command,
	subject_kind: "account",
	subject_id: ACCOUNT,
	operator_email: LONG,
	before: { suspended: false, sessions_valid_after: null, assistant_tokens: 3 },
	after: { suspended: true, suspended_kind: "abuse", reason: "Sent the same link to many people" },
	...over,
});

const job = (state: string, days: number, over = {}) => ({
	id: `${JOB.slice(0, -1)}${["done", "running", "cancelled", "failed", "queued"].indexOf(state)}`,
	command: "account.erase",
	subject_id: ACCOUNT,
	queued_at: at(days - 7),
	run_after: at(days),
	state,
	attempts: 0,
	error: null,
	needs_somebody: state === "failed",
	organisation: null,
	...over,
});

const ranked = (top: number) =>
	Array.from({ length: 20 }, (_, i) => ({
		user_id: person(i).id,
		value: Math.round((top / (i + 1)) * 100) / 100,
	}));

export const busy: Day = {
	reads: {
		...quiet.reads,
		"/api/operator/access": [
			{ email: LONG, role: "operator" },
			{ email: "viewer@example.com", role: "viewer" },
		],
		"/api/operator/me": { sub: "accounts.google.com:1", email: LONG, role: "operator" },
		"/api/operator/status": {
			...status,
			state: "maintenance",
			message: "We are moving the database tonight between 22:00 and 23:00 UTC.",
			affected: ["api", "sign-in"],
		},
		"/api/operator/attention": { ...nobody, jobs_queued: 1, jobs_failed: 1, controls_paused: 1 },
		"/api/operator/queue": [
			due("job_failed", -2, { subject_id: JOB }),
			due("erasure_request_open", -1, { subject_id: REQUEST }),
			due("organisation_without_owner", 0, { since: null }),
			due("account_near_coach_cap", 0, { since: null, subject_id: ACCOUNT }),
			due("coach_near_ceiling", 0, { since: null, subject_id: "coach_usd_per_month" }),
			due("control_slowed_network", 0.4, { subject_id: "signups", count: 3 }),
			due("job_queued", 6, { subject_id: JOB }),
			due("approvals_superseded", 9, { count: 4 }),
		],
		"/api/operator/controls": [
			{
				name: "signups",
				network: "a7f3",
				in_force: true,
				value: 5,
				reason: "A script from one place",
				until: at(0.5),
				set_at: at(-0.1),
				set_by: LONG,
			},
			{
				name: "coach",
				network: null,
				in_force: true,
				value: null,
				reason: "The provider is returning errors for every model we use",
				until: at(0.1),
				set_at: at(-0.02),
				set_by: LONG,
			},
			{
				name: "coach_usd_per_month",
				network: null,
				in_force: true,
				value: 60,
				reason: null,
				until: null,
				set_at: at(-20),
				set_by: LONG,
			},
			{
				name: "writes_per_minute_beats",
				network: null,
				in_force: true,
				value: 120,
				reason: null,
				until: null,
				set_at: at(-20),
				set_by: LONG,
			},
		],
		"/api/operator/deploy-freeze": {
			available: true,
			frozen: true,
			reason: "Moving the database tonight",
			until: at(1),
			set_by: LONG,
			problem: null,
		},
		"/api/operator/releases": {
			...releases,
			web_commit: OLD,
			builds: [
				build(1, OLD, "fix(api): a caller during the deploy state's first read waits for it", {
					held: true,
					status: "FAILURE",
				}),
				build(3, OLD, "feat(api): assistants sign in to the MCP server, with no token to copy", {
					status: "FAILURE",
				}),
				...releases.builds,
			],
			rerun: { sha: OLD, subject: "fix(api): a caller waits", created_at: at(-1), log_url: null },
			unavailable: ["subjects"],
		},
		"/api/operator/jobs": [
			job("queued", 6),
			job("failed", -2, {
				command: "retention.purge",
				subject_id: "all",
				attempts: 3,
				error: "ServerSelectionTimeoutError: No replica set members found yet, Timeout: 30s",
			}),
			job("done", -30),
			job("cancelled", -40),
		],
		"/api/operator/audit": [
			act(1, "plan.answer", { subject_kind: "plan", subject_id: "store" }),
			act(2, "account.suspend"),
			act(26, "control.set", { subject_kind: "control", subject_id: "signups" }),
			act(50, "retention.purge", { subject_kind: "retention", subject_id: "all" }),
		],
		"/api/operator/erasure-requests": [
			{
				id: REQUEST,
				reference: "2026-12-07-kundenservice-weiterleitung",
				received_on: on(-15),
				status: "open",
				subject_id: ACCOUNT,
				closed_at: null,
				closed_reason: null,
			},
			{
				id: JOB,
				reference: "2026-11-02",
				received_on: on(-50),
				status: "closed",
				subject_id: null,
				closed_at: at(-40),
				closed_reason: "No account",
			},
		],
		"/api/operator/plan": {
			available: true,
			plan,
			problem: null,
			answers: "kept",
			asked: [
				{ step: "picture", seen: "5f1c0a9e7b3d2c48", answer: "use" },
				{ step: "store", seen: "a07e4419d2c6b85f", answer: null },
			],
		},
		"/api/operator/growth": (query) => ({
			own_left_out: 2,
			members_left_out: 8,
			everybody: { people: 154, regulars: 17 },
			since: query.get("since"),
			since_then: query.has("since") ? { people: 71, regulars: 3 } : null,
			groups: [
				group("2026-12-14", "2026-12-20", 41, [null, null, null]),
				group("2026-12-07", "2026-12-13", 64, [29, null, null]),
				group("2026-11-30", "2026-12-06", 13, [6, 5, null]),
				group("2026-10-19", "2026-11-15", 9, [4, 3, 2]),
			],
			waiting: 3,
			waiting_since: "2026-12-21",
			day_jobs: 38,
			freelancers: 12,
			apps: [
				{ app: "beatsd", accounts: 21 },
				{ app: "browser_extension", accounts: 6 },
			],
		}),
		"/api/operator/heard-of": [
			{ week: "2026-12-14", place: "search", people: 12 },
			{ week: "2026-12-14", place: "friend", people: 3 },
			{ week: "2026-12-07", place: "assistant", people: 1 },
		],
		"/api/operator/sheet-presses": [
			{ week: "2026-12-14", link: "phone", language: "de", presses: 9 },
			{ week: "2026-12-14", link: "account", language: "en", presses: 2 },
		],
		"/api/operator/accounts": {
			total: 164,
			unfinished: 12,
			created_last_30d: 131,
			seen_last_7d: 98,
			seen_last_30d: 147,
			suspended: 1,
			only_door: [
				{ kind: "passkey", provider: null, accounts: 81 },
				{ kind: "provider", provider: "google", accounts: 40 },
				{ kind: "address", provider: null, accounts: 12 },
			],
			// The newest of them: more than the API gives at once.
			rows: Array.from({ length: 60 }, (_, i) =>
				person(
					i,
					i % 15 === 14 ? { finished: false, last_seen_on: null, projects: 0, sessions: 0 } : {},
				),
			),
		},
		"/api/operator/accounts/{user_id}": {
			...account,
			email: LONG,
			addresses: [
				{ address: LONG, proved_at: at(-80), removed_at: null },
				{ address: "old@example.com", proved_at: at(-70), removed_at: at(-3) },
				{ address: "typed@example.com", proved_at: null, removed_at: null },
			],
			suspended_at: at(-0.1),
			suspended_kind: "abuse",
			suspended_by: "operator",
			sessions_valid_after: at(-0.1),
			passkeys: 2,
			email_sign_ins: 1,
			sso_providers: ["google", "microsoft"],
			coach_spend_usd: 4.31,
			limits_overridden: true,
			biometric_rows: 212,
			integrations: ["google calendar", "github", "fitbit", "oura"],
			devices: [
				{ device_id: "0f8e7d6c5b4a", created_at: at(-60), last_seen: at(-0.1), revoked: false },
				{ device_id: "1a2b3c4d5e6f", created_at: at(-70), last_seen: at(-65), revoked: true },
			],
			assistant_tokens: [{ created_at: at(-20), last_used_on: on(-1), expires_at: at(345) }],
			organisations: [
				{
					organisation_id: ORGANISATION,
					organisation_name: LONG_NAME,
					role: "admin",
					active: true,
				},
				{ organisation_id: OTHER, organisation_name: "", role: "member", active: false },
			],
		},
		"/api/operator/accounts/{user_id}/audit": [act(2, "account.suspend")],
		"/api/operator/accounts/{user_id}/coach": Array.from({ length: 24 }, (_, i) => ({
			day: on(-i),
			value: 0.05 + (i % 6) * 0.07,
		})),
		"/api/operator/organisations": [
			{
				id: ORGANISATION,
				name: LONG_NAME,
				created_at: at(-200),
				members_by_role: { admin: 1, manager: 2, member: 31 },
				active_assignments: 58,
				retention_years: 10,
				closes_on: on(40),
				months_approved: 41,
				last_act_on: on(-3),
				owners: 0,
				all_owners_suspended: false,
			},
			{
				id: OTHER,
				name: "Northwind",
				created_at: at(-40),
				members_by_role: { owner: 1, member: 4 },
				active_assignments: 6,
				retention_years: null,
				closes_on: null,
				months_approved: 0,
				last_act_on: null,
				owners: 1,
				all_owners_suspended: true,
			},
		],
		"/api/operator/organisations/{organisation_id}": {
			summary: {
				id: ORGANISATION,
				name: LONG_NAME,
				created_at: at(-200),
				members_by_role: { admin: 1, manager: 2, member: 31 },
				active_assignments: 58,
				retention_years: 10,
				closes_on: on(40),
				months_approved: 41,
				last_act_on: on(-3),
				owners: 0,
				all_owners_suspended: false,
			},
			projects: 12,
			connected_projects: 4,
			timesheets_by_status: { approved: 212, submitted: 9, changes_requested: 1 },
			seats_by_month: Array.from({ length: 12 }, (_, i) => ({
				month: `2026-${String(12 - i).padStart(2, "0")}-01`,
				seats: 34 - 3 * i,
			})),
		},
		"/api/operator/organisations/{organisation_id}/audit": [
			{
				at: at(-1),
				event: "timesheet.reopened",
				actor_user_id: ACCOUNT,
				actor_kind: "member",
				subject_user_id: OTHER,
				project_id: null,
			},
			{
				at: at(-3),
				event: "member.left",
				actor_user_id: null,
				actor_kind: "operator",
				subject_user_id: null,
				project_id: null,
			},
		],
		"/api/operator/hours": hours(111, 49.88),
		"/api/operator/abuse": {
			coach_spend_per_account: ranked(41),
			devices_per_account: ranked(9),
			flow_windows_per_account_today: ranked(1300),
			report_links_per_account: ranked(20),
			sessions_created_7d_per_account: ranked(900),
			signups_per_day: Array.from({ length: 60 }, (_, i) => ({ day: on(-i), value: (i * 7) % 13 })),
			webhook_domains: [
				{ domain: "hooks.zeiterfassung.stadtwerke-musterstadt.example", value: 12 },
				{ domain: "example.com", value: 3 },
			],
			signup_wave: {
				hour: at(0),
				completed: 31,
				usual: 2,
				above_usual: true,
				accounts_with_writes: 4,
				largest_group: 24,
				largest_key: "a7f3",
			},
		},
		"/api/operator/capacity": {
			coach_cost: Array.from({ length: 28 }, (_, i) => ({
				day: on(-i),
				model: i % 2 ? "claude-sonnet-5-5" : "claude-opus-5-5",
				calls: 40 + i,
				cost_usd: 0.6 + (i % 5) * 0.4,
				cache_saved_usd: 0.2,
				input_tokens: 90_000,
				cache_read_tokens: 60_000,
				cache_write_tokens: 12_000,
			})),
			collections: Array.from({ length: 34 }, (_, i) => ({
				name:
					["timeLogs", "flow_windows", "coach_conversations", "org_timesheets"][i] ?? `rows_${i}`,
				documents: 412_330 - i * 9_000,
				storage_bytes: 96_000_000 - i * 2_600_000,
				index_bytes: 14_000_000 - i * 300_000,
				growth_bytes_a_month: 4_000_000,
				growth_share_a_month: 0.04,
			})),
			sizes: Array.from({ length: 40 }, (_, i) => ({
				day: on(i - 39),
				storage_bytes: 300_000_000 + i * 2_000_000,
				counted_bytes: 380_000_000 + i * 2_400_000,
			})),
			growth: {
				since: on(-39),
				until: on(0),
				change_bytes: 78_000_000,
				bytes_a_month: 60_000_000,
				counted_change_bytes: 93_600_000,
				counted_bytes_a_month: 72_000_000,
			},
			connections: { current: 41, allowed: 500 },
			counted_bytes: 473_600_000,
			storage_limit_bytes: 536_870_912,
			storage_limit_share: 0.88,
		},
	},
	previews: {
		...TYPED_FIRST,
		"job.cancel": {
			before: {
				command: "account.erase",
				state: "queued",
				run_after: at(6),
				subject_id: ACCOUNT,
			},
			subject_id: JOB,
		},
		// Queued yesterday, so its day is nearer than a new window's.
		"account.erase": {
			before: { suspended: true, suspended_kind: "erasure", sessions_valid_after: null },
			subject_id: ACCOUNT,
			confirmation_required: true,
			already_queued: true,
			runs_after: at(6),
			window_days: 7,
		},
	},
};

/** The database is away: the product fails nearly half of its requests, the
 * release that should have mended it did not start, and every read of ours
 * that needs the database fails too. */
export const outage: Day = {
	reads: {
		...busy.reads,
		"/api/operator/health": {
			...health,
			figures: {
				...health.figures,
				availability: 0.962,
				error_share: 0.472,
				errors: 1190,
				p95_latency_ms: 8240,
				instances: 2,
				hosts_down: [{ host: "api.example.com", places: 6 }],
				mails_failed: 14,
			},
		},
		"/api/operator/deploy-state": {
			state: "live",
			as_of: at(0),
			deploy: {
				...deploy,
				newest: "failed",
				newest_revision: "beats-api-00413-abz",
				newest_commit: OLD,
				problem:
					"Revision 'beats-api-00413-abz' is not ready and cannot serve traffic. The user-provided container failed to start and listen on the port defined provided by the PORT=8080 environment variable within the allocated timeout.",
			},
		},
		"/api/operator/status": status,
		"/api/operator/attention": AWAY,
		"/api/operator/queue": AWAY,
		"/api/operator/controls": AWAY,
		"/api/operator/jobs": AWAY,
		"/api/operator/audit": AWAY,
		"/api/operator/erasure-requests": AWAY,
		"/api/operator/plan": {
			available: true,
			plan: null,
			problem: "unreachable",
			answers: "unknown",
			asked: [],
		},
		"/api/operator/growth": AWAY,
		"/api/operator/heard-of": AWAY,
		"/api/operator/sheet-presses": AWAY,
		"/api/operator/accounts": AWAY,
		"/api/operator/accounts/{user_id}": AWAY,
		"/api/operator/accounts/{user_id}/audit": AWAY,
		"/api/operator/accounts/{user_id}/coach": AWAY,
		"/api/operator/organisations": AWAY,
		"/api/operator/organisations/{organisation_id}": AWAY,
		"/api/operator/organisations/{organisation_id}/audit": AWAY,
		"/api/operator/hours": AWAY,
		"/api/operator/abuse": AWAY,
		"/api/operator/capacity": AWAY,
	},
	previews: {
		"account.suspend": AWAY,
		"account.erase": AWAY,
		"job.cancel": AWAY,
		"control.set": AWAY,
		"status.publish": AWAY,
	},
};
