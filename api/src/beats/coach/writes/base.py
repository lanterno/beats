"""The one way a tool changes anything: the app's own actions, and the person's
record of each change (docs/mcp.md).

A tool is given an `AssistantWriter` and no repository it could write with. The
writer calls what the app's routes call, so a refusal there is a refusal here
and whatever else the app does happens too, and it writes down what changed.
Which projects it can reach was settled before it was built, in the service
under the actions (`coach/reach.py`).
"""

import logging
from datetime import datetime
from typing import Protocol

from beats.domain.assistant_notes import LeftNote
from beats.domain.models import (
    AssistantAction,
    AssistantChange,
    AssistantNote,
    Beat,
    ExpectedBeat,
    NoteStatus,
)
from beats.domain.services import TimerSwitch

logger = logging.getLogger(__name__)


class TimerActions(Protocol):
    """The timer as the app's routes run it (`api/timer_actions.py`)."""

    async def start(self, project_id: str, at: datetime | None = None) -> Beat: ...
    async def stop(
        self, at: datetime | None = None, expected: ExpectedBeat | None = None
    ) -> Beat: ...
    async def switch(self, project_id: str) -> TimerSwitch: ...


class NoteLeaver(Protocol):
    """Where a note is left (`domain/assistant_notes.py`)."""

    async def leave(self, note: AssistantNote) -> LeftNote: ...


class ChangeRecorder(Protocol):
    """Where the person's record of their assistants' changes is kept."""

    async def create(self, change: AssistantChange) -> AssistantChange: ...


class AssistantWriter:
    """What one assistant's token may change, each change recorded as that
    assistant's."""

    def __init__(
        self,
        timer: TimerActions,
        notes: NoteLeaver,
        record: ChangeRecorder,
        *,
        token_id: str,
        assistant: str,
    ) -> None:
        self._timer = timer
        self._notes = notes
        self._record = record
        self._token_id = token_id
        self._assistant = assistant

    async def start_timer(self, project_id: str) -> Beat:
        """Start now, by the server's clock."""
        beat = await self._timer.start(project_id)
        await self._recorded_timer("timer.start", beat)
        return beat

    async def stop_timer(self, expected: ExpectedBeat) -> Beat:
        """Stop the session the tool saw running, and no other."""
        beat = await self._timer.stop(expected=expected)
        await self._recorded_timer("timer.stop", beat)
        return beat

    async def switch_timer(self, project_id: str) -> TimerSwitch:
        """One change in the record when both halves were made, else the half
        that was."""
        switch = await self._timer.switch(project_id)
        if switch.running is None:
            if switch.stopped is not None:
                await self._recorded_timer("timer.stop", switch.stopped)
        elif switch.changed:
            action = "timer.start" if switch.stopped is None else "timer.switch"
            await self._recorded_timer(action, switch.running, stopped=switch.stopped)
        return switch

    async def leave_note(
        self,
        *,
        project_id: str,
        session_id: str | None,
        summary: str,
        status: NoteStatus | None,
        next_step: str | None,
        references: list[str],
    ) -> LeftNote:
        """Leave one on the session, or with none on the project. One that was
        there already is not a change, so it is not in the record twice."""
        left = await self._notes.leave(
            AssistantNote(
                token_id=self._token_id,
                assistant=self._assistant,
                project_id=project_id,
                beat_id=session_id,
                summary=summary,
                status=status,
                next_step=next_step,
                references=references,
            )
        )
        if left.changed:
            await self._recorded("note.leave", left.note.project_id, left.note.beat_id)
        return left

    async def _recorded_timer(
        self, action: AssistantAction, beat: Beat, *, stopped: Beat | None = None
    ) -> None:
        await self._recorded(action, beat.project_id, beat.id, stopped=stopped)

    async def _recorded(
        self,
        action: AssistantAction,
        project_id: str,
        beat_id: str | None,
        *,
        stopped: Beat | None = None,
    ) -> None:
        """Write the change down. It has been made by now, so a record that
        could not be kept is logged and neither undoes nor fails it."""
        try:
            await self._record.create(
                AssistantChange(
                    token_id=self._token_id,
                    assistant=self._assistant,
                    action=action,
                    project_id=project_id,
                    beat_id=beat_id,
                    from_project_id=stopped.project_id if stopped else None,
                    from_beat_id=stopped.id if stopped else None,
                )
            )
        except Exception:
            logger.exception("a change by an assistant was not recorded: %s", action)
