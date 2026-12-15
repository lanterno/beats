"""What the person's assistants changed, for the person to look back on
(docs/mcp.md).

Under `/api/account`, which neither a device token nor an MCP token reaches:
an assistant does not read what it, or another, did. It is in no
organisation's record and no backup, and it goes by itself after
`ASSISTANT_CHANGE_DAYS`.
"""

from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel

from beats.api.dependencies import AssistantChangeRepoDep

router = APIRouter(prefix="/api/account/assistant-changes", tags=["account"])

CHANGES_LISTED = 50


class AssistantChangeInfo(BaseModel):
    id: str
    # The token that made it, which may have been revoked or have lapsed since,
    # and the name it had then.
    token_id: str
    assistant: str
    # The site that vouches for that name, when the assistant signed in and so
    # chose it itself; null for a token, which the person named.
    client_domain: str | None
    # "timer.start", "timer.stop", "timer.switch", "note.leave", and what the
    # person approved: "session.log", "day_off.mark", or "plan.set", a row for
    # each project the plan was set for. A string here, so that a client reads a
    # list holding one it does not know yet.
    action: str
    # The session started, logged or stopped, and its project; or what a note
    # was left on, `beat_id` null when that is the project itself.
    project_id: str
    beat_id: str | None
    # On a switch, the session it stopped and that one's project.
    from_project_id: str | None
    from_beat_id: str | None
    at: datetime


@router.get("", response_model=list[AssistantChangeInfo])
async def list_assistant_changes(repo: AssistantChangeRepoDep) -> list[AssistantChangeInfo]:
    """The latest changes assistants made to the account, newest first, 50 at
    most. Projects are given by id: one may have been deleted since."""
    return [
        AssistantChangeInfo(**change.model_dump()) for change in await repo.latest(CHANGES_LISTED)
    ]
