/**
 * The running timer, when it runs on this project: the page's "→ now" row
 * and the live dot beside Worked. Subscribes with the timer's own query key
 * so the sidebar's refetch is the page's too — no second poll. The live
 * row's duration moves between refetches on `useNow` (`shared/lib`).
 *
 * `useCountedBeat` is the timer on another project whose hours the contract on
 * this one counts: it moves this page's figures as well, and is no session here.
 */

import { useQuery } from "@tanstack/react-query";
import { useProjects } from "@/entities/project";
import { fetchTimerStatus, timerStatusKey } from "@/features/timer";
import { parseUtcIso, toIsoDate } from "@/shared/lib";

export interface RunningBeat {
	/** When it started, as the API reports it (UTC ISO). */
	since: string;
}

export function useRunningBeat(projectId: string | undefined): RunningBeat | null {
	const { data } = useQuery({ queryKey: timerStatusKey, queryFn: fetchTimerStatus });
	if (!projectId || !data?.isBeating || !data.since) return null;
	if (data.project?.id !== projectId) return null;
	return { since: data.since };
}

export interface CountedBeat extends RunningBeat {
	/** The project it runs on. */
	on: string;
}

export function useCountedBeat(projectId: string | undefined): CountedBeat | null {
	const { data } = useQuery({ queryKey: timerStatusKey, queryFn: fetchTimerStatus });
	const { data: projects } = useProjects();
	if (!projectId || !data?.isBeating || !data.since) return null;
	const project = projects?.find((p) => p.id === data.project?.id);
	const countedBy = project?.organisation?.countedBy;
	if (!project || countedBy?.projectId !== projectId) return null;
	if (toIsoDate(parseUtcIso(data.since)) < (countedBy.keptBefore ?? countedBy.fromDay)) return null;
	return { since: data.since, on: project.name };
}
