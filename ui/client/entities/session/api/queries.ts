/**
 * Session TanStack Query Hooks
 * Data fetching with caching for sessions.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ProjectWithDuration } from "@/entities/project";
import { projectKeys } from "@/entities/project";
import type { FlowWindow, FlowWindowSummary, Gap, HeatmapDay, RhythmSlot } from "@/shared/api";
import {
	assistantNotesRootKey,
	billingRootKey,
	organisationsRootKey,
	retryWhileUnreachable,
} from "@/shared/api";
import {
	formatDateShort,
	getCurrentWeekRange,
	getDayName,
	getWeekRange,
	parseIsoDate,
	parseUtcIso,
	startOfDay,
	toIsoDate,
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

/**
 * Shared base query: fetches all beats once and caches them.
 * Other hooks select/derive from this to avoid duplicate HTTP requests.
 */
export function useAllBeats() {
	return useQuery({
		queryKey: sessionKeys.allBeats(),
		queryFn: () => fetchBeats(),
		staleTime: 15_000,
		// The sidebar's totals come from it, so it keeps trying a server it
		// cannot reach rather than giving up (shared/api/reach.ts).
		retry: retryWhileUnreachable,
	});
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
		onSuccess: (_, variables) => {
			// Invalidate related queries
			queryClient.invalidateQueries({
				queryKey: sessionKeys.list(variables.session.projectId),
			});
			queryClient.invalidateQueries({
				queryKey: sessionKeys.list(variables.projectId),
			});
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
 * Hook to fetch aggregated daily summary across all projects for the current week
 */
export function useAllCurrentWeekSessions() {
	const { data: allBeats } = useAllBeats();
	return useQuery({
		queryKey: [...sessionKeys.all, "all-week"],
		queryFn: (): DaySummary[] => {
			const sessions = (allBeats ?? []).filter((beat) => beat.start && beat.end).map(toSession);
			return calculateDailySummary(sessions);
		},
		enabled: !!allBeats,
		staleTime: 30_000,
	});
}

/** The current week's sessions by local day — `groupSessionsByLocalDay` for the sidebar's shape. */
function calculateDailySummary(sessions: Session[]): DaySummary[] {
	const { start: weekStart } = getCurrentWeekRange();
	return groupSessionsByLocalDay(sessions, toIsoDate(weekStart)).map((day) => {
		const date = startOfDay(parseIsoDate(day.date) ?? weekStart);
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
 * Hook to fetch weekly sessions grouped by project per day (for stacked bar chart)
 * @param weekOffset 0 = current week, -1 = last week, etc.
 */
export function useWeeklySessionsByProject(
	projects: ProjectWithDuration[] | undefined,
	weekOffset = 0,
) {
	const { data: allBeats } = useAllBeats();
	return useQuery({
		queryKey: [
			...sessionKeys.all,
			"weekly-by-project",
			weekOffset,
			projects?.map((p) => p.id).join(","),
		],
		queryFn: (): DayProjectBreakdown[] => {
			const sessions = (allBeats ?? []).filter((beat) => beat.start && beat.end).map(toSession);

			const { start: weekStart, end: weekEnd } = getWeekRange(weekOffset);
			const weeklySessions = sessions.filter((session) => {
				const d = parseUtcIso(session.startTime);
				return d >= weekStart && d <= weekEnd;
			});

			const projectMap = new Map(
				(projects || []).map((p) => [p.id, { name: p.name, color: p.color }]),
			);

			const today = startOfDay();

			return Array.from({ length: 7 }, (_, i) => {
				const dayDate = new Date(weekStart);
				dayDate.setDate(weekStart.getDate() + i);
				dayDate.setHours(0, 0, 0, 0);

				const dayEnd = new Date(dayDate);
				dayEnd.setHours(23, 59, 59, 999);

				const daySessions = weeklySessions.filter((s) => {
					const d = parseUtcIso(s.startTime);
					return d >= dayDate && d <= dayEnd;
				});

				// Group by project
				const byProject = new Map<string, number>();
				for (const s of daySessions) {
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
					date: dayDate,
					dayName: getDayName(dayDate, "short"),
					isToday: dayDate.getTime() === today.getTime(),
					segments,
					totalMinutes: segments.reduce((sum, s) => sum + s.minutes, 0),
				};
			});
		},
		enabled: !!projects?.length && !!allBeats,
		staleTime: 30_000,
	});
}

/**
 * Hook to fetch today's sessions across all projects, sorted chronologically
 */
export function useTodaySessions() {
	const { data: allBeats } = useAllBeats();
	return useQuery({
		queryKey: [...sessionKeys.all, "today"],
		queryFn: (): Session[] => {
			const sessions = (allBeats ?? []).filter((beat) => beat.start && beat.end).map(toSession);
			const today = startOfDay();
			return sessions
				.filter((s) => parseUtcIso(s.startTime) >= today)
				.sort((a, b) => new Date(a.startTime).getTime() - new Date(b.startTime).getTime());
		},
		enabled: !!allBeats,
		staleTime: 15_000,
	});
}

/**
 * Hook to fetch this week's sessions across all projects, sorted desc
 */
export function useThisWeekSessions() {
	const { data: allBeats } = useAllBeats();
	return useQuery({
		queryKey: [...sessionKeys.all, "this-week"],
		queryFn: (): Session[] => {
			const sessions = (allBeats ?? []).filter((beat) => beat.start && beat.end).map(toSession);
			const { start, end } = getCurrentWeekRange();
			return sessions
				.filter((s) => {
					const d = parseUtcIso(s.startTime);
					return d >= start && d <= end;
				})
				.sort((a, b) => new Date(b.startTime).getTime() - new Date(a.startTime).getTime());
		},
		enabled: !!allBeats,
		staleTime: 30_000,
	});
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
	const { data: allBeats } = useAllBeats();
	return useQuery({
		queryKey: [...sessionKeys.all, "project-breakdown", period, tag ?? "all"],
		queryFn: () => {
			const sessions = (allBeats ?? []).filter((b) => b.start && b.end).map(toSession);

			const now = new Date();
			let filtered = sessions.filter((s) => {
				const d = parseUtcIso(s.startTime);
				if (period === "week") {
					const { start, end } = getCurrentWeekRange();
					return d >= start && d <= end;
				}
				if (period === "month") {
					return d.getMonth() === now.getMonth() && d.getFullYear() === now.getFullYear();
				}
				if (period === "year") {
					return d.getFullYear() === now.getFullYear();
				}
				return true;
			});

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
		enabled: !!allBeats,
		staleTime: 60_000,
	});
}

/**
 * Hook to compute streak data from all beats
 */
export function useStreaks() {
	const { data: allBeats } = useAllBeats();
	return useQuery({
		queryKey: [...sessionKeys.all, "streaks"],
		queryFn: () => {
			const sessions = (allBeats ?? []).filter((b) => b.start && b.end);

			// Collect unique dates with sessions
			const datesSet = new Set<string>();
			for (const s of sessions) {
				const d = parseUtcIso(s.start);
				datesSet.add(d.toDateString());
			}

			// Sort dates ascending
			const dates = Array.from(datesSet)
				.map((d) => new Date(d))
				.sort((a, b) => a.getTime() - b.getTime());

			if (dates.length === 0) return { current: 0, longest: 0 };

			// Calculate current streak (working backwards from today)
			const today = startOfDay();

			let current = 0;
			const cursor = new Date(today);
			while (true) {
				if (datesSet.has(cursor.toDateString())) {
					current++;
					cursor.setDate(cursor.getDate() - 1);
				} else {
					break;
				}
			}

			// Calculate longest streak
			let longest = 1;
			let run = 1;
			for (let i = 1; i < dates.length; i++) {
				const diff = (dates[i].getTime() - dates[i - 1].getTime()) / (1000 * 60 * 60 * 24);
				if (Math.round(diff) === 1) {
					run++;
					longest = Math.max(longest, run);
				} else {
					run = 1;
				}
			}

			return { current, longest };
		},
		enabled: !!allBeats,
		staleTime: 60_000,
	});
}

/**
 * Hook to fetch last week's total minutes for comparison
 */
export function useLastWeekTotal() {
	const { data: allBeats } = useAllBeats();
	return useQuery({
		queryKey: [...sessionKeys.all, "last-week-total"],
		queryFn: () => {
			const sessions = (allBeats ?? []).filter((b) => b.start && b.end).map(toSession);
			const { start, end } = getWeekRange(-1);

			const lastWeekMinutes = sessions
				.filter((s) => {
					const d = parseUtcIso(s.startTime);
					return d >= start && d <= end;
				})
				.reduce((sum, s) => sum + s.duration, 0);

			return { lastWeekMinutes };
		},
		enabled: !!allBeats,
		staleTime: 60_000,
	});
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
	const dateStr = targetDate ?? new Date().toISOString().slice(0, 10);
	return useQuery<Gap[]>({
		queryKey: [...sessionKeys.all, "gaps", dateStr],
		queryFn: () => fetchGaps(dateStr),
		staleTime: 30_000,
	});
}
