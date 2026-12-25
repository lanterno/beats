/**
 * Days off are asked for and answered one day each; people mean "the 7th to the
 * 18th". A run is the requests that are one ask: the same person, project, kind,
 * note and answer, on days with nothing between them but a weekend. A holiday
 * between two of them makes two runs, since the reader's calendar isn't here.
 */
import { addIsoDays, formatDateOnly, parseIsoDate } from "@/shared/lib";
import type { AbsenceRequest } from "./types";

export interface RequestRun {
	/** What every day of it shares, and its first day's id and date. */
	first: AbsenceRequest;
	through: string;
	requests: AbsenceRequest[];
}

function isWeekend(iso: string): boolean {
	return (parseIsoDate(iso)?.getDay() ?? 1) % 6 === 0;
}

function follows(date: string, last: string): boolean {
	let next = addIsoDays(last, 1);
	while (next < date && isWeekend(next)) next = addIsoDays(next, 1);
	return next === date;
}

function sameAsk(r: AbsenceRequest): string {
	return JSON.stringify([
		r.userId,
		r.projectId,
		r.type,
		r.halfDay,
		r.note ?? "",
		r.status,
		r.decidedBy ?? "",
		r.comment ?? "",
	]);
}

/** The runs, in the order their first-listed request came in. */
export function requestRuns(requests: AbsenceRequest[]): RequestRun[] {
	const place = new Map(requests.map((r, i) => [r.id, i]));
	const open = new Map<string, RequestRun>();
	const runs: RequestRun[] = [];
	for (const request of [...requests].sort((a, b) => a.date.localeCompare(b.date))) {
		const key = sameAsk(request);
		const run = open.get(key);
		if (run && follows(request.date, run.through)) {
			run.requests.push(request);
			run.through = request.date;
			continue;
		}
		const fresh = { first: request, through: request.date, requests: [request] };
		open.set(key, fresh);
		runs.push(fresh);
	}
	const listed = (run: RequestRun) =>
		Math.min(...run.requests.map((r) => place.get(r.id) ?? Number.POSITIVE_INFINITY));
	return runs.sort((a, b) => listed(a) - listed(b));
}

/** "18 Nov 2026", or "7 Dec 2026 – 18 Dec 2026 · 10 days". */
export function runDates(run: RequestRun): string {
	const from = formatDateOnly(run.first.date);
	if (run.requests.length === 1) return from;
	return `${from} – ${formatDateOnly(run.through)} · ${run.requests.length} days`;
}
