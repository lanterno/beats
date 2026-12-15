import { type ReactNode, useState } from "react";
import type { AssistantNotes } from "../api";
import type { AssistantNote } from "../model";
import { AssistantNoteItem } from "./AssistantNoteItem";
import { FOLD } from "./parts";

const SHOWN_AT_FIRST = 3;
const STEP = 10;

/** Notes in full, the newest few first and the rest behind a button. */
export function AssistantNoteList({
	read: { notes, hasMore, loadMore, loadingMore },
	where,
	time,
}: {
	read: AssistantNotes;
	/** What a note is on, in the words that follow when it was left. */
	where: (note: AssistantNote) => ReactNode;
	/** Writes an hour of the day, for a page with a way of its own. */
	time?: (at: string) => string;
}) {
	const [shown, setShown] = useState(SHOWN_AT_FIRST);
	const more = notes.length > shown || hasMore;
	const showMore = () => {
		if (notes.length < shown + STEP && hasMore) loadMore();
		setShown(shown + STEP);
	};
	return (
		<>
			<ul className="divide-y divide-border">
				{notes.slice(0, shown).map((note) => (
					<li key={note.id} className="py-3">
						<AssistantNoteItem note={note} where={where(note)} time={time} />
					</li>
				))}
			</ul>
			{(more || shown > SHOWN_AT_FIRST) && (
				<button
					type="button"
					onClick={more ? showMore : () => setShown(SHOWN_AT_FIRST)}
					disabled={loadingMore}
					className={FOLD}
				>
					{more ? "Show more" : "Show fewer"}
				</button>
			)}
		</>
	);
}
