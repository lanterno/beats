import { parseUtcIso } from "@/shared/lib";

const MINUTE = 60_000;

/**
 * The minutes worked in each hour of the local day, 0 to 23. A session counts in every
 * hour it covers, past midnight too. It is walked instant by instant, from one turn of
 * the clock's hour to the next, so the hour a DST change skips gets nothing and the one
 * it repeats gets both.
 */
export function minutesByHour(sessions: { startTime: string; endTime: string }[]): number[] {
	const hours = new Array<number>(24).fill(0);
	for (const session of sessions) {
		const end = parseUtcIso(session.endTime).getTime();
		let at = parseUtcIso(session.startTime);
		while (at.getTime() < end) {
			const intoHour = at.getMinutes() * MINUTE + at.getSeconds() * 1000 + at.getMilliseconds();
			const next = Math.min(at.getTime() + 60 * MINUTE - intoHour, end);
			hours[at.getHours()] += (next - at.getTime()) / MINUTE;
			at = new Date(next);
		}
	}
	return hours;
}
