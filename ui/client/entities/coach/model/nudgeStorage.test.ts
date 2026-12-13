import { beforeEach, describe, expect, it } from "vitest";
import {
	readNudgeSwitches,
	readRaisedNudges,
	rememberRaisedNudges,
	writeNudgeSwitch,
} from "./nudgeStorage";
import { NUDGE_SWITCHES_OFF } from "./nudges";

const ALICE = "alice@example.com";
const BOB = "bob@example.com";

describe("nudge storage", () => {
	beforeEach(() => window.localStorage.clear());

	it("reads every switch off until one is turned on, and when signed out", () => {
		expect(readNudgeSwitches(ALICE)).toEqual(NUDGE_SWITCHES_OFF);
		expect(readNudgeSwitches(null)).toEqual(NUDGE_SWITCHES_OFF);
	});

	it("keeps one account's switches apart from another's", () => {
		writeNudgeSwitch(ALICE, "balance", true);
		writeNudgeSwitch(ALICE, "late_timer", true);
		writeNudgeSwitch(ALICE, "late_timer", false);
		expect(readNudgeSwitches(ALICE)).toEqual({ ...NUDGE_SWITCHES_OFF, balance: true });
		expect(readNudgeSwitches(BOB)).toEqual(NUDGE_SWITCHES_OFF);
	});

	it("reads a malformed store as off rather than throwing", () => {
		window.localStorage.setItem(`beats:nudge-switches:v1:${ALICE}`, "{not json");
		expect(readNudgeSwitches(ALICE)).toEqual(NUDGE_SWITCHES_OFF);
		window.localStorage.setItem(
			`beats:nudge-switches:v1:${ALICE}`,
			JSON.stringify({ goal_met: "yes", goal_slipping: true }),
		);
		expect(readNudgeSwitches(ALICE)).toEqual({ ...NUDGE_SWITCHES_OFF, goal_slipping: true });
	});

	it("remembers raised keys per account", () => {
		rememberRaisedNudges(ALICE, ["goal_met:p1:2026-W50"]);
		rememberRaisedNudges(ALICE, ["late_timer:2026-12-10"]);
		expect([...readRaisedNudges(ALICE)]).toEqual(["goal_met:p1:2026-W50", "late_timer:2026-12-10"]);
		expect(readRaisedNudges(BOB).size).toBe(0);
	});

	it("reads a malformed list of raised keys as none, keeping the strings", () => {
		window.localStorage.setItem(`beats:nudges-raised:v1:${ALICE}`, JSON.stringify(["a", 3, null]));
		expect([...readRaisedNudges(ALICE)]).toEqual(["a"]);
		window.localStorage.setItem(`beats:nudges-raised:v1:${ALICE}`, "oops");
		expect(readRaisedNudges(ALICE).size).toBe(0);
	});
});
