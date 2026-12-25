import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Stored } from "../messages.ts";
import { fakeServer } from "./fakeServer.ts";
import { createKeeper } from "./keeper.ts";
import { minutesPerDay } from "./local.ts";
import type { Running } from "./types.ts";

let server: ReturnType<typeof fakeServer>;
let stored: Stored;
let painted: Running | null;
let now: number;
let keeper: ReturnType<typeof createKeeper>;

const MINUTE = 60_000;

beforeEach(() => {
	server = fakeServer();
	stored = {};
	painted = null;
	now = Date.parse("2026-12-22T11:00:00Z");
	let ids = 0;
	keeper = createKeeper({
		read: async () => structuredClone(stored),
		write: async (change) => {
			stored = { ...stored, ...structuredClone(change) };
		},
		remove: async (...keys) => {
			for (const key of keys) delete stored[key];
		},
		paint: async (running) => {
			painted = running;
		},
		now: () => now,
		newId: () => `id${ids++}`,
		timeZone: () => "Europe/Berlin",
		fetch: server.fetch,
	});
});

const connect = async () => {
	await keeper.answer({ type: "connect", token: "t", deviceId: "d" });
	await vi.waitFor(() => expect(stored.view?.projects.length).toBeGreaterThan(0));
};

describe("with no account", () => {
	it("tracks, and asks the network for nothing", async () => {
		await keeper.answer({ type: "add-project", name: "Writing", start: true });
		expect(painted).toEqual({ projectId: "id0", start: now });
		now += 25 * MINUTE;
		await keeper.toggle();
		expect(painted).toBeNull();
		expect(minutesPerDay(stored.view?.sessions ?? [])).toEqual({ "2026-12-22": 25 });
		await keeper.toggle();
		expect(stored.view?.running?.projectId).toBe("id0");
		await keeper.poll();
		expect(server.calls).toEqual([]);
	});

	it("goes on after a pause, which is a stop and leaves the break as the gap", async () => {
		await keeper.answer({ type: "add-project", name: "Writing", start: true });
		now += 30 * MINUTE;
		await keeper.answer({ type: "pause" });
		expect(painted).toBeNull();
		expect(stored.paused).toEqual({ projectId: "id0", at: now });
		await keeper.answer({ type: "refresh" });
		expect(stored.paused).toBeDefined();
		now += 45 * MINUTE;
		await keeper.answer({ type: "start", projectId: "id0" });
		expect(stored.paused).toBeUndefined();
		expect(stored.view?.running?.start).toBe(now);
		expect(minutesPerDay(stored.view?.sessions ?? [])).toEqual({ "2026-12-22": 30 });
	});

	it("moves a start earlier, and never into the session before", async () => {
		await keeper.answer({ type: "add-project", name: "Writing", start: true });
		now += 10 * MINUTE;
		await keeper.answer({ type: "stop" });
		const ended = now;
		now += 30 * MINUTE;
		await keeper.answer({ type: "start", projectId: "id0" });
		expect((await keeper.answer({ type: "start-earlier", at: ended - 1 })).ok).toBe(false);
		expect((await keeper.answer({ type: "start-earlier", at: now + 1 })).ok).toBe(false);
		expect((await keeper.answer({ type: "start-earlier", at: ended })).ok).toBe(true);
		expect(painted?.start).toBe(ended);
	});

	it("loses neither of two changes made at once", async () => {
		await Promise.all([
			keeper.answer({ type: "add-project", name: "Writing", start: false }),
			keeper.answer({ type: "add-project", name: "Code", start: false }),
		]);
		expect(stored.local?.projects.map((p) => p.name)).toEqual(["Writing", "Code"]);
	});

	it("says why it refused, and changes nothing", async () => {
		await keeper.answer({ type: "add-project", name: "Writing", start: false });
		const before = stored.local;
		const answer = await keeper.answer({ type: "add-project", name: "writing", start: true });
		expect(answer).toMatchObject({ ok: false, error: expect.stringContaining("writing") });
		expect(stored.local).toEqual(before);
	});
});

describe("connecting", () => {
	it("waits for a timer running here, which would otherwise never be stopped", async () => {
		await keeper.answer({ type: "add-project", name: "Writing", start: true });
		const answer = await keeper.answer({ type: "connect", token: "t", deviceId: "d" });
		expect(answer.ok).toBe(false);
		expect(stored.connection).toBeUndefined();
	});

	it("shows the account, and gives this browser's own time back on leaving", async () => {
		await keeper.answer({ type: "add-project", name: "Mine", start: true });
		now += 5 * MINUTE;
		await keeper.answer({ type: "stop" });
		await connect();
		expect(stored.view?.mode).toBe("account");
		expect(stored.view?.projects.map((p) => p.name)).toEqual(["Writing", "Acme"]);

		await keeper.answer({ type: "disconnect" });
		expect(stored.view?.mode).toBe("local");
		expect(stored.view?.sessions).toHaveLength(1);
	});
});

describe("in an account", () => {
	it("is told of this week's and last week's sessions, and of none before", async () => {
		// New Year's Day is a Friday, in a week that began last year.
		now = Date.parse("2027-01-01T11:00:00Z");
		const weeks = [
			"2026-12-31T23:00:00.000Z",
			"2026-12-27T23:00:00.000Z", // Monday 00:00 in Berlin
			"2026-12-27T22:59:00.000Z", // and the minute before
			"2026-12-20T23:00:00.000Z",
		];
		for (const start of ["2026-02-03T09:00:00.000Z", "2026-12-20T22:59:00.000Z", ...weeks]) {
			const end = new Date(Date.parse(start) + 30 * MINUTE).toISOString();
			server.beats.push({ id: start, project_id: "p1", start, end });
		}
		await connect();
		expect(stored.view?.sessions.map((s) => s.id)).toEqual(weeks);
		expect(server.told.toSorted()).toEqual(weeks.toSorted());
	});

	it("ends a session earlier, never later, and not one changed since", async () => {
		const row = {
			id: "x",
			project_id: "p1",
			start: "2026-12-15T09:00:00.000Z",
			end: "2026-12-15T12:00:00.000Z",
		};
		server.beats.push(row);
		await connect();
		const endAt = (time: string) =>
			keeper.answer({ type: "end-session", id: "x", end: Date.parse(`2026-12-15T${time}Z`) });
		expect((await endAt("12:01")).ok).toBe(false);
		expect((await endAt("11:00")).ok).toBe(true);
		expect(row).toMatchObject({
			start: "2026-12-15T09:00:00.000Z",
			end: "2026-12-15T11:00:00.000Z",
		});

		await vi.waitFor(() => expect(stored.view?.sessions[0]?.end).toBe(Date.parse(row.end)));
		row.end = "2026-12-15T10:30:00.000Z";
		expect((await endAt("10:45")).ok).toBe(false);
		expect(row.end).toBe("2026-12-15T10:30:00.000Z");
	});

	it("deletes a timer left on since another day, and not one stopped since", async () => {
		const start = "2026-12-20T09:00:00.000Z";
		server.beats.push({ id: "x", project_id: "p1", start, end: null });
		await connect();
		const mine = server.beats[0];
		if (mine) mine.end = "2026-12-20T10:00:00.000Z";
		expect((await keeper.answer({ type: "discard" })).ok).toBe(false);
		expect(server.beats).toHaveLength(1);

		if (mine) mine.end = null;
		await keeper.answer({ type: "refresh" });
		expect((await keeper.answer({ type: "discard" })).ok).toBe(true);
		expect(server.beats).toEqual([]);
		expect(painted).toBeNull();
	});

	it("keeps, of the archived projects, the one a session shown is on", async () => {
		server.archived.push(
			{ id: "done", name: "Done", color: "#222222", organisation: null },
			{ id: "old", name: "Old", color: "#333333", organisation: null },
		);
		const [start, end] = ["2026-12-22T09:00:00.000Z", "2026-12-22T10:00:00.000Z"];
		server.beats.push({ id: "x", project_id: "done", start, end });
		await connect();
		expect(stored.view?.projects.map((p) => p.name)).toEqual(["Writing", "Acme", "Done"]);
	});

	it("switches by stopping the one and starting the other", async () => {
		await connect();
		await keeper.answer({ type: "start", projectId: "p1" });
		now += MINUTE;
		await keeper.answer({ type: "start", projectId: "org" });
		expect(server.beats).toMatchObject([
			{ project_id: "p1", end: "2026-12-22T11:01:00.000Z" },
			{ project_id: "org", start: "2026-12-22T11:01:00.000Z", end: null },
		]);
		expect(painted?.projectId).toBe("org");
	});

	it("moves the running session's start, and refuses one stopped elsewhere", async () => {
		await connect();
		await keeper.answer({ type: "start", projectId: "p1" });
		const earlier = now - 20 * MINUTE;
		expect((await keeper.answer({ type: "start-earlier", at: earlier })).ok).toBe(true);
		expect(server.beats).toMatchObject([{ start: "2026-12-22T10:40:00.000Z", end: null }]);
		expect(painted?.start).toBe(earlier);

		const mine = server.beats[0];
		if (mine) mine.end = "2026-12-22T11:00:00.000Z";
		expect((await keeper.answer({ type: "start-earlier", at: earlier - 1 })).ok).toBe(false);
		expect(mine?.start).toBe("2026-12-22T10:40:00.000Z");
	});

	it("does not stop a timer another device started since", async () => {
		await connect();
		await keeper.answer({ type: "start", projectId: "p1" });
		const mine = server.beats[0];
		if (mine) mine.end = "2026-12-22T11:00:30.000Z";
		server.beats.push({ id: "x", project_id: "org", start: "2026-12-22T11:00:30.000Z", end: null });

		expect((await keeper.answer({ type: "stop" })).ok).toBe(false);
		expect(server.beats.at(-1)?.end).toBeNull();
		// And what it shows is put right.
		await vi.waitFor(() => expect(stored.view?.running?.projectId).toBe("org"));
	});

	it("hears of a timer started elsewhere when it polls", async () => {
		await connect();
		server.beats.push({ id: "x", project_id: "p1", start: "2026-12-22T10:50:00.000Z", end: null });
		await keeper.poll();
		expect(painted).toEqual({ projectId: "p1", start: now - 10 * MINUTE });
	});

	it("keeps what it last saw while the network is away, and says so", async () => {
		await connect();
		server.next = Array(4).fill("offline");
		await keeper.answer({ type: "refresh" });
		expect(stored.view?.projects).toHaveLength(2);
		expect(stored.view?.notice).toBeTruthy();
		expect(stored.connection).toBeDefined();
		server.next = [];
		await keeper.answer({ type: "refresh" });
		expect(stored.view?.notice).toBeNull();
	});

	it("keeps time here again once the account has revoked it", async () => {
		await connect();
		server.revoked = true;
		await keeper.answer({ type: "refresh" });
		expect(stored.connection).toBeUndefined();
		expect(stored.view?.mode).toBe("local");
		// The popup asks again as it opens, and has still to say why.
		await keeper.answer({ type: "refresh" });
		expect(stored.view?.notice).toContain("disconnected");
		expect((await keeper.answer({ type: "add-project", name: "Mine", start: true })).ok).toBe(true);
		expect(stored.view?.notice).toBeNull();
	});

	it("drops a slow read that a change overtook", async () => {
		await connect();
		const reading = keeper.answer({ type: "refresh" });
		const starting = keeper.answer({ type: "start", projectId: "p1" });
		await Promise.all([reading, starting]);
		expect(stored.view?.running?.projectId).toBe("p1");
	});
});
