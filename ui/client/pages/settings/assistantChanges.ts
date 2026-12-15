/**
 * What the person's assistants changed (docs/mcp.md), on the wire and in words.
 */
import {
	type ApiAssistantChange,
	ApiAssistantChangeListSchema,
	ApiError,
	get,
	parseApiResponse,
} from "@/shared/api";
import { addIsoDays, formatDate, formatTime, parseUtcIso, todayIso, toIsoDate } from "@/shared/lib";

/** The latest changes, newest first. An API older than the record has none. */
export async function fetchChanges(): Promise<ApiAssistantChange[]> {
	try {
		return parseApiResponse(
			ApiAssistantChangeListSchema,
			await get<unknown>("/api/account/assistant-changes"),
		);
	} catch (error) {
		if (error instanceof ApiError && error.isNotFound()) return [];
		throw error;
	}
}

/** What was done, to follow the assistant's name: "started Acme". */
export function describeChange(
	change: Pick<ApiAssistantChange, "action" | "project_id" | "from_project_id">,
	nameOf: (projectId: string) => string,
): string {
	const project = nameOf(change.project_id);
	switch (change.action) {
		case "timer.start":
			return `started ${project}`;
		case "timer.stop":
			return `stopped ${project}`;
		case "timer.switch":
			return change.from_project_id
				? `switched from ${nameOf(change.from_project_id)} to ${project}`
				: `switched to ${project}`;
		default:
			return `made a change on ${project}`;
	}
}

/** "today at 02:03 PM", "yesterday at …", "Dec 3, 2026 at …", on the person's clock. */
export function describeWhen(at: string): string {
	const day = toIsoDate(parseUtcIso(at));
	const today = todayIso();
	const words =
		day === today ? "today" : day === addIsoDays(today, -1) ? "yesterday" : formatDate(at);
	return `${words} at ${formatTime(at)}`;
}
