import { describe, expect, it } from "vitest";
import {
	addProject,
	EMPTY,
	endSession,
	type LocalData,
	localView,
	minutesPerDay,
	Refusal,
	removeProject,
	renameProject,
	start,
	stop,
	toCsv,
} from "./local.ts";

const at = (local: string) => new Date(local).getTime();
const NOON = at("2026-12-22T12:00");
const MINUTE = 60_000;

const withProjects = (...names: string[]): LocalData =>
	names.reduce((data, name) => addProject(data, name, name.toLowerCase()).data, EMPTY);

describe("the timer", () => {
	it("switches: starting one ends the other at the same instant", () => {
		let data = start(withProjects("Writing", "Code"), "writing", NOON, "-");
		data = start(data, "code", NOON + 30 * MINUTE, "s1");
		expect(data.sessions).toEqual([
			{ id: "s1", projectId: "writing", start: NOON, end: NOON + 30 * MINUTE },
		]);
		expect(data.running).toEqual({ projectId: "code", start: NOON + 30 * MINUTE });
	});

	it("keeps running when started again on the same project", () => {
		const running = start(withProjects("Writing"), "writing", NOON, "-");
		expect(start(running, "writing", NOON + MINUTE, "s1")).toBe(running);
	});

	it("records nothing when the clock was set back past the start", () => {
		const data = stop(start(withProjects("Writing"), "writing", NOON, "-"), NOON - MINUTE, "s1");
		expect(data.running).toBeNull();
		expect(data.sessions).toEqual([]);
	});
});

it("ends a session earlier than it was stopped, and never later", () => {
	let data = start(withProjects("Writing"), "writing", at("2026-12-21T17:00"), "-");
	data = stop(data, NOON, "s1");
	const corrected = endSession(data, "s1", at("2026-12-21T18:30"));
	expect(minutesPerDay(corrected.sessions)).toEqual({ "2026-12-21": 90 });
	expect(() => endSession(corrected, "s1", at("2026-12-21T19:00"))).toThrow(Refusal);
	expect(() => endSession(corrected, "s1", at("2026-12-21T17:00"))).toThrow(Refusal);
});

describe("projects", () => {
	it("refuses a second of the same name, however it is written", () => {
		const data = withProjects("Writing");
		expect(() => addProject(data, "  writing ", "x")).toThrow(Refusal);
		expect(() => addProject(data, "   ", "x")).toThrow(Refusal);
	});

	it("lets a rename change only the case", () => {
		expect(renameProject(withProjects("writing"), "writing", "Writing").projects[0]?.name).toBe(
			"Writing",
		);
	});

	it("keeps the time of one taken off the list, and brings it back by name", () => {
		let data = start(withProjects("Writing"), "writing", NOON, "-");
		data = removeProject(stop(data, NOON + 10 * MINUTE, "s1"), "writing");
		const view = localView(data, NOON + 20 * MINUTE);
		expect(view.offered).toEqual([]);
		expect(view.last).toBeNull();
		expect(minutesPerDay(view.sessions)).toEqual({ "2026-12-22": 10 });
		expect(view.projects[0]?.name).toBe("Writing");

		const back = addProject(data, "Writing", "new");
		expect(back.id).toBe("writing");
		expect(localView(back.data, NOON).offered).toEqual(["writing"]);
	});

	it("will not take off the one the timer is on", () => {
		const running = start(withProjects("Writing"), "writing", NOON, "-");
		expect(() => removeProject(running, "writing")).toThrow(Refusal);
	});
});

describe("the view", () => {
	it("counts a session over midnight on the day it started", () => {
		let data = start(withProjects("Writing"), "writing", at("2026-12-21T23:30"), "-");
		data = stop(data, at("2026-12-22T00:30"), "s1");
		expect(minutesPerDay(localView(data, NOON).sessions)).toEqual({ "2026-12-21": 60 });
	});

	it("holds this week and the last, from its Monday on", () => {
		const session = (id: string, day: string) => {
			const begun = at(`${day}T09:00`);
			return { id, projectId: "writing", start: begun, end: begun + MINUTE };
		};
		// The 22nd is a Tuesday.
		const sessions = [
			session("a", "2026-12-13"),
			session("b", "2026-12-14"),
			session("c", "2026-12-22"),
		];
		const view = localView({ ...withProjects("Writing"), sessions }, NOON);
		expect(view.sessions.map((s) => s.id)).toEqual(["c", "b"]);
	});

	it("offers what was tracked last, not what was added last", () => {
		let data = start(withProjects("Writing", "Code"), "writing", NOON, "-");
		data = stop(data, NOON + MINUTE, "s1");
		expect(localView(data, NOON).last).toBe("writing");
	});
});

it("writes names a spreadsheet would split as one cell", () => {
	let data = withProjects('Acme, "the" client');
	const id = data.projects[0]?.id ?? "";
	data = stop(start(data, id, NOON, "-"), NOON + 90 * MINUTE, "s1");
	expect(toCsv(data).split("\r\n")[1]).toBe(
		'2026-12-22,"Acme, ""the"" client",2026-12-22T11:00:00.000Z,2026-12-22T12:30:00.000Z,90',
	);
});
