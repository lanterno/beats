import { describe, expect, it } from "vitest";
import type {
	DeployStateReport,
	HealthReport,
	PublicStatus,
	QueueRow,
	ReleasesReport,
} from "@/shared/api/schema";
import { type Check, type Checks, today } from "./today";

const NOW = new Date("2026-12-22T12:00:00Z");
const ago = (seconds: number) => NOW.getTime() - seconds * 1000;

const answered = <T>(data: T, seconds = 20): Check<T> => ({
	data,
	dataUpdatedAt: ago(seconds),
	errorUpdatedAt: 0,
	isError: false,
	fetchStatus: "idle",
});
/** The same, and the tries since have failed. */
const lost = <T>(data: T, seconds: number): Check<T> => ({
	...answered(data, seconds),
	errorUpdatedAt: ago(5),
	isError: true,
});
/** Asked, and nothing has come back yet. */
const pending: Check<never> = {
	data: undefined,
	dataUpdatedAt: 0,
	errorUpdatedAt: 0,
	isError: false,
	fetchStatus: "fetching",
};
const failed: Check<never> = {
	...pending,
	errorUpdatedAt: ago(5),
	isError: true,
	fetchStatus: "idle",
};

const figures = {
	availability: 0.9997,
	error_share: 0.0004,
	errors: 2,
	p95_latency_ms: 412,
	instances: 1,
	hosts_down: [] as Array<{ host: string; places: number }>,
	mails_failed: 0,
	refused_writes: [],
};
const health = (over: Partial<typeof figures> = {}, state: HealthReport["state"] = "live") =>
	({
		state,
		as_of: "2026-12-22T11:59:30Z",
		age_seconds: 30,
		max_instances: 2,
		availability_target: 0.995,
		figures: { ...figures, ...over },
	}) satisfies HealthReport;
const deploy = (
	newest: "serving" | "starting" | "failed",
	state: DeployStateReport["state"] = "live",
) =>
	({
		state,
		as_of: "2026-12-22T11:59:30Z",
		deploy: {
			serving_revision: "api-7",
			serving_commit: "a".repeat(40),
			serving_since: "2026-12-22T08:00:00Z",
			newest_revision: newest === "serving" ? "api-7" : "api-8",
			newest_commit: "b".repeat(40),
			newest,
			problem: newest === "failed" ? "The container did not listen on its port." : null,
		},
	}) satisfies DeployStateReport;
const releases = (state: string, over: Partial<ReleasesReport> = {}): ReleasesReport => ({
	builds: [
		{
			sha: "b".repeat(40),
			subject: "feat(api): a week in one call",
			status: state,
			created_at: "2026-12-22T11:40:00Z",
			finished_at: "2026-12-22T11:48:00Z",
			log_url: null,
			live: state === "SUCCESS",
			held: false,
		},
	],
	api_commit: "a".repeat(40),
	web_commit: "b".repeat(40),
	web_subject: null,
	repository: "o/r",
	unavailable: [],
	rerun: null,
	...over,
});
const status = (over: Partial<PublicStatus> = {}): PublicStatus => ({
	available: true,
	published: true,
	state: "operational",
	message: "",
	affected: [],
	updated_at: "2026-12-20T09:00:00Z",
	problem: null,
	...over,
});
const row = (
	kind: QueueRow["kind"],
	due: string,
	since: string | null = "2026-12-01T00:00:00Z",
): QueueRow => ({
	kind,
	subject_id: "507f1f77bcf86cd799439011",
	since,
	due,
	count: 1,
	organisation: null,
	command: "account.erase",
});

const quiet: Checks = {
	health: answered(health()),
	deploy: answered(deploy("serving")),
	releases: answered(releases("SUCCESS")),
	status: answered(status()),
	queue: answered<QueueRow[]>([]),
};
const say = (over: Partial<Checks> = {}, frozen?: boolean) =>
	today({ ...quiet, ...over }, NOW, frozen);

describe("running fine", () => {
	it("is said when every check answered and none asks for anything, with the figures behind it", () => {
		expect(say()).toEqual({
			title: "The product is running fine.",
			lead: "Up 99.97% over the last day, and 2 of the last hour's requests failed (0.04%).",
			about: "nothing",
		});
	});

	it("is not said while one check is still being read", () => {
		for (const name of ["health", "deploy", "releases", "status", "queue"] as const) {
			const said = say({ [name]: pending });
			expect(said.title, name).toBe("Reading the checks…");
			expect(said.about, name).toBe("reading");
		}
	});

	it("is not said on an answer older than two minutes", () => {
		expect(say({ queue: answered<QueueRow[]>([], 119) }).about).toBe("nothing");
		const old = say({ queue: lost<QueueRow[]>([], 121) });
		expect(old.title).toBe("One check did not answer: the work queue.");
		expect(old.about).toBe("silence");
	});

	it("is not said on an answer dated ahead, by a clock that was set back since", () => {
		expect(say({ queue: answered<QueueRow[]>([], -30 * 60) }).about).toBe("reading");
	});

	it("outlives one failed try, since the last answer still counts", () => {
		expect(say({ health: lost(health(), 90) }).about).toBe("nothing");
	});

	it("reads again rather than complain when a page left open comes back", () => {
		// Before the read has begun, and while it is on its way.
		for (const fetchStatus of ["idle", "fetching"] as const) {
			const live = { ...answered(health(), 8 * 60 * 60), fetchStatus };
			const queue = { ...answered<QueueRow[]>([], 8 * 60 * 60), fetchStatus };
			expect(say({ health: live, queue }).title).toBe("Reading the checks…");
		}
	});

	it("says one failure among few requests as one failure, and does not alarm", () => {
		const said = say({ health: answered(health({ error_share: 1 / 12, errors: 1 })) });
		expect(said.about).toBe("nothing");
		expect(said.lead).toContain("1 of the last hour's requests failed (8.33%)");
	});

	it("says none failed when none did", () => {
		const none = health({ error_share: 0, errors: 0 });
		expect(say({ health: answered(none) }).lead).toBe(
			"Up 99.97% over the last day, and no request failed in the last hour.",
		);
	});

	it("counts what is not the operator's to do as worth knowing, and no more", () => {
		const others = [
			row("job_queued", "2026-12-28T00:00:00Z"),
			row("organisation_without_owner", "2026-12-22T00:00:00Z", null),
		];
		const said = say({ queue: answered(others) });
		expect(said.about).toBe("nothing");
		expect(said.lead).toContain("2 things are worth knowing, below.");
	});

	it("takes a deployment with no status page, or nothing published yet, as it is", () => {
		expect(say({ status: answered(status({ available: false })) }).about).toBe("nothing");
		expect(say({ status: answered(status({ published: false })) }).about).toBe("nothing");
	});
});

describe("something is wrong", () => {
	it("opens on a host that is down, though the day's figure is still above its target", () => {
		const said = say({
			health: answered(
				health({ availability: 0.9965, hosts_down: [{ host: "lifepete.com", places: 6 }] }),
			),
		});
		expect(said.title).toBe("lifepete.com is failing its uptime checks.");
		expect(said.lead).toBe("6 of the places it is tried from could not reach it.");
		expect(said.runbook).toBe("uptime");
	});

	it("says that mail is failing, which fails no request", () => {
		const said = say({ health: answered(health({ mails_failed: 3 })) });
		expect(said.title).toBe("3 mails did not go out in the last hour.");
		expect(said.runbook).toBe("mail-failing");
		expect(say({ health: answered(health({ mails_failed: 1 })) }).title).toBe(
			"One mail did not go out in the last hour.",
		);
	});

	it("opens on the share of requests that failed, whatever the queue holds", () => {
		const said = say({
			health: answered(health({ error_share: 0.472, errors: 1190, availability: 0.962 })),
			queue: answered([row("job_failed", "2026-12-20T00:00:00Z")]),
		});
		expect(said.title).toBe("47.2% of requests failed in the last hour.");
		expect(said.lead).toContain("Up 96.20% over the last day, below the 99.5% target.");
		expect(said.lead).toContain(
			"First to do: The erasure of an account failed three times. Overdue 2 d.",
		);
		expect(said.runbook).toBe("api-5xx");
		expect(said.about).toBe("trouble");
	});

	it("takes the alert's own lines: over 2%, and at least three", () => {
		const at = (error_share: number, errors: number) =>
			say({ health: answered(health({ error_share, errors })) }).about;
		expect(at(0.02, 40)).toBe("nothing");
		expect(at(0.021, 40)).toBe("trouble");
		expect(at(0.3, 2)).toBe("nothing");
		expect(at(0.3, 3)).toBe("trouble");
	});

	it("says slow, and at the line itself does not", () => {
		const slow = say({ health: answered(health({ p95_latency_ms: 7420 })) });
		expect(slow.title).toBe("One request in twenty took longer than 7.4 s in the last hour.");
		expect(slow.runbook).toBe("api-latency");
		expect(say({ health: answered(health({ p95_latency_ms: 5000 })) }).about).toBe("nothing");
	});

	it("says below the target, and at the target does not", () => {
		const below = say({ health: answered(health({ availability: 0.982 })) });
		expect(below.title).toBe("Up 98.20% over the last day, below the 99.5% target.");
		expect(below.runbook).toBe("uptime");
		expect(say({ health: answered(health({ availability: 0.995 })) }).about).toBe("nothing");
	});

	it("says a release that did not start, and that an earlier one serves", () => {
		const said = say({ deploy: answered(deploy("failed")) });
		expect(said.title).toBe("The API's newest release did not start.");
		expect(said.lead).toContain("An earlier one still serves.");
		expect(said.runbook).toBe("bad-release");
	});

	it("says a build that failed, which leaves no release that could fail to start", () => {
		const said = say({ releases: answered(releases("FAILURE")) });
		expect(said.title).toBe("The API's newest build failed.");
		expect(said.lead).toBe(
			"bbbbbbb (feat(api): a week in one call) is not deployed; aaaaaaa still serves.",
		);
		expect(said.runbook).toBe("build-failed");
		expect(say({ releases: answered(releases("WORKING")) }).about).toBe("nothing");
	});

	it("says a release that did not start once, though its build failed with it", () => {
		const said = say({
			deploy: answered(deploy("failed")),
			releases: answered(releases("FAILURE")),
		});
		expect(said.title).toBe("The API's newest release did not start.");
		expect(said.lead).toBe("An earlier one still serves.");
	});

	it("says a build the freeze held back, once there is no freeze", () => {
		const held = releases("FAILURE", {
			rerun: { sha: "b".repeat(40), subject: null, created_at: null, log_url: null },
		});
		held.builds[0].held = true;
		const said = say({ releases: answered(held) }, false);
		expect(said.title).toBe("A build of the API waits to be deployed.");
		expect(said.lead).toContain("The freeze held back bbbbbbb");
		// While it holds, that is how it should be; and unread is not lifted.
		expect(say({ releases: answered(held) }, true).about).toBe("nothing");
		expect(say({ releases: answered(held) }).about).toBe("nothing");
	});

	it("lets a release that is starting start", () => {
		const said = say({ deploy: answered(deploy("starting")) });
		expect(said.about).toBe("nothing");
		expect(said.lead).toContain("A new release is starting.");
	});

	it("says what customers are being told, for each state that is not all well", () => {
		const told = (state: NonNullable<PublicStatus["state"]>) =>
			say({ status: answered(status({ state })) }).title;
		expect(told("outage")).toBe("Customers are being told of an outage.");
		expect(told("degraded")).toBe("Customers are being told that something is degraded.");
		expect(told("maintenance")).toBe("Customers are being told of maintenance.");
	});

	it("says a status file that is there and broken, which only a person can mend", () => {
		const broken = status({ state: null, published: false, problem: "unreadable" });
		const said = say({ status: answered(broken) });
		expect(said.title).toBe("The public status file can't be read.");
		expect(said.about).toBe("trouble");
	});

	it("is said at once, before the other checks have answered", () => {
		const said = say({
			health: answered(health({ error_share: 0.5, errors: 90 })),
			queue: pending,
			deploy: pending,
		});
		expect(said.title).toBe("50.0% of requests failed in the last hour.");
	});

	it("is said off the last answer too, each sentence with when that was", () => {
		const bad = { error_share: 0.5, errors: 90, availability: 0.98 };
		const said = say({
			health: answered(health(bad, "stale")),
			status: answered(status({ state: "outage" })),
			queue: lost([row("job_failed", "2026-12-20T00:00:00Z")], 60 * 60),
		});
		expect(said.title).toBe("50.0% of requests failed in the last hour.");
		expect(said.lead).toBe(
			[
				"Up 98.00% over the last day, below the 99.5% target.",
				// Of the title and of the line above, and not of what follows.
				"That is as of 2026-12-22 11:59 UTC.",
				"Customers are being told of an outage.",
				"First to do: The erasure of an account failed three times. Overdue 2 d.",
				"That is as of 2026-12-22 11:00 UTC.",
				"2 checks did not answer: live health and the work queue.",
			].join(" "),
		);
	});

	it("dates a sentence whose own check is old, and no other", () => {
		const old = say({ deploy: answered(deploy("failed", "stale")) });
		expect(old.lead).toBe(
			"An earlier one still serves. That is as of 2026-12-22 11:59 UTC. One check did not answer: the newest release.",
		);
		const fresh = say({ health: answered(health({ error_share: 0.5, errors: 90 })) });
		expect(fresh.lead).toBe("");
	});
});

describe("a check did not answer", () => {
	it("is named, and the queue's first row still said", () => {
		const said = say({
			health: failed,
			queue: answered([row("job_failed", "2026-12-20T00:00:00Z")]),
		});
		expect(said.title).toBe("One check did not answer: live health.");
		expect(said.lead).toContain(
			"First to do: The erasure of an account failed three times. Overdue 2 d.",
		);
		expect(said.about).toBe("silence");
	});

	it("counts an answer that says it does not know", () => {
		const silent: Array<[string, Partial<Checks>]> = [
			["live health", { health: answered({ ...health(), state: "unavailable", figures: null }) }],
			["live health", { health: answered(health({}, "stale")) }],
			["live health", { health: answered(health({ availability: null as never })) }],
			// The uptime checks alone make requests, so none counted is none read.
			["live health", { health: answered(health({ error_share: null as never })) }],
			["the newest release", { deploy: answered(deploy("serving", "stale")) }],
			[
				"the newest release",
				{ deploy: answered({ state: "unavailable", as_of: null, deploy: null }) },
			],
			["Cloud Build", { releases: answered(releases("SUCCESS", { unavailable: ["builds"] })) }],
			["Cloud Build", { releases: answered(releases("SUCCESS", { builds: [] })) }],
			[
				"the status page",
				{ status: answered(status({ state: null, published: false, problem: "unreachable" })) },
			],
		];
		for (const [name, over] of silent) {
			expect(say(over).title).toBe(`One check did not answer: ${name}.`);
		}
	});

	it("lists several", () => {
		expect(say({ health: failed, deploy: failed, status: failed }).title).toBe(
			"3 checks did not answer: live health, the newest release and the status page.",
		);
	});

	it("takes silence from all of them for a lapsed sign-in", () => {
		const said = say({
			health: failed,
			deploy: failed,
			releases: failed,
			status: failed,
			queue: failed,
		});
		expect(said.title).toBe("No check answered.");
		expect(said.lead).toContain("sign-in may have lapsed");
	});

	it("says offline when it is, and blames no sign-in", () => {
		const paused = { fetchStatus: "paused" as const };
		const said = say({
			health: { ...answered(health(), 10 * 60), ...paused },
			queue: { ...answered<QueueRow[]>([], 10 * 60), ...paused },
		});
		expect(said.title).toBe("This computer is offline.");
	});
});

describe("the queue", () => {
	const soon = row("job_failed", "2026-12-24T00:00:00Z");
	const late = row("job_failed", "2026-12-20T00:00:00Z");

	it("leads with what is overdue, then counts what is due", () => {
		expect(say({ queue: answered([late, soon]) }).title).toBe("One thing is overdue.");
		expect(say({ queue: answered([late, late]) }).title).toBe("2 things are overdue.");
		expect(say({ queue: answered([soon]) }).title).toBe("One thing needs you.");
		expect(say({ queue: answered([soon, soon]) }).title).toBe("2 things need you.");
	});

	it("names the first, and says that the product itself is up", () => {
		expect(say({ queue: answered([late, soon]) }).lead).toBe(
			"First: The erasure of an account failed three times. Overdue 2 d. Up 99.97% over the last day.",
		);
	});

	it("does not count a job waiting out its window", () => {
		const said = say({ queue: answered([row("job_queued", "2026-12-28T00:00:00Z"), soon]) });
		expect(said.title).toBe("One thing needs you.");
	});

	it("counts one whose window is over and which nothing carried out", () => {
		// The runner takes what is due every 15 minutes, so a minute late is on time.
		expect(say({ queue: answered([row("job_queued", "2026-12-22T11:59:00Z")]) }).about).toBe(
			"nothing",
		);
		const said = say({ queue: answered([row("job_queued", "2026-12-19T12:00:00Z")]) });
		expect(said.title).toBe("One thing is overdue.");
		expect(said.lead).toContain(
			"The erasure of an account was to run at 2026-12-19 12:00 UTC and is not done. Overdue 3 d.",
		);
	});
});
