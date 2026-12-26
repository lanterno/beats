"""Which project a place of work belongs to: a directory, by the autostart paths
set on a project, or a git repository, by its GitHub one.

The daemon's suggestion (`routers/signals.py`) and an assistant's
`resolve_project` both ask here, so the two cannot disagree about a folder.
"""

import posixpath
import re
from collections.abc import Iterable
from typing import Literal, NamedTuple

from beats.domain.models import Project

_GITHUB = re.compile(
    r"""
    (?: (?: (?:https?|ssh|git):// (?:[^@/\s]+@)? )?     # https://, ssh://git@, or none
        (?: www\. | ssh\. )? github\.com (?: :\d+ )? /
      | (?:[^@/\s]+@)? github\.com:                    # git@github.com:
    )?
    (?P<owner>[\w.-]+) / (?P<name>[\w.-]+?) (?:\.git)? /?
    """,
    re.VERBOSE | re.IGNORECASE | re.ASCII,
)


def _steps(path: str) -> list[str]:
    """A path as the directories it goes through, the same for one written
    with a trailing slash, with `..` in it, with Windows' separators or with its
    drive letter in either case: editors write it small and Windows itself does
    not. Empty for a blank one and for the root, which would claim every directory.
    The daemon has the same rule (daemon/internal/places)."""
    path = path.strip().replace("\\", "/")
    if not path:
        return []
    path = posixpath.normpath(path)
    if path.startswith("//"):  # Two at the front are all that normpath leaves.
        path = path[1:]
    if path[1:2] == ":":
        path = path[0].lower() + path[1:]
    steps = path.split("/")
    return steps if any(steps) and steps != ["."] else []


def projects_at_path(projects: Iterable[Project], path: str) -> list[Project]:
    """The projects that have this directory, or one it is inside of, among
    their autostart paths. Where one listed path is inside another, the
    nearer one to `path` wins, so a folder given to a project of its own is
    not also the project's around it. Several only when they list the same."""
    asked = _steps(path)
    nearest: dict[int, list[Project]] = {}
    for project in projects:
        listed = (_steps(repo) for repo in project.autostart_repos)
        depth = max((len(s) for s in listed if s and asked[: len(s)] == s), default=0)
        if depth:
            nearest.setdefault(depth, []).append(project)
    return nearest[max(nearest)] if nearest else []


def github_repository(repository: str) -> str | None:
    """ "owner/name" in lower case, from that or from any address git has for
    it on GitHub; None for anything else, another host's included."""
    match = _GITHUB.fullmatch(repository.strip())
    return f"{match['owner']}/{match['name']}".lower() if match else None


def projects_of_repository(projects: Iterable[Project], repository: str) -> list[Project]:
    """The projects whose GitHub repository this is."""
    asked = github_repository(repository)
    if asked is None:
        return []
    return [p for p in projects if p.github_repo and github_repository(p.github_repo) == asked]


class PlacedProjects(NamedTuple):
    """The projects a place belongs to, and which of the two found them."""

    matched_by: Literal["path", "repository"] | None
    projects: list[Project]


def projects_of_place(projects: Iterable[Project], path: str, repository: str) -> PlacedProjects:
    """The path first: one repository can hold directories of several
    projects."""
    every = list(projects)
    if found := projects_at_path(every, path):
        return PlacedProjects("path", found)
    if found := projects_of_repository(every, repository):
        return PlacedProjects("repository", found)
    return PlacedProjects(None, [])
