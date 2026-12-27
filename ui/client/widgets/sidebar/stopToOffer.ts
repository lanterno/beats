import { parseUtcIso, toIsoDate } from "@/shared/lib";

const HOUR = 60 * 60 * 1000;
/** As long as a shift may be: a timer older than this was left running. */
const SHIFT = 12 * HOUR;

/**
 * Where "Custom stop" opens: now, but for a timer left running since an earlier day on that
 * day, at this time of day. A night shift is still going on the next morning, and is corrected
 * by its time alone. Where that is not after the start it is an hour after it, since
 * an empty session is never what is meant; and never later than now.
 */
export function stopToOffer(since: string | null, now: Date): Date {
	if (!since) return now;
	const start = parseUtcIso(since);
	const sameDay = toIsoDate(start) === toIsoDate(now);
	if (sameDay || now.getTime() - start.getTime() <= SHIFT) return now;
	const thatDay = new Date(start);
	thatDay.setHours(now.getHours(), now.getMinutes(), 0, 0);
	const offered = thatDay > start ? thatDay : new Date(start.getTime() + HOUR);
	return offered < now ? offered : now;
}
