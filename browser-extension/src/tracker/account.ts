/** The same view as the local one, read from a connected account. */
import type { Api } from "./api.ts";
import type { View } from "./types.ts";

export async function accountView(
	api: Api,
	now: number,
	timeZone: string,
): Promise<Omit<View, "notice">> {
	const [active, timer, ...weeks] = await Promise.all([
		api.projects(),
		api.timer(),
		api.week(now, 0, timeZone),
		api.week(now, 1, timeZone),
	]);
	const sessions = weeks.flat();

	const known = new Map(active.map((p) => [p.id, p]));
	if (timer.project && !known.has(timer.project.id)) known.set(timer.project.id, timer.project);
	const named = new Set(sessions.map((s) => s.projectId));
	if ([...named].some((id) => !known.has(id))) {
		for (const p of await api.projects({ archived: true })) {
			if (named.has(p.id)) known.set(p.id, p);
		}
	}

	const offered = active.map((p) => p.id);
	const last = timer.lastProjectId;
	return {
		mode: "account",
		projects: [...known.values()],
		offered,
		running: timer.running,
		sessions,
		last: last && offered.includes(last) ? last : (offered[0] ?? null),
		asOf: now,
	};
}
