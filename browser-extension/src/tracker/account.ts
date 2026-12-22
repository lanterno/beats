/** The same view as the local one, read from a connected account. */
import { weekOf } from "../lib/time.ts";
import type { Api } from "./api.ts";
import type { View } from "./types.ts";

export async function accountView(
	api: Api,
	now: number,
	timeZone: string,
): Promise<Omit<View, "notice">> {
	const week = weekOf(now);
	// The week of New Year is in two of the heatmap's years.
	const years = [...new Set(week.map((day) => Number(day.slice(0, 4))))];
	const [active, timer, today, days] = await Promise.all([
		api.projects(),
		api.timer(),
		api.today(now),
		api.days(years, timeZone),
	]);

	const known = new Map(active.map((p) => [p.id, p]));
	if (timer.project && !known.has(timer.project.id)) known.set(timer.project.id, timer.project);
	if (today.some((s) => !known.has(s.projectId))) {
		for (const p of await api.projects({ archived: true })) {
			if (!known.has(p.id)) known.set(p.id, p);
		}
	}

	const offered = active.map((p) => p.id);
	const last = timer.lastProjectId;
	return {
		mode: "account",
		projects: [...known.values()],
		offered,
		running: timer.running,
		today,
		days: Object.fromEntries(week.map((day) => [day, days[day] ?? 0])),
		last: last && offered.includes(last) ? last : (offered[0] ?? null),
		asOf: now,
	};
}
