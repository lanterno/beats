/**
 * The notes assistants left on one session, under its row: a line each, with
 * the assistant's name in front so that none reads as the person's own note,
 * and the whole of it on a click. Nothing for a session without any.
 */
import { Bot } from "lucide-react";
import { useState } from "react";
import { cn, describeWhen } from "@/shared/lib";
import type { AssistantNote } from "../model";
import { DeleteNote, FOLD, NoteStatus, NoteText } from "./parts";

const SHOWN_AT_FIRST = 3;

export function SessionNotes({
	notes,
	time,
	className,
}: {
	notes: readonly AssistantNote[] | undefined;
	/** Writes an hour of the day, for a page with a way of its own. */
	time?: (at: string) => string;
	className?: string;
}) {
	const [all, setAll] = useState(false);
	if (!notes?.length) return null;
	const shown = all ? notes : notes.slice(0, SHOWN_AT_FIRST);
	return (
		<div className={className}>
			<ul aria-label="Notes from assistants">
				{shown.map((note) => (
					<SessionNote key={note.id} note={note} time={time} />
				))}
			</ul>
			{notes.length > SHOWN_AT_FIRST && (
				<button type="button" onClick={() => setAll(!all)} className={cn(FOLD, "px-2")}>
					{all ? "Show fewer" : `${notes.length - SHOWN_AT_FIRST} more from assistants`}
				</button>
			)}
		</div>
	);
}

function SessionNote({ note, time }: { note: AssistantNote; time?: (at: string) => string }) {
	const [open, setOpen] = useState(false);
	return (
		<li>
			<button
				type="button"
				aria-expanded={open}
				onClick={() => setOpen(!open)}
				className="w-full flex items-center gap-1.5 px-2 py-1 text-left text-[11.5px] font-medium text-muted-foreground rounded-xl hover:bg-secondary transition-colors focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
			>
				<Bot className="w-3 h-3 shrink-0" aria-hidden="true" />
				<span className="max-w-[40%] shrink-0 truncate font-bold text-foreground">
					{note.assistant}
				</span>
				<span className="min-w-0 flex-1 truncate">
					{open ? describeWhen(note.at, time) : note.summary}
				</span>
				<NoteStatus status={note.status} />
				<span
					className={cn("w-3 shrink-0 text-center transition-transform", open && "rotate-90")}
					aria-hidden="true"
				>
					›
				</span>
			</button>
			{open && (
				<div className="flex items-start gap-2 pl-[26px] pr-1 pt-0.5 pb-2">
					<div className="min-w-0 flex-1">
						<NoteText note={note} />
					</div>
					<DeleteNote note={note} />
				</div>
			)}
		</li>
	);
}
