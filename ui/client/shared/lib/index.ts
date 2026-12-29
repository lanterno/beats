// Bundle labels (generated table — see scripts/gen_app_labels.py)
export { shortBundleLabel } from "./bundleLabel";
// Class name utility
export { cn } from "./cn";
// Cells of a CSV the page writes itself
export { csvCell, typedCsvCell } from "./csv";
// Date utilities
export {
	addIsoDays,
	browserTimeZone,
	describeWhen,
	earlierIso,
	formatDate,
	formatDateOnly,
	formatDateShort,
	formatShortDate,
	formatTime,
	getCurrentWeekRange,
	getDayName,
	getISOWeek,
	getMondayOfWeeksAgo,
	getWeekRange,
	isoDayIn,
	isWeekdayIso,
	laterIso,
	longDate,
	mondayOfIso,
	parseIsoDate,
	parseUtcIso,
	startOfDay,
	todayIso,
	toIsoDate,
	toLocalDatetimeLocalString,
} from "./date";
// A file to keep: fetched with the session, or written by the page
export { downloadFile, saveFile } from "./downloadFile";
// A typed name inside a file's name
export { fileSlug } from "./fileSlug";
// Flow-window aggregation (insights)
export {
	aggregateFlowBy,
	aggregateFlowByDay,
	aggregateFlowByHour,
	aggregateFlowByRepo,
	aggregateFlowByWeekday,
	type DailyFlow,
	type FlowGroupStat,
	type FlowSummary,
	flowBaseline,
	type HourlyFlow,
	type RepoStat,
	shortRepoPath,
	summarizeFlow,
	type WeekdayFlow,
} from "./flowAggregation";
// Format utilities
export {
	calculateDurationMinutes,
	formatDuration,
	formatSecondsToTime,
	hoursText,
	isValidTimeRange,
} from "./format";
// Fuzzy matching (command palette)
export { fuzzyRank } from "./fuzzyMatch";
// Menus and popovers near an edge of the screen
export { keepOnScreen } from "./keepOnScreen";
// Landing-page analytics (AHM-110)
export { leaveLanding, loadLandingAnalytics, visitorDeclined } from "./landingAnalytics";
// Money: integer minor units shown, and a typed rate, budget or hours read
export {
	BILLING_BUDGET_MINOR_MAX,
	formatMoney,
	formatRate,
	minorToInput,
	type ParsedHours,
	type ParsedMoney,
	parseHours,
	parseMoney,
	RATE_MINOR_MAX,
} from "./money";
// Offline mutation queue
export type {
	HttpMethod,
	PendingMutation,
} from "./mutationQueue";
export { cameWithInvitation, rememberReturnTo, takeReturnTo } from "./returnTo";
// Hooks
export { recordSuspension, suspensionNotice, useSuspensionNotice } from "./suspension";
// Focus for what takes the place of the focused
export { takeFocus } from "./takeFocus";
export { countryOfTimeZone } from "./timeZoneCountry";
export { asksToLog, type CommandContext, useCommandActions } from "./useCommandActions";
export { useFavicon } from "./useFavicon";
export { useInstallPrompt } from "./useInstallPrompt";
export { useInView } from "./useInView";
export { useKeyboardShortcuts } from "./useKeyboardShortcuts";
export { useLinkSecret } from "./useLinkSecret";
export { useMadeWith } from "./useMadeWith";
export { useMinute, useNow } from "./useNow";
export { useOAuthCallback } from "./useOAuthCallback";
export {
	notifySyncWork,
	onReplayed,
	type SyncSnapshot,
	timerWriteWaits,
	useSyncEngine,
	useSyncStatus,
} from "./useSyncEngine";
export type { Density, PageLayout, ThemeName } from "./useTheme";
export { DENSITIES, LAYOUTS, THEMES, useTheme } from "./useTheme";
export { useTimerNotification } from "./useTimerNotification";
export { useToday } from "./useToday";
export { useUrlParam } from "./useUrlParam";
