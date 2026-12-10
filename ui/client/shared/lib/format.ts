import { parseUtcIso } from "./date";

/**
 * Format duration in minutes to a human-readable string
 * @param minutes - Duration in minutes
 * @returns Formatted string like "2h 30m" or "45m"
 */
export function formatDuration(minutes: number): string {
	// Whole minutes: a fraction of one is noise beside the hours ("2h 15m", not
	// "2h 15.00m"), and rounding the total first lets 59.6 read as "1h".
	const total = Math.round(minutes || 0);
	const hours = Math.floor(total / 60);
	const remainingMins = total % 60;
	if (hours === 0) return `${remainingMins}m`;
	if (remainingMins === 0) return `${hours}h`;
	return `${hours}h ${remainingMins}m`;
}

/** "41.5 h", "6 h", "3.25 h": the API's hundredths, without trailing zeros. */
export function hoursText(hours: number): string {
	return `${Number(hours.toFixed(2))} h`;
}

export function calculateDurationMinutes(startTime: string, endTime: string): number {
	const start = parseUtcIso(startTime);
	const end = parseUtcIso(endTime);
	return Math.max(0, (end.getTime() - start.getTime()) / 1000 / 60);
}

/**
 * Whether a session time range is valid: both parse to real dates and end is
 * strictly after start (no zero-length or negative-duration sessions).
 */
export function isValidTimeRange(startTime: string, endTime: string): boolean {
	const start = parseUtcIso(startTime).getTime();
	const end = parseUtcIso(endTime).getTime();
	if (Number.isNaN(start) || Number.isNaN(end)) return false;
	return end > start;
}

/**
 * Parse a Python timedelta string to minutes.
 * Handles "H:MM:SS", "M:SS", "N day(s), H:MM:SS".
 */
export function parseTimedeltaToMinutes(str: string): number {
	if (!str || typeof str !== "string") return 0;
	let totalSeconds = 0;
	let remaining = str;

	const dayMatch = remaining.match(/^(\d+)\s+days?\s*,?\s*/i);
	if (dayMatch) {
		totalSeconds += parseInt(dayMatch[1], 10) * 86400;
		remaining = remaining.slice(dayMatch[0].length).trim();
	}

	const parts = remaining.split(":");
	if (parts.length >= 3) {
		totalSeconds +=
			(parseInt(parts[0], 10) || 0) * 3600 +
			(parseInt(parts[1], 10) || 0) * 60 +
			(parseFloat(parts[2]) || 0);
	} else if (parts.length === 2) {
		totalSeconds += (parseInt(parts[0], 10) || 0) * 60 + (parseFloat(parts[1]) || 0);
	}

	return totalSeconds / 60;
}

export function formatSecondsToTime(totalSeconds: number): string {
	const hours = Math.floor(totalSeconds / 3600);
	const minutes = Math.floor((totalSeconds % 3600) / 60);
	const seconds = totalSeconds % 60;
	return [hours, minutes, seconds].map((val) => String(val).padStart(2, "0")).join(":");
}
