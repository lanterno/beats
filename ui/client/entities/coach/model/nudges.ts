/**
 * Pete's nudges as the web app raises them (`GET /api/coach/nudges`,
 * api/src/beats/coach/README.md § *Pete speaks first*): which switch answers
 * for a kind, reading one entry defensively, which to raise, and where a
 * click goes. Pure, and the same rules as the companion's poller
 * (`parseNudge` and `Prefs.nudgeSwitch` in companion/lib).
 */

import type { Schemas } from "@/shared/api";
import type { PeteMood } from "@/shared/ui";

export type NudgeKind = Schemas["NudgeKind"];

/** One switch in Settings. The day job's two balance kinds share one. */
export type NudgeSwitchId = "goal_slipping" | "goal_met" | "balance" | "late_timer";

export type NudgeSwitches = Record<NudgeSwitchId, boolean>;

/** The switches in Settings, in order, worded as the companion's. */
export const NUDGE_SWITCHES: readonly { id: NudgeSwitchId; title: string; description: string }[] =
	[
		{
			id: "goal_slipping",
			title: "Goal slipping",
			description: "Behind a week's goal, with days left to catch up",
		},
		{ id: "goal_met", title: "Goal met", description: "A week's hours reach the goal" },
		{
			id: "balance",
			title: "Balance far off",
			description: "A day job's week closing well over, or well owed",
		},
		{
			id: "late_timer",
			title: "Timer running late",
			description: "Still going late in the evening",
		},
	];

/**
 * Off on the web, unlike the companion: a browser asks before a site may
 * notify, and that prompt should come from the person turning a switch on.
 */
export const NUDGE_SWITCHES_OFF: NudgeSwitches = {
	goal_slipping: false,
	goal_met: false,
	balance: false,
	late_timer: false,
};

/**
 * A Record, so a kind added to the API's enum fails the build until it has a
 * switch; read through a Map, so a kind like `toString` finds nothing.
 */
const SWITCH_FOR_KIND: ReadonlyMap<string, NudgeSwitchId> = new Map(
	Object.entries({
		goal_slipping: "goal_slipping",
		goal_met: "goal_met",
		balance_high: "balance",
		balance_owed: "balance",
		late_timer: "late_timer",
	} satisfies Record<NudgeKind, NudgeSwitchId>),
);

/** The switch that answers for a kind, or null for a kind this build does not know. */
export function nudgeSwitchFor(kind: string): NudgeSwitchId | null {
	return SWITCH_FOR_KIND.get(kind) ?? null;
}

export function anyNudgeOn(switches: NudgeSwitches): boolean {
	return Object.values(switches).some(Boolean);
}

const MOODS: readonly PeteMood[] = ["happy", "thinking", "joy", "worried", "sleepy"];

export interface Nudge {
	key: string;
	kind: NudgeKind;
	mood: PeteMood;
	title: string;
	body: string;
	projectId: string | null;
}

function text(value: unknown): string | null {
	return typeof value === "string" && value.trim() !== "" ? value : null;
}

/**
 * Reads one entry of the list, or null when the key, the kind, the title or
 * the body is missing, blank or not a string, or the kind is one this build
 * has no switch for: there is nothing to dedupe on, nothing could turn it
 * off, or there is nothing to say. A mood this build does not draw reads as
 * happy, and a blank project as none.
 */
export function parseNudge(raw: unknown): Nudge | null {
	if (typeof raw !== "object" || raw === null) return null;
	const entry = raw as Record<string, unknown>;
	const key = text(entry.key);
	const kind = text(entry.kind);
	const title = text(entry.title);
	const body = text(entry.body);
	if (key === null || kind === null || title === null || body === null) return null;
	if (nudgeSwitchFor(kind) === null) return null;
	const mood = MOODS.find((m) => m === entry.mood) ?? "happy";
	return { key, kind: kind as NudgeKind, mood, title, body, projectId: text(entry.project_id) };
}

/**
 * The nudges to raise now, in the API's order: whole, switched on, and not
 * raised before (nor twice in one list). One that is incomplete or switched
 * off is left out without being remembered, so it can still be raised once
 * it arrives whole, or once its switch is turned on while it still holds.
 */
export function nudgesToRaise(
	raw: unknown,
	switches: NudgeSwitches,
	raised: ReadonlySet<string>,
): Nudge[] {
	if (!Array.isArray(raw)) return [];
	const seen = new Set(raised);
	const out: Nudge[] = [];
	for (const entry of raw) {
		const nudge = parseNudge(entry);
		if (nudge === null) continue;
		const id = nudgeSwitchFor(nudge.kind);
		if (id === null || !switches[id] || seen.has(nudge.key)) continue;
		seen.add(nudge.key);
		out.push(nudge);
	}
	return out;
}

/**
 * Where a click on the notification goes: a late timer to Today, where Stop
 * is; anything about a project to its page; anything else to Pete's.
 */
export function nudgeTarget(nudge: Pick<Nudge, "kind" | "projectId">): string {
	if (nudge.kind === "late_timer") return "/app";
	if (nudge.projectId) return `/project/${encodeURIComponent(nudge.projectId)}`;
	return "/coach";
}

/** Pete's face for the notification, the PNG `scripts/gen_pete.py` writes. */
export function nudgeIcon(mood: PeteMood): string {
	return `/pete/avatar-${mood}.png`;
}

/** How many raised keys are kept: each is one nudge in one period, so a few weeks' worth. */
export const RAISED_KEYS_KEPT = 200;

/**
 * The remembered keys with `keys` appended, oldest dropped past `limit`.
 * A key already there moves to the end rather than appearing twice.
 */
export function rememberKeys(
	stored: readonly string[],
	keys: readonly string[],
	limit = RAISED_KEYS_KEPT,
): string[] {
	const adding = new Set(keys);
	const next = [...stored.filter((k) => !adding.has(k)), ...adding];
	return next.slice(Math.max(0, next.length - limit));
}
