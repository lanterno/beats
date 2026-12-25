"""What the public API has promised (docs/public-api.md): the check that
`scripts/dump_public_api.py` holds each new schema to before it writes it."""

import copy
import runpy
from collections.abc import Callable
from pathlib import Path

import pytest

SCRIPT = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts" / "dump_public_api.py"))
NOW: dict = SCRIPT["document"]()
broken: Callable[[dict, dict], list[str]] = SCRIPT["broken"]


def _after(change: Callable[[dict, dict], object]) -> list[str]:
    spec = copy.deepcopy(NOW)
    change(spec["paths"], spec["components"]["schemas"])
    return broken(NOW, spec)


def _sessions(paths: dict) -> list[dict]:
    return paths["/api/v1/sessions"]["get"]["parameters"]


def _columns(paths: dict) -> list[str]:
    path = paths["/api/v1/projects/{project_id}/timesheet.csv"]
    return path["get"]["responses"]["200"]["content"]["text/csv"]["x-columns"]


def _kinds(schemas: dict) -> list[str]:
    return schemas["Project"]["properties"]["kind"]["x-known-values"]


def _weeks(paths: dict) -> dict:
    """The schema of how many weeks."""
    return paths["/api/v1/projects/{project_id}/weeks"]["get"]["parameters"][1]["schema"]


NEW = {"name": "new", "in": "query", "required": False, "schema": {"type": "string"}}


@pytest.mark.parametrize(
    "change",
    [
        lambda paths, _: paths.update({"/api/v1/new": paths["/api/v1/timer"]}),
        lambda paths, _: _sessions(paths).append(NEW),
        lambda _, schemas: schemas["Session"]["properties"].update(new={"type": "string"}),
        lambda _, schemas: schemas["Project"]["properties"]["kind"]["x-known-values"].append(
            "hobby"
        ),
        lambda _, schemas: schemas["Project"]["properties"]["name"].update(description="Other"),
        lambda _, schemas: schemas["Session"]["properties"]["note"].update(deprecated=True),
        lambda paths, _: _columns(paths).append("new"),
    ],
    ids=["a route", "a parameter", "a field", "a value", "words", "a notice", "a column"],
)
def test_what_may_be_added(change):
    assert _after(change) == []


@pytest.mark.parametrize(
    ("change", "said"),
    [
        (lambda paths, _: paths.pop("/api/v1/timer"), "GET /api/v1/timer is gone"),
        (lambda paths, _: _sessions(paths).pop(0), "the parameter start_date is gone"),
        (
            lambda paths, _: _sessions(paths).append({**NEW, "required": True}),
            "the parameter new is required now",
        ),
        (lambda paths, _: _weeks(paths).update(maximum=8), "weeks takes less than it did"),
        (lambda paths, _: _weeks(paths).update(default=2), "weeks has another default"),
        (
            lambda paths, _: _sessions(paths)[2]["schema"]["anyOf"][0].update(pattern="^x"),
            "project_id has another type",
        ),
        (lambda paths, _: _columns(paths).remove("worked"), "or no longer where it was"),
        (lambda _, s: s["Session"]["properties"].pop("note"), "sessions[].note is gone"),
        (
            lambda _, s: s["Session"]["properties"]["duration_seconds"].update(type="number"),
            "sessions[].duration_seconds has another type",
        ),
        (
            lambda _, s: s["Session"]["properties"].update(id={"anyOf": [{"type": "string"}]}),
            "sessions[].id has another type",
        ),
        (
            lambda _, s: s["Session"]["properties"]["note"]["anyOf"][0].update(type="integer"),
            "sessions[].note has another type",
        ),
        (lambda _, s: s["Session"]["required"].remove("tags"), "sessions[] may come without tags"),
        (
            lambda _, s: _kinds(s).remove("freelance"),
            "projects[].kind has lost one of its values",
        ),
        (
            lambda _, s: s["Timer"]["properties"].pop("started"),
            "GET /api/v1/timer: timer.started is gone",
        ),
    ],
)
def test_what_a_script_would_miss(change, said):
    assert any(line.endswith(said) for line in _after(change)), _after(change)
