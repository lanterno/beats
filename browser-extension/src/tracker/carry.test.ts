import { beforeEach, describe, expect, it } from "vitest";
import { createApi } from "./api.ts";
import { type CarryEvents, carry, carryPlan } from "./carry.ts";
import { fakeServer } from "./fakeServer.ts";
import { addProject, deleteSession, EMPTY, type LocalData, start, stop } from "./local.ts";

const NOON = Date.parse("2026-12-22T11:00:00Z");
const HOUR = 3_600_000;

/** One finished hour on each named project, in turn. */
const tracked = (...names: string[]): LocalData =>
	names.reduce((data, name, i) => {
		const added = data.projects.some((p) => p.id === name)
			? data
			: addProject(data, name, name).data;
		const begun = start(added, name, NOON + i * HOUR, "-");
		return stop(begun, NOON + (i + 1) * HOUR, `s${i}`);
	}, EMPTY);

let server: ReturnType<typeof fakeServer>;
let kept: LocalData;
let slept: number[];
let events: CarryEvents;

beforeEach(() => {
	server = fakeServer();
	slept = [];
	events = {
		async onProject(id, accountId) {
			const projects = kept.projects.map((p) => (p.id === id ? { ...p, carriedTo: accountId } : p));
			kept = { ...kept, projects };
		},
		async onSession(id) {
			kept = deleteSession(kept, id);
		},
		async sleep(ms) {
			slept.push(ms);
		},
	};
});

const run = async () => {
	const api = createApi("token", server.fetch);
	return carry(carryPlan(kept, await api.projects()), api, events);
};

describe("the plan", () => {
	it("joins the person's own project of the same name, and never an organisation's", async () => {
		const account = await createApi("token", server.fetch).projects();
		const plan = carryPlan(tracked("writing", "Acme"), account);
		expect(plan.map((row) => [row.name, row.joins?.id ?? null])).toEqual([
			["writing", "p1"],
			["Acme", null],
		]);
	});
});

describe("bringing it in", () => {
	it("moves every session, with its own times, onto the right projects", async () => {
		kept = tracked("writing", "Code", "writing");
		expect(await run()).toEqual([]);
		expect(kept.sessions).toEqual([]);
		expect(server.beats.map((b) => [b.project_id, b.start, b.end])).toEqual([
			["p1", "2026-12-22T11:00:00.000Z", "2026-12-22T12:00:00.000Z"],
			["p1", "2026-12-22T13:00:00.000Z", "2026-12-22T14:00:00.000Z"],
			["made2", "2026-12-22T12:00:00.000Z", "2026-12-22T13:00:00.000Z"],
		]);
	});

	it("goes on after a lost answer without a second session or a second project", async () => {
		kept = tracked("Code", "Code");
		const api = createApi("token", server.fetch);
		const plan = carryPlan(kept, await api.projects());
		// The account has the first session, and this browser never hears of it.
		server.next = [{ status: 429, code: "RATE_LIMITED", retryAfter: 7 }];
		const twice = carry(plan, api, {
			...events,
			async onProject(id, accountId) {
				server.next = ["lost"];
				await events.onProject(id, accountId);
			},
		});
		await expect(twice).rejects.toThrow();
		expect(slept).toEqual([7000]);
		expect(kept.sessions).toHaveLength(2);

		expect(await run()).toEqual([]);
		expect(server.beats).toHaveLength(2);
		expect(server.projects.filter((p) => p.name === "Code")).toHaveLength(1);
		expect(kept.sessions).toEqual([]);
	});

	it("keeps a session the account refuses, and brings the rest", async () => {
		kept = tracked("writing", "writing");
		const refusing: CarryEvents = {
			...events,
			async onProject() {
				server.next = [{ status: 409, code: "PERIOD_APPROVED" }];
			},
		};
		const api = createApi("token", server.fetch);
		const refused = await carry(carryPlan(kept, await api.projects()), api, refusing);
		expect(refused.map((r) => [r.session.id, r.reason])).toEqual([["s0", "PERIOD_APPROVED"]]);
		expect(kept.sessions.map((s) => s.id)).toEqual(["s0"]);
	});

	it("stops at the first sign that the token is no good", async () => {
		kept = tracked("writing", "writing");
		const api = createApi("token", server.fetch);
		const plan = carryPlan(kept, await api.projects());
		server.revoked = true;
		await expect(carry(plan, api, events)).rejects.toMatchObject({ code: "DEVICE_REVOKED" });
		expect(kept.sessions).toHaveLength(2);
	});
});
