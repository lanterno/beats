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
		case "note.leave":
			return `left a note on ${project}`;
		case "session.log":
			return `added a session on ${project}, with your approval`;
		case "day_off.mark":
			return `marked time off on ${project}, with your approval`;
		case "plan.set":
			return `set a week's target for ${project}, with your approval`;
		default:
			return `made a change on ${project}`;
	}
}
