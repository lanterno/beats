import { describe, expect, it } from "vitest";
import {
	NUDGE_SWITCHES_OFF,
	type NudgeSwitches,
	nudgeIcon,
	nudgeSwitchFor,
	nudgesToRaise,
	nudgeTarget,
	parseNudge,
	rememberKeys,
} from "./nudges";

const whole = {
	key: "goal_met:p1:2026-W50",
	kind: "goal_met",
	mood: "joy",
	title: "Goal met",
	body: "I counted 20 h on Thesis this week.",
	project_id: "p1",
};

const allOn: NudgeSwitches = {
	goal_slipping: true,
	goal_met: true,
	balance: true,
	late_timer: true,
};

describe("nudgeSwitchFor", () => {
	it("gives the day job's two balance kinds one switch", () => {
		expect(nudgeSwitchFor("balance_high")).toBe("balance");
		expect(nudgeSwitchFor("balance_owed")).toBe("balance");
	});

	it("knows each other kind by its own switch", () => {
		expect(nudgeSwitchFor("goal_slipping")).toBe("goal_slipping");
		expect(nudgeSwitchFor("goal_met")).toBe("goal_met");
		expect(nudgeSwitchFor("late_timer")).toBe("late_timer");
	});

	it("has no switch for a kind this build does not know, nor for an object's own keys", () => {
		expect(nudgeSwitchFor("brief_ready")).toBeNull();
		expect(nudgeSwitchFor("toString")).toBeNull();
		expect(nudgeSwitchFor("")).toBeNull();
	});
});

describe("parseNudge", () => {
	it("reads a whole entry", () => {
		expect(parseNudge(whole)).toEqual({
			key: whole.key,
			kind: "goal_met",
			mood: "joy",
			title: whole.title,
			body: whole.body,
			projectId: "p1",
		});
	});

	it.each(["key", "kind", "title", "body"])("skips an entry whose %s is missing or blank", (f) => {
		expect(parseNudge({ ...whole, [f]: undefined })).toBeNull();
		expect(parseNudge({ ...whole, [f]: "  " })).toBeNull();
		expect(parseNudge({ ...whole, [f]: 7 })).toBeNull();
	});

	it("skips an unknown kind", () => {
		expect(parseNudge({ ...whole, kind: "brief_ready" })).toBeNull();
	});

	it("skips what is not an object", () => {
		expect(parseNudge(null)).toBeNull();
		expect(parseNudge("goal_met")).toBeNull();
		expect(parseNudge([whole])).toBeNull();
	});

	it("reads a mood it does not draw as happy, and a blank project as none", () => {
		const nudge = parseNudge({ ...whole, mood: "furious", project_id: "" });
		expect(nudge?.mood).toBe("happy");
		expect(nudge?.projectId).toBeNull();
		expect(parseNudge({ ...whole, project_id: null })?.projectId).toBeNull();
	});
});

describe("nudgesToRaise", () => {
	const late = {
		key: "late_timer:2026-12-10",
		kind: "late_timer",
		mood: "sleepy",
		title: "Still going?",
		body: "It's past ten.",
		project_id: "p2",
	};

	it("raises nothing while every switch is off, the web's default", () => {
		expect(nudgesToRaise([whole, late], NUDGE_SWITCHES_OFF, new Set())).toEqual([]);
	});

	it("raises only the kinds switched on", () => {
		const switches = { ...NUDGE_SWITCHES_OFF, late_timer: true };
		expect(nudgesToRaise([whole, late], switches, new Set()).map((n) => n.key)).toEqual([late.key]);
	});

	it("leaves out a key already raised, and a key twice in one list", () => {
		const raised = new Set([whole.key]);
		expect(nudgesToRaise([whole, late, late], allOn, raised).map((n) => n.key)).toEqual([late.key]);
	});

	it("passes over broken entries and keeps the rest in the API's order", () => {
		const list = [late, { ...whole, body: "" }, "junk", whole];
		expect(nudgesToRaise(list, allOn, new Set()).map((n) => n.key)).toEqual([late.key, whole.key]);
	});

	it("raises nothing from a body that is not a list", () => {
		expect(nudgesToRaise({ nudges: [whole] }, allOn, new Set())).toEqual([]);
		expect(nudgesToRaise(null, allOn, new Set())).toEqual([]);
	});
});

describe("nudgeTarget", () => {
	it("sends a late timer to Today, where Stop is, even with a project", () => {
		expect(nudgeTarget({ kind: "late_timer", projectId: "p1" })).toBe("/app");
	});

	it("sends a nudge about a project to its page", () => {
		expect(nudgeTarget({ kind: "goal_slipping", projectId: "p 1" })).toBe("/project/p%201");
	});

	it("sends anything else to the coach's page", () => {
		expect(nudgeTarget({ kind: "goal_met", projectId: null })).toBe("/coach");
	});
});

describe("nudgeIcon", () => {
	it("is the mood's avatar PNG", () => {
		expect(nudgeIcon("sleepy")).toBe("/pete/avatar-sleepy.png");
	});
});

describe("rememberKeys", () => {
	it("appends, and moves a key already there to the end", () => {
		expect(rememberKeys(["a", "b"], ["a", "c"])).toEqual(["b", "a", "c"]);
	});

	it("drops the oldest past the limit", () => {
		expect(rememberKeys(["a", "b", "c"], ["d"], 3)).toEqual(["b", "c", "d"]);
	});
});
