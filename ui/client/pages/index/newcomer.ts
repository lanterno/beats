import type { ApiBeat } from "@/shared/api";
import { parseUtcIso } from "@/shared/lib";

const DAY = 24 * 60 * 60 * 1000;

/**
 * How many days with finished sessions before the home page scores, briefs and draws a week.
 * Below that they are about nothing: the score counts finished sessions only, so an account
 * a day old is graded in the red for the days before it existed.
 */
const DAYS_BEFORE_FIGURES = 3;

export function hasEnoughForFigures(beats: ApiBeat[]): boolean {
	const days = new Set<string>();
	for (const beat of beats) {
		if (beat.start && beat.end) days.add(parseUtcIso(beat.start).toDateString());
	}
	return days.size >= DAYS_BEFORE_FIGURES;
}

/** How long after the first session it is still asked where somebody heard of the product. */
const DAYS_ASKED = 14;

/** Whether somebody has finished a session and began not long ago. */
export function hasJustBegun(beats: ApiBeat[], now: Date): boolean {
	if (!beats.some((beat) => beat.start && beat.end)) return false;
	return beats.every(
		(beat) => !beat.start || now.getTime() - parseUtcIso(beat.start).getTime() < DAYS_ASKED * DAY,
	);
}
