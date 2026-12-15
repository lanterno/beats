/**
 * Assistant note entity - public API
 *
 * What an assistant wrote down on a project or a session for whoever works on
 * it next (docs/mcp.md). Assistants write them; here they are read and deleted.
 */
export {
	type AssistantNotes,
	useNotesOutOfReach,
	useProjectNotes,
	useSessionNotes,
} from "./api";
export type { AssistantNote } from "./model";
export { AssistantNoteList, SessionNotes } from "./ui";
