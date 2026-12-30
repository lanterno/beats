import { execFileSync } from "node:child_process";
import { mkdirSync, writeFileSync } from "node:fs";
import { test as setup } from "@playwright/test";
import { WORLD, type World } from "./looks";

/**
 * The made-up people whose pages `pages.spec.ts` looks at: Kim, who has something on
 * every page, Nora, who owns the organisation Kim works in, and somebody who signed up a
 * minute ago. New ones on every run, so no other spec finds their things among its own.
 * All they did is written through the API's routes, but for the accounts themselves
 * (`api/scripts/e2e_session.py`).
 */

const API = "http://localhost:7999";

// biome-ignore lint/suspicious/noExplicitAny: read for an id or two, and the API is not under test here
type Ask = (method: string, path: string, body?: unknown, headers?: object) => Promise<any>;

function account(name: string): { token: string; email: string; ask: Ask } {
	const email = `${name}-${Date.now()}@example.test`;
	const said = execFileSync("uv", ["run", "python", "scripts/e2e_session.py", email], {
		cwd: "../api",
		encoding: "utf8",
		env: process.env,
	});
	const { token } = JSON.parse(said.trim()) as { token: string };
	return {
		token,
		email,
		ask: async (method, path, body, headers = {}) => {
			const answer = await fetch(`${API}/api${path}`, {
				method,
				headers: {
					Authorization: `Bearer ${token}`,
					"Content-Type": "application/json",
					...headers,
				},
				body: body === undefined ? undefined : JSON.stringify(body),
			});
			const text = await answer.text();
			if (!answer.ok) throw new Error(`${method} ${path}: ${answer.status} ${text}`);
			return text === "" ? null : JSON.parse(text);
		},
	};
}

/** The days of the suite are UTC's, as the browser's are in `pages.spec.ts`. */
const DAY = 86_400_000;
const midnight = Math.floor(Date.now() / DAY) * DAY;
const day = (n: number) => new Date(midnight + n * DAY).toISOString().slice(0, 10);
const weekday = (n: number) => (new Date(midnight + n * DAY).getUTCDay() + 6) % 7;
const monday = -weekday(0);
const month = day(0).slice(0, 7);

setup("the people whose pages are looked at", async () => {
	setup.setTimeout(120_000);
	const newcomer = account("newcomer");
	const kim = account("kim");
	const nora = account("nora");

	const session = (project_id: string, n: number, from: string, to: string, more = {}) =>
		kim.ask("POST", "/beats/", {
			project_id,
			start: `${day(n)}T${from}:00Z`,
			end: `${day(n)}T${to}:00Z`,
			...more,
		});

	// A day job of ten weeks, somewhat over, with days off, an adjustment and a change to come.
	const job = await kim.ask("POST", "/projects/", {
		name: "Harbour Books",
		kind: "day_job",
		color: "#e08a6d",
		contract: {
			terms: [
				{
					effective_from: day(monday - 70),
					schedule_type: "part_time",
					full_time_hours: 40,
					percentage: 0.8,
				},
				{ effective_from: day(monday + 28), schedule_type: "full_time", full_time_hours: 40 },
			],
			opening_balance_hours: 3.5,
			holiday_country: "CH",
			holiday_subdivision: "ZH",
			vacation: {
				days_per_year: 25,
				carry_over: "all",
				opening_on: day(monday - 70),
				opening_days: 8,
			},
		},
	});
	for (let n = monday - 70; n < 0; n++) {
		if (weekday(n) > 4 || n === monday - 11 || n === monday - 10) continue;
		await session(job.id, n, "08:00", "12:00", { note: n % 3 ? null : "The autumn list" });
		await session(job.id, n, "13:00", n % 4 ? "15:30" : "16:15", { tags: n % 2 ? ["desk"] : [] });
	}
	for (const [n, type, half_day] of [
		[monday - 11, "vacation", false],
		[monday - 10, "sick", false],
		[monday + 9, "vacation", true],
	] as const)
		await kim.ask("POST", `/projects/${job.id}/absences`, { date: day(n), type, half_day });
	await kim.ask("POST", `/projects/${job.id}/adjustments?tz=UTC`, {
		date: day(monday - 21),
		kind: "delta",
		hours: -4,
		note: "Paid out",
	});

	// Something of one's own, with a goal and the timer on it.
	const side = await kim.ask("POST", "/projects/", {
		name: "Guitar",
		kind: "side_project",
		color: "#4f9d8a",
		weekly_goal: 4,
	});
	for (const n of [-30, -23, -16, -9, -2, -1]) await session(side.id, n, "19:00", "20:20");

	// A client, billed, with a budget nearly used up and a report shared.
	const freelance = await kim.ask("POST", "/projects/", {
		name: "Website for Kite",
		kind: "freelance",
		color: "#a78bca",
	});
	const customer = await kim.ask("POST", "/clients/", {
		name: "Studio Kite",
		currency: "EUR",
		contact_name: null,
		contact_email: null,
		rates: [{ effective_from: day(-90), rate_minor: 8500 }],
	});
	await kim.ask("PUT", `/billing/projects/${freelance.id}?tz=UTC`, {
		client_id: customer.id,
		terms: [{ effective_from: day(-90), billable: true, rate_minor: null }],
		rewrite_past: true,
	});
	for (const n of [-40, -33, -20, -6, -1, 0])
		await session(freelance.id, n, "00:00", "00:40", { note: "Second draft" });
	await kim.ask("PUT", `/billing/budgets/clients/${customer.id}`, {
		unit: "hours",
		period: "total",
		limit_hours: 4.5,
		limit_minor: null,
		starts_on: day(-90),
		warn_at_percent: 80,
	});
	const report = await kim.ask("POST", `/clients/${customer.id}/links`, {
		first: day(-40),
		last: day(0),
		show_amounts: true,
		show_entries: true,
		tz: "UTC",
	});

	await kim.ask("PUT", "/plans/weekly", {
		week_of: day(monday),
		budgets: [
			{ project_id: job.id, planned_hours: 32 },
			{ project_id: side.id, planned_hours: 4 },
		],
	});

	// The organisation: Kim's contract on one of its projects, a month handed in, a day asked for.
	const { organisation } = await nora.ask("POST", "/organisations/", {
		name: "Lakeside Office",
		timezone: "UTC",
		holiday_country: "CH",
		holiday_subdivision: "ZH",
	});
	const org = `/organisations/${organisation.id}`;
	const invite = await nora.ask("POST", `${org}/invites`, { email: kim.email, role: "member" });
	await kim.ask("POST", "/organisations/join", undefined, { "X-Invite-Token": invite.token });
	await nora.ask("POST", `${org}/invites`, { email: "robin@example.test", role: "viewer" });
	const open = await nora.ask("POST", `${org}/invites`, {
		email: newcomer.email,
		role: "member",
	});
	const members = await nora.ask("GET", `${org}/members`);
	const kimId = members.find((m: { email: string }) => m.email === kim.email).user_id;
	const managed = await nora.ask("POST", `${org}/projects`, {
		name: "Northwind",
		color: "#5b8bd8",
		kind: "day_job",
	});
	await nora.ask("POST", `${org}/teams`, { name: "Web", member_ids: [kimId] });
	await nora.ask("PUT", `${org}/projects/${managed.id}/members/${kimId}`);
	await nora.ask("PUT", `${org}/projects/${managed.id}/members/${kimId}/contract`, {
		managed: true,
		reach: null,
		contract: {
			terms: [
				{
					effective_from: day(-80),
					schedule_type: "part_time",
					full_time_hours: 40,
					percentage: 0.1,
				},
			],
			opening_balance_hours: 0,
			holiday_country: "CH",
			holiday_subdivision: "ZH",
		},
	});
	for (let n = -70; n < 0; n += 7) await session(managed.id, n, "17:00", "18:45", { note: "Call" });
	const past = new Date(Date.UTC(+month.slice(0, 4), +month.slice(5) - 2, 1)).toISOString();
	await kim.ask("POST", `${org}/timesheets`, { project_id: managed.id, month: past.slice(0, 10) });
	await kim.ask("POST", `${org}/absence-requests`, {
		project_id: managed.id,
		date: day(monday + 14),
		type: "vacation",
		half_day: false,
	});

	// An assistant that left a note and asks for a session, and a key.
	const assistant = await kim.ask("POST", "/account/mcp-tokens", {
		name: "Claude Code",
		scopes: ["write:notes", "write:time"],
	});
	const tool = async (name: string, args: object) => {
		const answer = await fetch(`${API}/api/mcp?tz=UTC`, {
			method: "POST",
			headers: {
				Authorization: `Bearer ${assistant.token}`,
				"Content-Type": "application/json",
				Accept: "application/json, text/event-stream",
				"MCP-Protocol-Version": "2025-11-25",
			},
			body: JSON.stringify({
				jsonrpc: "2.0",
				id: 1,
				method: "tools/call",
				params: { name, arguments: args },
			}),
		});
		const said = await answer.json();
		if (said.error || said.result.isError) throw new Error(`${name}: ${JSON.stringify(said)}`);
	};
	await tool("leave_note", {
		project_name: job.id,
		summary: "The list is sorted by author now.",
		next_step: "Print a page of it.",
	});
	await tool("log_session", {
		project_name: side.id,
		start: `${day(-3)}T18:00`,
		end: `${day(-3)}T19:10`,
	});
	const [request] = await kim.ask("GET", "/assistant-requests");
	await kim.ask("POST", "/account/api-keys", { name: "Spreadsheet", tz: "UTC" });

	await kim.ask("POST", `/projects/${side.id}/start`, { time: new Date().toISOString() });

	const world: World = {
		tokens: { nobody: "", newcomer: newcomer.token, kim: kim.token, nora: nora.token },
		ids: {
			job: job.id,
			side: side.id,
			client: freelance.id,
			managed: managed.id,
			organisation: organisation.id,
			request: request.id,
			report: report.token,
			invitation: open.token,
		},
	};
	mkdirSync("e2e/.auth", { recursive: true });
	writeFileSync(WORLD, JSON.stringify(world));
});
