/**
 * Assistant note API functions, under /api/assistant-notes. There is no write:
 * an assistant leaves a note through the MCP server.
 */
import { ApiAssistantNotePageSchema, ApiError, del, get, parseApiResponse } from "@/shared/api";
import { type AssistantNote, toAssistantNote } from "../model";

/** The most notes the API answers at once, and the most sessions it is asked of at once. */
const PAGE = 100;

export interface AssistantNotePage {
	notes: AssistantNote[];
	/** What asks for the notes after these; null when there are none. */
	nextBefore: string | null;
}

/**
 * A page of the notes `filter` asks for, newest first. An API older than the
 * notes has none.
 */
export async function fetchAssistantNotes(
	filter: URLSearchParams,
	before: string | null,
): Promise<AssistantNotePage> {
	const params = new URLSearchParams(filter);
	params.set("limit", String(PAGE));
	if (before) params.set("before", before);
	try {
		const page = parseApiResponse(
			ApiAssistantNotePageSchema,
			await get<unknown>(`/api/assistant-notes?${params}`),
		);
		return { notes: page.notes.map(toAssistantNote), nextBefore: page.next_before ?? null };
	} catch (error) {
		if (error instanceof ApiError && error.isNotFound()) return { notes: [], nextBefore: null };
		throw error;
	}
}

/** Every note on these sessions, newest first on each. */
export async function fetchNotesOnSessions(sessionIds: string[]): Promise<AssistantNote[]> {
	const notes: AssistantNote[] = [];
	for (let i = 0; i < sessionIds.length; i += PAGE) {
		const asked = new URLSearchParams(sessionIds.slice(i, i + PAGE).map((id) => ["beat_id", id]));
		let before: string | null = null;
		do {
			const page: AssistantNotePage = await fetchAssistantNotes(asked, before);
			notes.push(...page.notes);
			before = page.nextBefore;
		} while (before);
	}
	return notes;
}

/** Delete one for good. One that is gone already, deleted in another tab, is deleted. */
export async function deleteAssistantNote(id: string): Promise<void> {
	try {
		await del<void>(`/api/assistant-notes/${id}`);
	} catch (error) {
		if (!(error instanceof ApiError && error.isNotFound())) throw error;
	}
}
