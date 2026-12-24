"""Which project a directory or a git repository belongs to."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from beats.coach.reads.base import (
    ASSISTANTS,
    READ,
    Answer,
    Reading,
    Tool,
    ToolContext,
    ToolInputError,
    printable,
    quoted,
)
from beats.coach.reads.projects import ProjectRef

PLACE_LENGTH = 4096
"""The longest path a system will take."""

HOW_TO_SET = (
    "The person can add it on the project's page, in its settings: the directory under "
    "Folders on your computer, or the GitHub repository."
)


class ResolvedProjects(Reading):
    """The projects this place belongs to. What was sent is not repeated, nor
    stored, and what a project lists is never given."""

    matched_by: Literal["path", "repository"] | None = Field(
        description="Which of the two found them; null when neither did."
    )
    projects: list[ProjectRef] = Field(
        description="Usually one. Several when more than one lists the same place: ask the "
        "person which they mean."
    )


def _place(tool_input: dict, key: str) -> str:
    """As it was sent: two spaces in a directory's name are two."""
    value = tool_input.get(key)
    if value is None:
        return ""
    if not isinstance(value, str) or len(value) > PLACE_LENGTH:
        raise ToolInputError(f"{key} must be text of at most {PLACE_LENGTH} characters")
    return value.strip()


async def _resolve_project(ctx: ToolContext, tool_input: dict) -> Answer:
    path, repository = _place(tool_input, "path"), _place(tool_input, "repository")
    if not path and not repository:
        raise ToolInputError("send a path, a repository or both")
    matched_by, found = await ctx.repos.places.find(path, repository)
    data = ResolvedProjects(
        **ctx.clock,
        matched_by=matched_by,
        projects=[
            ProjectRef(project_id=p.id or "", project_name=p.name) for p in map(printable, found)
        ],
    )
    if not found:
        given = " this assistant was given" if ctx.repos.limited else ""
        return Answer(f"No project{given} lists this place. {HOW_TO_SET}", data)
    each = [f"{quoted(p.project_name)} (id {p.project_id})" for p in data.projects]
    if len(each) == 1:
        return Answer(f"This belongs to {each[0]}.", data)
    return Answer(f"{len(each)} projects list this place: {', '.join(each)}.", data)


RESOLVE_PROJECT = Tool(
    name="resolve_project",
    title="Find the project of a directory or repository",
    description="Which of the person's projects a working directory or a git repository belongs "
    "to, by the paths and the GitHub repository set on each project. Send path, repository or "
    "both; the path is tried first. It changes nothing and starts no timer.",
    input_schema={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "The directory's absolute path. One inside a project's directory "
                "belongs to that project.",
            },
            "repository": {
                "type": "string",
                "description": "The GitHub repository, as owner/name or its remote's address.",
            },
        },
        "required": [],
    },
    output=ResolvedProjects,
    handler=_resolve_project,
    scope=READ,
    by_project=True,
    doors=ASSISTANTS,
)
