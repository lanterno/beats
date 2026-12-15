"""The notes assistants left on the person's projects and sessions, for the
person to read and delete (docs/mcp.md).

An assistant writes them and reads them through the MCP server; nothing here
writes one, since a person's own note is the session's. The prefix is no
device token's and no MCP token's, and no organisation's route reads them.
"""

import http
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from beats.api.dependencies import AssistantNoteRepoDep, ProjectRepoDep
from beats.domain.ports import PagePosition
from beats.domain.utils import epoch_ms, from_epoch_ms

router = APIRouter(prefix="/api/assistant-notes", tags=["account"])

NOTES_LISTED = 50
NOTES_AT_MOST = 100
SESSIONS_AT_MOST = 100


class AssistantNoteInfo(BaseModel):
    id: str
    # The name the assistant's token had when it wrote this.
    assistant: str
    project_id: str
    # The session it is on; null when it is on the project itself.
    beat_id: str | None
    summary: str
    # "done", "in_progress" or "blocked". A string here, so that a client reads
    # a list holding one it does not know yet.
    status: str | None
    next_step: str | None
    references: list[str]
    at: datetime


class AssistantNoteList(BaseModel):
    notes: list[AssistantNoteInfo]
    # What to send as `before` for the notes after these; null when there are
    # none.
    next_before: str | None


@router.get("", response_model=AssistantNoteList)
async def list_assistant_notes(
    repo: AssistantNoteRepoDep,
    projects: ProjectRepoDep,
    project_id: str | None = None,
    beat_id: Annotated[
        list[str] | None,
        Query(max_length=SESSIONS_AT_MOST, description="Only those on these sessions."),
    ] = None,
    out_of_reach: Annotated[
        bool,
        Query(description="Only those on projects the person can no longer open."),
    ] = False,
    limit: Annotated[int, Query(ge=1, le=NOTES_AT_MOST)] = NOTES_LISTED,
    before: Annotated[
        str | None,
        Query(pattern=r"^\d{1,14}\.[0-9a-f]{24}$", description="The last answer's `next_before`."),
    ] = None,
) -> AssistantNoteList:
    """The notes, newest first: all of them, one project's, those on its
    sessions included, or those on some sessions. `out_of_reach` is those left
    on a project before the person left it: no page of theirs shows that project
    any more and no assistant reads them, and they can still be deleted."""
    after = None
    if before is not None:
        instant, _, last_id = before.partition(".")
        after = PagePosition(from_epoch_ms(int(instant)), last_id)
    not_on = None
    if out_of_reach:
        openable = [*await projects.list(), *await projects.list(archived=True)]
        not_on = [p.id for p in openable if p.id]
    notes, more = await repo.page(
        project_ids=None if project_id is None else [project_id],
        beat_ids=beat_id,
        not_on=not_on,
        after=after,
        limit=limit,
    )
    return AssistantNoteList(
        notes=[AssistantNoteInfo(**note.model_dump()) for note in notes],
        # The instant and the id, not the id alone: the last one shown may be
        # deleted before the next are asked for.
        next_before=f"{epoch_ms(notes[-1].at)}.{notes[-1].id}" if more else None,
    )


@router.delete("/{note_id}", status_code=http.HTTPStatus.NO_CONTENT)
async def delete_assistant_note(note_id: str, repo: AssistantNoteRepoDep) -> None:
    """Delete one note, for good. The record of changes keeps that it was left."""
    if not await repo.delete(note_id):
        raise HTTPException(status_code=http.HTTPStatus.NOT_FOUND, detail="Note not found")
