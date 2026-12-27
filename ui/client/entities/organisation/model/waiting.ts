/**
 * What waits on a decider in an organisation, and how it is said: the numbers
 * the organisation's tabs, its card on the index and the sidebar all wear.
 */

export interface WaitingDecisions {
	/** People asking to join, whom an admin lets in. */
	joinRequests: number;
	/** Asks for days off, a range counting once. */
	absences: number;
	/** Submitted months. */
	timesheets: number;
}

/** "2 requests for days off, 1 submitted month and 1 request to join", or "" for nothing. */
export function describeWaiting(waiting: WaitingDecisions & { invitations?: number }): string {
	const some = (n: number, one: string, many: string) =>
		n > 0 ? [`${n} ${n === 1 ? one : many}`] : [];
	const parts = [
		...some(waiting.invitations ?? 0, "invitation", "invitations"),
		...some(waiting.absences, "request for days off", "requests for days off"),
		...some(waiting.timesheets, "submitted month", "submitted months"),
		...some(waiting.joinRequests, "request to join", "requests to join"),
	];
	if (parts.length < 2) return parts.join("");
	return `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
}
