/**
 * Session TanStack Query Hooks
 * Data fetching with caching for sessions.
 */
import { queryOptions, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback } from "react";
import type { ProjectWithDuration } from "@/entities/project";
import { projectKeys } from "@/entities/project";
import type {
	ApiBeat,
	FlowWindow,
	FlowWindowSummary,
	Gap,
	HeatmapDay,
	RhythmSlot,
} from "@/shared/api";
import {
	assistantNotesRootKey,
	billingRootKey,
	organisationsRootKey,
	retryWhileUnreachable,
} from "@/shared/api";
import {
	addIsoDays,
	formatDateShort,
	getDayName,
	mondayOfIso,
	parseIsoDate,
	parseUtcIso,
	startOfDay,
	toIsoDate,
	useMinute,
	useToday,
} from "@/shared/lib";
import type { DayProjectBreakdown, DaySummary, Session } from "../model";
import { groupSessionsByLocalDay, toApiBeat, toSession } from "../model";
import {
	deleteBeat,
	fetchAllTags,
	fetchBeats,
	fetchDailyRhythm,
	fetchFlowWindows,
	fetchFlowWindowsSummary,
	fetchGaps,
	fetchHeatmap,
	fetchRecentDrift,
	fetchTimerOffers,
	updateBeat,
} from "./sessionApi";

export const sessionKeys = {
	all: ["sessions"] as const,
	allBeats: () => [...sessionKeys.all, "all-beats"] as const,
	list: (projectId?: string) => [...sessionKeys.all, "list", projectId ?? "all"] as const,
	detail: (id: string) => [...sessionKeys.all, "detail", id] as const,
};

const allBeatsQuery = queryOptions({
	queryKey: sessionKeys.allBeats(),
	queryFn: () => fetchBeats(),
	staleTime: 15_000,
	// The sidebar's totals come from it, so it keeps trying a server it
	// cannot reach rather than giving up (shared/api/reach.ts).
	retry: retryWhileUnreachable,
});

/** Every beat, fetched once and cached; the figures below are worked out from it. */
export function useAllBeats() {
	return useQuery(allBeatsQuery);
}

/**
 * A figure worked out from all beats, and again whenever they or `figure`
 * change. It has no cache entry of its own, which would keep the old figure
 * after a write. `figure` is memoised by the caller, over the local day where
 * it depends on one.
 */
function useFigure<T>(figure: (beats: ApiBeat[]) => T) {
	return useQuery({ ...allBeatsQuery, select: figure });
}

const finishedSessions = (beats: ApiBeat[]): Session[] =>
	beats.filter((beat) => beat.start && beat.end).map(toSession);

const runs = (beat: ApiBeat): boolean => Boolean(beat.start && !beat.end);
const anyRuns = (beats: ApiBeat[]): boolean => beats.some(runs);

/** The finished sessions, and the running one as if it ended at `now`. */
const sessionsUpTo = (beats: ApiBeat[], now: number): Session[] => [
	...finishedSessions(beats),
	...beats.filter(runs).map((beat) => {
		const minutes = (now - parseUtcIso(beat.start).getTime()) / 60_000;
		return { ...toSession(beat), duration: Math.max(0, minutes) };
	}),
];

/**
 * A figure that counts the running session up to now, as the project page does
 * (docs/project-page.md). The running session is the one in the list without an end, so
 * that a list read after the stop has it once, finished.
 */
function useFigureUpToNow<T>(figure: (sessions: Session[]) => T) {
	const { data: enabled = false } = useFigure(anyRuns);
	const now = useMinute({ enabled });
	return useFigure(
		useCallback((beats: ApiBeat[]) => figure(sessionsUpTo(beats, now)), [figure, now]),
	);
}

/** The local day a session counts on: the one it started on. */
const dayOf = (session: Session): string => toIsoDate(parseUtcIso(session.startTime));

/** The sessions from a Monday to its Sunday. */
function ofWeek(sessions: Session[], mondayIso: string): Session[] {
	const nextMonday = addIsoDays(mondayIso, 7);
	return sessions.filter((s) => dayOf(s) >= mondayIso && dayOf(s) < nextMonday);
}

export function useSessions(projectId: string | undefined) {
	return useQuery({
		queryKey: sessionKeys.list(projectId),
		queryFn: async (): Promise<Session[]> => {
			const beats = await fetchBeats(projectId);
			return beats.filter((beat) => beat.start && beat.end).map(toSession);
		},
		enabled: !!projectId,
	});
}

export function useUpdateSession() {
	const queryClient = useQueryClient();

	return useMutation({
		mutationFn: async ({
			session,
			startTime,
			endTime,
			projectId,
			note,
		}: {
			session: Session;
			startTime: string;
			endTime: string;
			projectId: string;
			/** The note as edited; left out, the stored one stays (#348). */
			note?: string;
		}) => {
			const duration = (new Date(endTime).getTime() - new Date(startTime).getTime()) / 1000 / 60;
			const updatedSession: Session = {
				...session,
				startTime,
				endTime,
				projectId,
				duration,
				note: note !== undefined ? note.trim() || undefined : session.note,
			};
			// The wire rule: a string sets, "" clears, null keeps — so an edit
			// that never offered the input sends the stored note back as is.
			await updateBeat({
				...toApiBeat(updatedSession),
				note: note !== undefined ? note.trim() : (session.note ?? null),
			});
			return updatedSession;
		},
		onSuccess: () => {
			queryClient.invalidateQueries({ queryKey: sessionKeys.all });
			queryClient.invalidateQueries({ queryKey: projectKeys.all });
			// An entry's times and project are what the month's billing is made of.
			queryClient.invalidateQueries({ queryKey: billingRootKey });
			// And, on an organisation's project, what the organisation reads.
			queryClient.invalidateQueries({ queryKey: organisationsRootKey });
			// Its assistants' notes follow it to another project.
			queryClient.invalidateQueries({ queryKey: assistantNotesRootKey });
		},
	});
}

/**
 * Hook to delete a session (beat). Invalidates session and project caches so
 * the row disappears and project totals refresh, and the billing figures,
 * since the API deletes the entry's billable mark with it, and the notes
 * assistants left on it.
 */
export function useDeleteSession() {
	const queryClient = useQueryClient();

	return useMutation({
		mutationFn: (beatId: string) => deleteBeat(beatId),
		onSuccess: () => {
			queryClient.invalidateQueries({ queryKey: sessionKeys.all });
			queryClient.invalidateQueries({ queryKey: projectKeys.all });
			queryClient.invalidateQueries({ queryKey: billingRootKey });
			queryClient.invalidateQueries({ queryKey: organisationsRootKey });
			queryClient.invalidateQueries({ queryKey: assistantNotesRootKey });
		},
	});
}

/**
 * Hook for the daily summary across all projects for the current week, the
 * running session up to now
 */
export function useAllCurrentWeekSessions() {
	const today = useToday();
	return useFigureUpToNow(
		useCallback((sessions: Session[]) => calculateDailySummary(sessions, today), [today]),
	);
}

/**
 * The current week's whole minutes by project, the running session up to now.
 * From the same list as the days' totals, so that the projects add up to them.
 */
export function useWeekMinutesByProject() {
	const today = useToday();
	return useFigureUpToNow(
		useCallback(
			(sessions: Session[]) => {
				const minutes = new Map<string, number>();
				for (const s of ofWeek(sessions, mondayOfIso(today))) {
					minutes.set(s.projectId, (minutes.get(s.projectId) ?? 0) + s.duration);
				}
				for (const [id, sum] of minutes) minutes.set(id, Math.round(sum));
				return minutes;
			},
			[today],
		),
	);
}

/** The current week's sessions by local day — `groupSessionsByLocalDay` for the sidebar's shape. */
function calculateDailySummary(sessions: Session[], today: string): DaySummary[] {
	return groupSessionsByLocalDay(sessions, mondayOfIso(today)).map((day) => {
		const date = startOfDay(parseIsoDate(day.date) ?? undefined);
		return {
			date,
			dayName: getDayName(date, "long"),
			dateShort: formatDateShort(date),
			totalMinutes: day.totalMinutes,
			sessionCount: day.sessionCount,
		};
	});
}

/**
 * Hook for the weekly sessions grouped by project per day (for stacked bar chart),
 * the running one up to now
 * @param weekOffset 0 = current week, -1 = last week, etc.
 */
export function useWeeklySessionsByProject(
	projects: ProjectWithDuration[] | undefined,
	weekOffset = 0,
) {
	const today = useToday();
	return useFigureUpToNow(
		useCallback(
			(sessions: Session[]): DayProjectBreakdown[] | undefined => {
				if (!projects?.length) return undefined;
				const projectMap = new Map(projects.map((p) => [p.id, { name: p.name, color: p.color }]));
				const monday = addIsoDays(mondayOfIso(today), 7 * weekOffset);

				return groupSessionsByLocalDay(sessions, monday).map((day) => {
					const date = startOfDay(parseIsoDate(day.date) ?? undefined);

					// Group by project
					const byProject = new Map<string, number>();
					for (const s of day.sessions) {
						byProject.set(s.projectId, (byProject.get(s.projectId) || 0) + s.duration);
					}

					const segments = Array.from(byProject.entries())
						.map(([projectId, minutes]) => {
							const info = projectMap.get(projectId);
							return {
								projectId,
								projectName: info?.name || "Unknown",
								projectColor: info?.color || "var(--color-muted-foreground)",
								minutes,
							};
						})
						.sort((a, b) => b.minutes - a.minutes);

					return {
						date,
						dayName: getDayName(date, "short"),
						isToday: day.date === today,
						segments,
						totalMinutes: day.totalMinutes,
					};
				});
			},
			[projects, weekOffset, today],
		),
	);
}

/**
 * Hook for today's sessions across all projects, sorted chronologically
 */
export function useTodaySessions() {
	const today = useToday();
	return useFigure(
		useCallback(
			(beats: ApiBeat[]) =>
				finishedSessions(beats)
					.filter((s) => dayOf(s) >= today)
					.sort((a, b) => new Date(a.startTime).getTime() - new Date(b.startTime).getTime()),
			[today],
		),
	);
}

/** Yesterday's sessions across all projects, newest first. On a Monday they are last week's. */
export function useYesterdaySessions() {
	const today = useToday();
	return useFigure(
		useCallback(
			(beats: ApiBeat[]) =>
				finishedSessions(beats)
					.filter((s) => dayOf(s) === addIsoDays(today, -1))
					.sort((a, b) => new Date(b.startTime).getTime() - new Date(a.startTime).getTime()),
			[today],
		),
	);
}

/**
 * Hook for this week's sessions across all projects, sorted desc
 */
export function useThisWeekSessions() {
	const today = useToday();
	return useFigure(
		useCallback(
			(beats: ApiBeat[]) =>
				ofWeek(finishedSessions(beats), mondayOfIso(today)).sort(
					(a, b) => new Date(b.startTime).getTime() - new Date(a.startTime).getTime(),
				),
			[today],
		),
	);
}

/**
 * Filter args shared by the flow-window hooks. Each field maps directly
 * onto an optional query param of /api/signals/flow-windows; multiple
 * fields AND-compose at the API.
 */
export interface FlowFilter {
	projectId?: string;
	editorRepo?: string;
	editorLanguage?: string;
	bundleId?: string;
}

/**
 * "Now" to the minute, for a query key. With the exact instant in the key,
 * every render made a new query whose result re-rendered — a fetch loop as
 * fast as the round trip, which left the insights' flow cards loading for
 * good. A minute-old "now" is still today's flow.
 */
function nowToTheMinute(): Date {
	const now = new Date();
	now.setSeconds(0, 0);
	return now;
}

/**
 * Hook to fetch flow windows in a date range. Used by the Insights "Flow"
 * card to render today's score sparkline. Defaults to today (00:00 → now).
 *
 * The filter argument is included in the queryKey so switching projects
 * doesn't show stale data — react-query treats each (start,end,projectId,
 * editorRepo) combination as its own cache entry.
 */
export function useFlowWindows(start?: string, end?: string, filter: FlowFilter = {}) {
	const now = nowToTheMinute();
	const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate()).toISOString();
	const effectiveStart = start ?? todayStart;
	const effectiveEnd = end ?? now.toISOString();
	return useQuery({
		queryKey: [
			...sessionKeys.all,
			"flow-windows",
			effectiveStart,
			effectiveEnd,
			filter.projectId ?? "all",
			filter.editorRepo ?? "all",
			filter.editorLanguage ?? "all",
			filter.bundleId ?? "all",
		],
		queryFn: (): Promise<FlowWindow[]> => fetchFlowWindows(effectiveStart, effectiveEnd, filter),
		staleTime: 30_000,
	});
}

/**
 * The readings of the 24 hours up to whenever it asks, asked again each minute
 * and as the page comes back to the front: Settings shows them to somebody who
 * may have paired the daemon a moment ago.
 */
export function useFlowWindowsLastDay() {
	return useQuery({
		queryKey: [...sessionKeys.all, "flow-windows-last-day"],
		queryFn: (): Promise<FlowWindow[]> => {
			const now = Date.now();
			return fetchFlowWindows(
				new Date(now - 24 * 60 * 60 * 1000).toISOString(),
				new Date(now).toISOString(),
			);
		},
		refetchInterval: 60_000,
		refetchOnWindowFocus: true,
	});
}

/**
 * Hook to fetch the last [days] days of flow windows. Used by FlowThisWeek
 * to plot a daily-trend bar chart. Defaults to 7 days, anchored to "now"
 * so the freshness varies smoothly throughout the day.
 */
export function useFlowWindowsLastDays(days = 7, filter: FlowFilter = {}) {
	const now = nowToTheMinute();
	const start = new Date(now);
	start.setDate(start.getDate() - days);
	start.setHours(0, 0, 0, 0);
	const startIso = start.toISOString();
	const endIso = now.toISOString();
	return useQuery({
		queryKey: [
			...sessionKeys.all,
			"flow-windows-range",
			days,
			startIso,
			endIso,
			filter.projectId ?? "all",
			filter.editorRepo ?? "all",
			filter.editorLanguage ?? "all",
			filter.bundleId ?? "all",
		],
		queryFn: (): Promise<FlowWindow[]> => fetchFlowWindows(startIso, endIso, filter),
		staleTime: 5 * 60_000,
	});
}

/**
 * The daemon's timer offers, asked for once a minute, as often as it has anything new.
 * Pass false while a timer runs: there is nothing to offer then.
 */
export function useTimerOffers(enabled: boolean) {
	return useQuery({
		queryKey: [...sessionKeys.all, "timer-offers"],
		queryFn: fetchTimerOffers,
		enabled,
		refetchInterval: 60_000,
		refetchOnWindowFocus: true,
		staleTime: 0,
	});
}

/**
 * Hook to fetch single round-trip aggregate flow stats for the slice
 * `[start, end]` under the given filter. Used by headline cards (the
 * Index page's FlowHeadline) that just want avg/peak/count + the top
 * bucket on each axis without paginating every row.
 *
 * Defaults to today (00:00 → now) when start/end aren't provided so
 * call sites that just want "today's flow" can pass nothing.
 */
export function useFlowWindowsSummary(start?: string, end?: string, filter: FlowFilter = {}) {
	const now = nowToTheMinute();
	const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate()).toISOString();
	const effectiveStart = start ?? todayStart;
	const effectiveEnd = end ?? now.toISOString();
	return useQuery({
		queryKey: [
			...sessionKeys.all,
			"flow-windows-summary",
			effectiveStart,
			effectiveEnd,
			filter.projectId ?? "all",
			filter.editorRepo ?? "all",
			filter.editorLanguage ?? "all",
			filter.bundleId ?? "all",
		],
		queryFn: (): Promise<FlowWindowSummary> =>
			fetchFlowWindowsSummary(effectiveStart, effectiveEnd, filter),
		staleTime: 30_000,
	});
}

/** One week of the trend series — start of the ISO week (Monday 00:00
 * local) plus the avg + count from /summary. */
export interface WeeklyFlowPoint {
	weekStart: string; // YYYY-MM-DD
	avg: number;
	count: number;
}

/**
 * Hook to fetch a flow-score trend over the last [weeks] ISO weeks.
 * Fans out one /summary call per week in parallel and returns the
 * chronological series — used by the FlowTrend card to plot "are
 * you trending up or down?" over the quarter.
 *
 * Returns nulls for any week the API call fails so the chart can
 * still render the rest of the series rather than failing globally.
 *
 * Why per-week round-trips instead of a single bucketed endpoint:
 * /summary already exists and 12 lightweight calls cost less than
 * fetching the full window list and reducing client-side. If this
 * grows to many users we'll move it server-side.
 */
export function useWeeklyFlowTrend(weeks = 12, filter: FlowFilter = {}) {
	const ranges = computeWeekRanges(weeks);
	return useQuery({
		queryKey: [
			...sessionKeys.all,
			"flow-windows-weekly-trend",
			weeks,
			ranges[0]?.start ?? "",
			filter.projectId ?? "all",
			filter.editorRepo ?? "all",
			filter.editorLanguage ?? "all",
			filter.bundleId ?? "all",
		],
		queryFn: async (): Promise<WeeklyFlowPoint[]> => {
			const summaries = await Promise.all(
				ranges.map(async (r) => {
					try {
						return await fetchFlowWindowsSummary(r.start, r.end, filter);
					} catch {
						return null;
					}
				}),
			);
			return ranges.map((r, i) => ({
				weekStart: r.weekStartKey,
				avg: summaries[i]?.avg ?? 0,
				count: summaries[i]?.count ?? 0,
			}));
		},
		staleTime: 5 * 60_000,
	});
}

/** Build [weeks] consecutive ISO-week ranges ending at the current
 * week. Each range is the local Monday 00:00 → following Monday 00:00,
 * sorted oldest-first so the trend reads left-to-right. Exported only
 * for tests; callers should use useWeeklyFlowTrend. */
export function computeWeekRanges(
	weeks: number,
	now: Date = new Date(),
): { start: string; end: string; weekStartKey: string }[] {
	const monday = new Date(now);
	const dow = monday.getDay(); // 0 = Sunday, 1 = Monday
	const daysToMonday = dow === 0 ? 6 : dow - 1;
	monday.setDate(monday.getDate() - daysToMonday);
	monday.setHours(0, 0, 0, 0);

	const out: { start: string; end: string; weekStartKey: string }[] = [];
	for (let i = weeks - 1; i >= 0; i--) {
		const start = new Date(monday);
		start.setDate(monday.getDate() - i * 7);
		const end = new Date(start);
		end.setDate(start.getDate() + 7);
		out.push({
			start: start.toISOString(),
			end: end.toISOString(),
			weekStartKey: weekKey(start),
		});
	}
	return out;
}

function weekKey(d: Date): string {
	const y = d.getFullYear();
	const m = String(d.getMonth() + 1).padStart(2, "0");
	const day = String(d.getDate()).padStart(2, "0");
	return `${y}-${m}-${day}`;
}

/**
 * Hook to fetch contribution heatmap for a year, optionally filtered by project and/or tag
 */
export function useHeatmap(year: number, projectId?: string, tag?: string) {
	return useQuery({
		queryKey: [...sessionKeys.all, "heatmap", year, projectId ?? "all", tag ?? "all"],
		queryFn: (): Promise<HeatmapDay[]> => fetchHeatmap(year, projectId, tag),
		staleTime: 60_000,
	});
}

/**
 * Hook to fetch daily rhythm chart data, optionally filtered by project and/or tag
 */
export function useDailyRhythm(period: string, projectId?: string, tag?: string) {
	return useQuery({
		queryKey: [...sessionKeys.all, "rhythm", period, projectId ?? "all", tag ?? "all"],
		queryFn: (): Promise<RhythmSlot[]> => fetchDailyRhythm(period, projectId, tag),
		staleTime: 60_000,
	});
}

/**
 * Hook to compute per-project time breakdown for a period
 */
export function useProjectBreakdown(period: "week" | "month" | "year" | "all", tag?: string) {
	const today = useToday();
	return useFigure(
		useCallback(
			(beats: ApiBeat[]) => {
				const sessions = finishedSessions(beats);
				let filtered = sessions;
				if (period === "week") filtered = ofWeek(sessions, mondayOfIso(today));
				// "YYYY-MM" and "YYYY": what the days of a month and of a year begin with.
				if (period === "month")
					filtered = sessions.filter((s) => dayOf(s).startsWith(today.slice(0, 7)));
				if (period === "year")
					filtered = sessions.filter((s) => dayOf(s).startsWith(today.slice(0, 4)));

				if (tag) {
					filtered = filtered.filter((s) => s.tags.includes(tag));
				}

				const byProject = new Map<string, number>();
				for (const s of filtered) {
					byProject.set(s.projectId, (byProject.get(s.projectId) || 0) + s.duration);
				}

				return Array.from(byProject.entries())
					.map(([projectId, minutes]) => ({ projectId, minutes }))
					.sort((a, b) => b.minutes - a.minutes);
			},
			[period, tag, today],
		),
	);
}

/**
 * Hook to compute streak data from all beats
 */
export function useStreaks() {
	const today = useToday();
	return useFigure(
		useCallback((beats: ApiBeat[]) => calculateStreaks(finishedSessions(beats), today), [today]),
	);
}

/** The days in a row with a session: the run that ends today, and the longest there was. */
function calculateStreaks(sessions: Session[], today: string) {
	const days = new Set(sessions.map(dayOf));

	let current = 0;
	while (days.has(addIsoDays(today, -current))) current++;

	let longest = 0;
	let run = 0;
	for (const day of [...days].sort()) {
		run = days.has(addIsoDays(day, -1)) ? run + 1 : 1;
		longest = Math.max(longest, run);
	}

	return { current, longest };
}

/**
 * Hook for last week's total minutes, for comparison
 */
export function useLastWeekTotal() {
	const today = useToday();
	return useFigure(
		useCallback(
			(beats: ApiBeat[]) => ({
				lastWeekMinutes: ofWeek(finishedSessions(beats), addIsoDays(mondayOfIso(today), -7)).reduce(
					(sum, s) => sum + s.duration,
					0,
				),
			}),
			[today],
		),
	);
}

export function useAllTags() {
	return useQuery({
		queryKey: [...sessionKeys.all, "tags"],
		queryFn: fetchAllTags,
		staleTime: 60_000,
	});
}

/**
 * Hook to fetch recent drift (distraction) events. Pass a day-start ISO as
 * `since` to scope to "today". Returns [] when the daemon's shield isn't
 * recording drift, so callers should hide the UI on an empty result.
 */
export function useRecentDrift(since?: string, limit = 100) {
	return useQuery({
		queryKey: [...sessionKeys.all, "recent-drift", since ?? "default", limit],
		queryFn: () => fetchRecentDrift(since, limit),
		staleTime: 60_000,
	});
}

/**
 * Hook to fetch untracked gaps for a given date (defaults to today)
 */
export function useGaps(targetDate?: string) {
	const today = useToday();
	const dateStr = targetDate ?? today;
	return useQuery<Gap[]>({
		queryKey: [...sessionKeys.all, "gaps", dateStr],
		queryFn: () => fetchGaps(dateStr),
		staleTime: 30_000,
	});
}
