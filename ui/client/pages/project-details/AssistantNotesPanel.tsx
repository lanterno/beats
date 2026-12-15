/**
 * AssistantNotesPanel — "Notes from assistants": what they left on the project
 * and on its sessions, newest first, so that the person reads where the work
 * stands as the next assistant will (docs/mcp.md). It is there only once
 * there is a note. A note on a session says which, and opens its week in Days,
 * where it is under the session too.
 */

import {
	type AssistantNote,
	AssistantNoteList,
	type AssistantNotes,
} from "@/entities/assistant-note";
import type { ProjectWithDuration } from "@/entities/project";
import type { Session } from "@/entities/session";
import { parseUtcIso, toIsoDate } from "@/shared/lib";
import { Panel } from "@/shared/ui";
import { clock, shortDate } from "./dates";
import { LABEL, LINKISH, SUB } from "./styles";

interface AssistantNotesPanelProps {
	project: ProjectWithDuration;
	notes: AssistantNotes;
	sessions: Session[];
	/** The session's week in Days. */
	onOpenWeek: (dateIso: string) => void;
}

export function AssistantNotesPanel({
	project,
	notes,
	sessions,
	onOpenWeek,
}: AssistantNotesPanelProps) {
	if (notes.notes.length === 0) return null;

	const where = (note: AssistantNote) => {
		if (!note.sessionId) return undefined;
		const session = sessions.find((s) => s.id === note.sessionId);
		// The running one is in no list of finished sessions yet.
		if (!session) return "on a session";
		const day = toIsoDate(parseUtcIso(session.startTime));
		return (
			<>
				on{" "}
				<button
					type="button"
					onClick={() => onOpenWeek(day)}
					title="Open its week"
					className={LINKISH}
				>
					{shortDate(day)}, {clock(session.startTime)} → {clock(session.endTime)}
				</button>
			</>
		);
	};

	return (
		<Panel role="region" aria-label="Notes from assistants" padding="px-6 py-[22px]">
			<h3 className={LABEL}>
				Notes from assistants
				{project.organisation && (
					<span className={SUB}>{project.organisation.name} can't read these</span>
				)}
			</h3>
			<AssistantNoteList read={notes} where={where} time={clock} />
		</Panel>
	);
}
