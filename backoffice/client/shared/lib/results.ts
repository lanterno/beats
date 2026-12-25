/**
 * The Results page's sentences (docs/backoffice.md § The pages), pure and
 * tested. Always "18 of 41" and never a percentage, which says too much of so
 * few people; and what is not over yet says the day it will be known, never a
 * zero.
 */

import type { GrowthReport, HeardOf, HoursBucket, SignupGroup } from "@/shared/api/schema";
import { APP_NAME } from "@/shared/config/brand";
import { whole } from "./format";
import { hoursOf, placeName, pressedByWeek } from "./usage";

/** What the API leaves out below this many people, and so does this page. */
const FLOOR = 5;

type Window = SignupGroup["second_day"];

/** "18 of 41", or the day it will be known on. */
export function cameBack(window: Window, of: number): string {
	return window.people === null
		? `from ${window.closes}`
		: `${whole(window.people)} of ${whole(of)}`;
}

/** One week by its Monday, joined weeks by their first day and their last. */
export function weekSpan({ since, until }: Pick<SignupGroup, "since" | "until">): string {
	const days = (Date.parse(until) - Date.parse(since)) / 86_400_000;
	return days < 7 ? since : `${since} to ${until}`;
}

/** The same in a sentence: "the week of 2026-12-07". */
export function weekOf(group: Pick<SignupGroup, "since" | "until">): string {
	const span = weekSpan(group);
	return span === group.since ? `the week of ${span}` : span;
}

export function resultsHeadline({ people, regulars }: GrowthReport["everybody"]): string {
	if (people === 0) return "Nobody has signed up yet.";
	if (!regulars) return `Nobody has become a regular yet, of ${whole(people)}.`;
	return `${whole(regulars)} of ${whole(people)} ${regulars === 1 ? "is a regular" : "are regulars"}.`;
}

/** Whom the figures leave out, which the page owes its reader. */
export function leftOut(report: Pick<GrowthReport, "own_left_out" | "members_left_out">): string {
	const { own_left_out: own, members_left_out: members } = report;
	const yours =
		own === 0
			? "No account is set as your own, so yours are counted."
			: `${whole(own)} of your own ${own === 1 ? "is" : "are"} left out.`;
	const theirs =
		members === 0
			? "Nobody was ever in an organisation."
			: `So ${members === 1 ? "is the one person" : `are the ${whole(members)} people`} who ${members === 1 ? "is or was" : "are or were"} in an organisation, since they were asked to come.`;
	return own === 0 && members > 0
		? `${yours} Left out ${members === 1 ? "is one person" : `are ${whole(members)} people`} who ${members === 1 ? "is or was" : "are or were"} in an organisation, since they were asked to come.`
		: `${yours} ${theirs}`;
}

/** The newest group whose first week is over, in a sentence. */
export function groupSentence(groups: readonly SignupGroup[]): string | null {
	const known = groups.find((group) => group.second_day.people !== null);
	if (!known) return null;
	return `Of the ${whole(known.people)} who signed up in ${weekOf(known)}, ${whole(known.second_day.people ?? 0)} came back on a second day.`;
}

/** Who came after the last group and is too few to be one. */
export function waitingSentence(
	report: Pick<GrowthReport, "waiting" | "waiting_since">,
): string | null {
	if (!report.waiting || !report.waiting_since) return null;
	const { waiting: n, waiting_since: since } = report;
	return `${whole(n)} more ${n === 1 ? "has" : "have"} signed up since the week of ${since}. They make a group once they are five.`;
}

/** Every week's answers added up: the places five people or more named, and
 * how many answers the others had. */
export function heardAllTold(rows: readonly HeardOf[]): {
	places: Array<{ place: string; people: number }>;
	others: number;
} {
	const by = new Map<string, number>();
	for (const { place, people } of rows) by.set(place, (by.get(place) ?? 0) + people);
	const ranked = [...by].sort((a, b) => b[1] - a[1]);
	return {
		places: ranked
			.filter(([, people]) => people >= FLOOR)
			.map(([place, people]) => ({ place: placeName(place), people })),
		others: ranked.reduce((sum, [, people]) => sum + (people < FLOOR ? people : 0), 0),
	};
}

const APPS: Record<string, string> = {
	beatsd: "the daemon",
	companion: "the companion",
	browser_extension: "the browser extension",
	wall_clock: "the wall clock",
};

/** What the people who are here use it with and for, as rows. */
export function usedWith(
	report: Pick<GrowthReport, "apps" | "day_jobs" | "freelancers">,
): Array<[string, string]> {
	const rows: Array<[string, string]> = report.apps.map(({ app, accounts }) => [
		`Paired ${APPS[app] ?? app}`,
		whole(accounts),
	]);
	const lately = "and logged time in the last 28 days";
	if (report.day_jobs !== null) rows.push([`Have a day job ${lately}`, whole(report.day_jobs)]);
	if (report.freelancers !== null)
		rows.push([`Do freelance work ${lately}`, whole(report.freelancers)]);
	return rows;
}

/**
 * The page as plain text, for the chat the plan is made in: totals, and no
 * group under five (PRIVACY.md says that they may be shown there).
 */
export function forClaude({
	report,
	heard,
	presses,
	weeks,
	today,
}: {
	report: GrowthReport;
	heard: readonly HeardOf[] | undefined;
	presses: Parameters<typeof pressedByWeek>[0] | undefined;
	/** The hours by week, newest last. */
	weeks: readonly HoursBucket[] | undefined;
	today: string;
}): string {
	const { everybody, since, since_then: then } = report;
	const lines = [
		`${APP_NAME}, results on ${today} (UTC)`,
		`Regulars (time in three different weeks, the last within 14 days): ${everybody.regulars ?? 0} of ${everybody.people}`,
	];
	if (since && then)
		lines.push(
			`Regulars who signed up since ${since}: ${then.regulars === null ? `${then.people} came, too few to say` : `${then.regulars} of ${then.people}`}`,
		);
	lines.push(leftOut(report), "", "By the week they signed up:");
	if (report.groups.length === 0) lines.push("- no group of five yet");
	for (const group of report.groups) {
		const { people } = group;
		lines.push(
			`- ${weekOf(group)}: ${people} signed up, ${group.logged} logged time, second day ${cameBack(group.second_day, people)}, days 7-13 ${cameBack(group.second_week, people)}, days 28-34 ${cameBack(group.fifth_week, people)}`,
		);
	}
	const waiting = waitingSentence(report);
	if (waiting) lines.push(`- ${waiting}`);
	const busy = (weeks ?? []).filter((week) => week.accounts >= FLOOR);
	if (busy.length > 0) {
		lines.push("", "Hours logged, by week, everybody:");
		for (const week of busy.slice(-8).reverse())
			lines.push(`- week of ${week.period}: ${hoursOf(week.hours)} by ${week.accounts} people`);
	}
	const { places, others } = heardAllTold(heard ?? []);
	if (places.length + others > 0) {
		lines.push("", "Where they heard of it, all told:");
		for (const { place, people } of places) lines.push(`- ${place}: ${people}`);
		if (others > 0) lines.push(`- places named by fewer than five: ${others} together`);
	}
	const used = usedWith(report);
	if (used.length > 0) lines.push("", "People who:", ...used.map(([what, n]) => `- ${what}: ${n}`));
	const pressed = pressedByWeek(presses ?? []);
	if (pressed.length > 0)
		lines.push("", "The month sheet's links:", ...pressed.map((w) => `- ${w.week}: ${w.said}`));
	return lines.join("\n");
}
