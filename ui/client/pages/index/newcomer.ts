import type { ApiBeat } from "@/shared/api";
import { parseUtcIso } from "@/shared/lib";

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
