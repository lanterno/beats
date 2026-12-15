/**
 * What both forms of a note are made of: its status as a pill, its text and
 * the button that deletes it.
 *
 * Everything in a note is drawn as text, and a reference that is a URL is no
 * link: an assistant writes it, and something it read may have told it what to
 * write.
 */
import { Trash2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { describeError } from "@/shared/api";
import { cn } from "@/shared/lib";
import { Chip, type ChipTone, useConfirm } from "@/shared/ui";
import { useDeleteAssistantNote } from "../api";
import type { AssistantNote } from "../model";

const STATUS: Record<string, { tone: ChipTone; word: string } | undefined> = {
	done: { tone: "ok", word: "Done" },
	in_progress: { tone: "warn", word: "In progress" },
	blocked: { tone: "bad", word: "Blocked" },
};

/** Nothing for a note without a status, or with one this release has no word for. */
export function NoteStatus({ status }: { status?: string }) {
	const known = status ? STATUS[status] : undefined;
	if (!known) return null;
	return (
		<Chip tone={known.tone} className="px-2 py-px text-[10.5px] shrink-0">
			{known.word}
		</Chip>
	);
}

// A reference or a word with no space in it breaks rather than widen the page.
const TEXT = "whitespace-pre-line [overflow-wrap:anywhere]";

/** The small link that shows the rest of a list, and folds it again. */
export const FOLD =
	"text-accent-ink text-[11.5px] font-bold hover:underline underline-offset-[3px] rounded-full focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring";

export function NoteText({ note }: { note: AssistantNote }) {
	return (
		<div className="min-w-0 space-y-1.5 text-[12.5px] leading-normal font-medium text-foreground">
			<p className={TEXT}>{note.summary}</p>
			{note.nextStep && (
				<p className={TEXT}>
					<span className="font-bold">Next:</span> {note.nextStep}
				</p>
			)}
			<References references={note.references} />
		</div>
	);
}

const REFERENCES_AT_FIRST = 3;

/** A few at first: ten long paths would push the next note off a phone's screen. */
function References({ references }: { references: string[] }) {
	const [all, setAll] = useState(false);
	if (references.length === 0) return null;
	const left = references.length - REFERENCES_AT_FIRST;
	return (
		<div>
			<ul aria-label="References" className="space-y-0.5">
				{(all ? references : references.slice(0, REFERENCES_AT_FIRST)).map((reference, i) => (
					<li
						// A note never changes, and may name one thing twice.
						key={i}
						className={cn(TEXT, "font-code text-[11.5px] text-muted-foreground")}
					>
						{reference}
					</li>
				))}
			</ul>
			{left > 0 && (
				<button type="button" onClick={() => setAll(!all)} className={FOLD}>
					{all ? "Show fewer" : `${left} more ${left === 1 ? "reference" : "references"}`}
				</button>
			)}
		</div>
	);
}

/** Asks first, then deletes; the list it was on is read again. */
export function DeleteNote({ note }: { note: AssistantNote }) {
	const deleteNote = useDeleteAssistantNote();
	const { confirm, confirmDialog } = useConfirm();

	const handleDelete = async () => {
		const ok = await confirm({
			title: "Delete this note?",
			detail: `${note.assistant} left it. No assistant will read it again, and it can't be brought back.`,
			confirmLabel: "Delete",
			tone: "danger",
		});
		if (!ok) return;
		deleteNote.mutate(note.id, {
			onSuccess: () => toast.success("Note deleted"),
			onError: (error) => toast.error(describeError(error, "Failed to delete the note")),
		});
	};

	return (
		<>
			<button
				type="button"
				onClick={handleDelete}
				disabled={deleteNote.isPending}
				aria-label={`Delete the note from ${note.assistant}`}
				title="Delete"
				className="grid place-items-center w-6 h-6 shrink-0 rounded-full text-muted-foreground hover:bg-sidebar-accent hover:text-destructive-ink transition-colors disabled:opacity-40 focus-visible:outline-hidden focus-visible:ring-2 focus-visible:ring-ring"
			>
				<Trash2 className="w-3 h-3" aria-hidden="true" />
			</button>
			{confirmDialog}
		</>
	);
}
