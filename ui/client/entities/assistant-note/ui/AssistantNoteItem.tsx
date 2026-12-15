import { Bot } from "lucide-react";
import type { ReactNode } from "react";
import { describeWhen } from "@/shared/lib";
import type { AssistantNote } from "../model";
import { DeleteNote, NoteStatus, NoteText } from "./parts";

/** A note in full: who left it and when, what it is on (`where`), and what it says. */
export function AssistantNoteItem({
	note,
	where,
	time,
}: {
	note: AssistantNote;
	where?: ReactNode;
	/** Writes an hour of the day, for a page with a way of its own. */
	time?: (at: string) => string;
}) {
	return (
		<div className="flex items-start gap-2">
			<Bot className="w-3.5 h-3.5 mt-[3px] shrink-0 text-muted-foreground" aria-hidden="true" />
			<div className="min-w-0 flex-1 space-y-1">
				<div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[12.5px] font-medium text-muted-foreground">
					<span className="min-w-0 truncate font-bold text-foreground">{note.assistant}</span>
					<span>
						{describeWhen(note.at, time)}
						{where && <>, {where}</>}
					</span>
					<NoteStatus status={note.status} />
				</div>
				<NoteText note={note} />
			</div>
			<DeleteNote note={note} />
		</div>
	);
}
