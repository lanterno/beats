"""Leaving a note on a project or a session, for the assistants that come after
(docs/mcp.md).

An assistant leaves one and changes none: only the person deletes a note. The
same note sent again soon after is the first one, since a client calls again
after a timeout and the model behind it does not know whether it was heard.
"""

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

from beats.domain.exceptions import BeatNotFound, NotesForTodayUsedUp, ProjectNotFound
from beats.domain.models import AssistantNote
from beats.domain.ports import AssistantNoteStore, NotedBeatReader, ProjectReader

SAME_NOTE_WITHIN = timedelta(minutes=10)
"""How long a note sent again is taken for the first: longer than a client's
retries, shorter than it takes for the same words to be news again."""

NOTES_A_DAY = 200
"""What an account takes in a UTC day, its assistants together. Nobody works
through so many hand-overs; a loop would."""


class LeftNote(NamedTuple):
    note: AssistantNote
    changed: bool
    """False when it was there already."""


class AssistantNotes:
    """Writes the notes one caller's assistant leaves. Which projects it can
    reach is settled by the readers it is given (`coach/reach.py`)."""

    def __init__(
        self,
        notes: AssistantNoteStore,
        beats: NotedBeatReader,
        projects: ProjectReader,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._notes = notes
        self._beats = beats
        self._projects = projects
        self._now = now

    async def leave(self, note: AssistantNote) -> LeftNote:
        """Write it, on the session when it names one (whose project it then
        takes) and else on the project. BeatNotFound or ProjectNotFound for one
        the caller cannot open."""
        now = self._now()
        note = note.model_copy(update={"project_id": await self._project_of(note), "at": now})
        # No look at the approved months, which every write of a session makes
        # (`refuse_locked`): a note changes no figure and is in no record an
        # organisation keeps, so there is nothing of a closed month to protect.
        if first := await self._notes.same_since(note, now - SAME_NOTE_WITHIN):
            return LeftNote(first, changed=False)
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        if await self._notes.count_since(midnight) >= NOTES_A_DAY:
            raise NotesForTodayUsedUp(NOTES_A_DAY)
        note.id = _id_for(note, now)
        if left := await self._notes.create(note):
            return LeftNote(await self._still_there(left), changed=True)
        # Sent twice at once: the other call wrote it since the look above.
        first = await self._notes.same_since(note, now - SAME_NOTE_WITHIN)
        return LeftNote(first or note, changed=False)

    async def _still_there(self, note: AssistantNote) -> AssistantNote:
        """The note, written, on what it names as that is now. A session
        deleted or moved since it was looked up took the notes it had then, and
        this one was not among them."""
        try:
            project_id = await self._project_of(note)
        except BeatNotFound, ProjectNotFound:
            await self._notes.delete(note.id or "")
            raise
        if note.beat_id is not None and project_id != note.project_id:
            await self._notes.follow_beat(note.beat_id, project_id)
        return note.model_copy(update={"project_id": project_id})

    async def _project_of(self, note: AssistantNote) -> str:
        if note.beat_id is None:
            await self._projects.get_by_id(note.project_id)
            return note.project_id
        beat = await self._beats.get_by_id(note.beat_id)
        try:
            # Theirs still, on a project they have left; nobody would read it.
            await self._projects.get_by_id(beat.project_id)
        except ProjectNotFound:
            raise BeatNotFound(note.beat_id) from None
        return beat.project_id


def _id_for(note: AssistantNote, now: datetime) -> str:
    """One id for one note within ten minutes of the clock, so that two calls
    at the same moment, neither of which can see the other's, meet at the
    collection's own unique index. `token_id` keeps two accounts' apart."""
    stretch = now.timestamp() // SAME_NOTE_WITHIN.total_seconds()
    what = (note.token_id, note.project_id, note.beat_id, note.summary, note.status)
    said = repr((*what, note.next_step, note.references, stretch))
    return hashlib.sha256(said.encode()).hexdigest()[:24]
