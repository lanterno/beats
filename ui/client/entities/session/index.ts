/**
 * Session Entity - public API
 *
 * This entity represents a work session (beat) in the time tracking system.
 * Following FSD conventions, this module exports:
 * - Model: types, domain logic, mappers
 * - API: data fetching hooks and functions
 * - UI: presentational components
 */

// API layer
export type { DriftEvent, TimerOffer } from "./api";
export {
	fetchBeats,
	sessionKeys,
	useAllBeats,
	useAllCurrentWeekSessions,
	useAllTags,
	useDailyRhythm,
	useDeleteSession,
	useFlowWindows,
	useFlowWindowsLastDay,
	useFlowWindowsLastDays,
	useFlowWindowsSummary,
	useGaps,
	useHeatmap,
	useLastWeekTotal,
	useProjectBreakdown,
	useRecentDrift,
	useSessions,
	useStreaks,
	useThisWeekSessions,
	useTimerOffers,
	useTodaySessions,
	useUpdateSession,
	useWeeklyFlowTrend,
	useWeeklySessionsByProject,
	useWeekMinutesByProject,
	useYesterdaySessions,
} from "./api";
// Model layer
export type {
	DayProjectBreakdown,
	DayProjectSegment,
	DaySummary,
	ProjectOption,
	Session,
} from "./model";
export { groupSessionsByLocalDay, toSession } from "./model";

// UI layer
export { SessionEditForm } from "./ui";
