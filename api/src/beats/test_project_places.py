"""Which project a directory or a repository belongs to (`domain/project_places.py`)."""

import pytest

from beats.domain.models import Project
from beats.domain.project_places import (
    github_repository,
    projects_at_path,
    projects_of_repository,
)


def _at(*paths: str, name: str = "Acme") -> Project:
    return Project(name=name, autostart_repos=[*paths])


class TestProjectsAtPath:
    @pytest.mark.parametrize(
        ("listed", "asked", "found"),
        [
            ("/home/me/acme", "/home/me/acme", True),
            ("/home/me/acme/", "/home/me/acme", True),
            ("/home/me/acme", "/home/me/acme/api/src/", True),
            ("/home/me/acme", "/home/me/acme/../acme/api", True),
            ("/home/me/acme", "/home/me/acme/../other", False),
            # Whole names only, and never upwards.
            ("/home/me/acme", "/home/me/acme-site", False),
            ("/home/me/acme", "/home/me", False),
            ("C:\\work\\acme", "C:\\work\\acme\\api", True),
            ("c:\\work\\acme", "C:/work/acme/api", True),
            ("//home/me/acme", "/home/me/acme", True),
            # Nothing set, the root and a blank would claim every directory.
            ("/", "/home/me/acme", False),
            ("  ", "/home/me/acme", False),
            (".", "acme", False),
            ("/home/me/acme", "", False),
        ],
    )
    def test_a_directory_is_its_own_and_everything_under_it(self, listed, asked, found):
        project = _at(listed)
        assert projects_at_path([project], asked) == ([project] if found else [])

    def test_the_nearer_of_two_nested_directories_wins(self):
        whole, part = _at("/w/mono", name="Mono"), _at("/w/mono/billing", "/elsewhere", name="Pay")
        assert projects_at_path([whole, part], "/w/mono/billing/api") == [part]
        assert projects_at_path([whole, part], "/w/mono/web") == [whole]

    def test_two_that_list_one_directory_are_both_given(self):
        both = [_at("/w/shared", name="A"), _at("/w/shared/", name="B")]
        assert projects_at_path(both, "/w/shared/x") == both


class TestGithubRepository:
    @pytest.mark.parametrize(
        "address",
        [
            "acme/works",
            "Acme/Works",
            "https://github.com/acme/works",
            "https://github.com/acme/works.git",
            "https://user:secret@github.com/acme/works.git/",
            "git@github.com:acme/works.git",
            "ssh://git@github.com/acme/works.git",
            "ssh://git@ssh.github.com:443/acme/works.git",
            "github.com/acme/works",
        ],
    )
    def test_every_address_git_has_for_it_is_the_one_repository(self, address):
        project = Project(name="Acme", github_repo="acme/works")
        assert projects_of_repository([project], address) == [project]

    @pytest.mark.parametrize(
        "address",
        [
            "git@gitlab.com:acme/works.git",
            "https://gitlab.com/acme/works",
            "https://github.com.evil.example/acme/works",
            "https://github.com/acme",
            "works",
            "",
        ],
    )
    def test_another_host_or_no_repository_is_none(self, address):
        assert github_repository(address) is None
        assert projects_of_repository([Project(name="Acme")], address) == []

    def test_a_name_with_a_dot_keeps_it(self):
        assert github_repository("git@github.com:acme/site.io.git") == "acme/site.io"
