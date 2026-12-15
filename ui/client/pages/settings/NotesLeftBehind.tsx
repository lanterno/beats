import { AssistantNoteList, useNotesOutOfReach } from "@/entities/assistant-note";
import { LABEL, LEAD } from "./styles";

/**
 * The notes assistants left on projects the person has since left, which have
 * no page of their own any more. Nothing at all while there is none.
 */
export function NotesLeftBehind() {
	const read = useNotesOutOfReach();
	if (read.notes.length === 0) return null;
	return (
		<section aria-label="Notes on projects you've left">
			<h3 className={LABEL}>Notes on projects you've left</h3>
			<p className={LEAD}>Assistants can't read these any more. They stay until you delete them.</p>
			<AssistantNoteList
				read={read}
				where={(note) => (note.sessionId ? "on a session" : undefined)}
			/>
		</section>
	);
}
