/** What an assistant asks to change. "unknown" is a newer API's kind, which this release cannot show. */
export type ChangeAsked =
	| SessionAsked
	| DaysOffAsked
	| PlanAsked
	| { kind: "unknown"; projectIds: string[] };

export interface SessionAsked {
	kind: "session";
	projectIds: string[];
	start: string; // ISO datetime
	end: string; // ISO datetime
	/** The sessions there already at that time, on any project. Known of one request, never in the list. */
	overlaps: { id: string; projectId: string; start: string; end?: string }[];
}

export interface DaysOffAsked {
	kind: "days-off";
	projectIds: string[];
	/** The days marked, YYYY-MM-DD: the range's weekdays that are no holiday. */
	days: string[];
	/** Whether the range asked for holds days that are left out. */
	someLeftOut: boolean;
	type: string;
	halfDay: boolean;
}

export interface PlanAsked {
	kind: "plan";
	projectIds: string[];
	weekOf: string; // YYYY-MM-DD, a Monday
	/** `hoursNow` is what the plan says now, undefined for no target. */
	targets: { projectId: string; hours: number; hoursNow?: number }[];
}

/** One request, waiting for the person or decided. */
export interface AssistantRequest {
	id: string;
	/** The name the assistant's token had when it asked. */
	assistant: string;
	/** Where it comes from, when it signed in and so named itself. */
	clientDomain?: string;
	change: ChangeAsked;
	state: "pending" | "approved" | "declined" | "expired";
	/** How many things the approval wrote: one, or one for each day off. */
	written: number;
	decidedAt?: string; // ISO datetime
	expiresAt: string; // ISO datetime
}
