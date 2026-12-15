import type { ApiAssistantNote } from "@/shared/api";
import type { AssistantNote } from "./types";

export function toAssistantNote(api: ApiAssistantNote): AssistantNote {
	return {
		id: api.id,
		assistant: api.assistant,
		projectId: api.project_id,
		sessionId: api.beat_id ?? undefined,
		summary: withoutGaps(api.summary),
		status: api.status ?? undefined,
		nextStep: api.next_step ? withoutGaps(api.next_step) : undefined,
		references: api.references,
		at: api.at,
	};
}

/** One empty line between paragraphs, however many it was written with. */
function withoutGaps(text: string): string {
	return text.replace(/\n\s*\n/g, "\n\n");
}

/** The notes on sessions by session id, in the order given; a project's own are left out. */
export function notesBySession(notes: readonly AssistantNote[]): Map<string, AssistantNote[]> {
	const bySession = new Map<string, AssistantNote[]>();
	for (const note of notes) {
		if (!note.sessionId) continue;
		const beside = bySession.get(note.sessionId);
		if (beside) beside.push(note);
		else bySession.set(note.sessionId, [note]);
	}
	return bySession;
}
