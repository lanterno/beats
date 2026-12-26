"""Pure aggregation helpers for the ambient daemon's flow-window signals.

`flow_figures` is the one average of a slice: every window, a distraction's 0
included, as the Insights page shows it. `GET /api/signals/flow-windows/summary`,
the assistants' `get_focus` and the coach's headline (`summarize_flow`) all
answer with it.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from beats.domain.models import FlowWindow


@dataclass(frozen=True, slots=True)
class FlowFigures:
    """A slice of flow windows as the Insights page averages it."""

    count: int
    avg: float
    peak: float
    peak_at: datetime
    distractions: int
    """Of `count`: the drift events the daemon posts with a score of 0."""


def flow_figures(windows: Sequence[FlowWindow]) -> FlowFigures | None:
    """Every window of the slice counted, or None for an empty one. Of two
    equal peaks the first."""
    if not windows:
        return None
    peak = max(windows, key=lambda w: w.flow_score)
    return FlowFigures(
        count=len(windows),
        avg=sum(w.flow_score for w in windows) / len(windows),
        peak=peak.flow_score,
        peak_at=peak.window_start,
        distractions=sum(1 for w in windows if w.dominant_category == "drift"),
    )


FLOW_LOOKBACK = timedelta(minutes=10)
"""How far back `in_flow` looks."""

_ENOUGH_READINGS = 5
_IN_FLOW = 0.7


def in_flow(last_ten_minutes: Sequence[FlowWindow]) -> bool | None:
    """Whether the person is concentrating now: an average of 0.7 or more, a
    distraction's 0 included, over at least five readings. None under five,
    which is too few to say. The rule by which the companion holds back
    notifications that can wait (`inFlow` in companion/lib/state/prefs.dart),
    which takes too few for a no."""
    figures = flow_figures(last_ten_minutes)
    if figures is None or figures.count < _ENOUGH_READINGS:
        return None
    return figures.avg >= _IN_FLOW


def out_of_100(score: float) -> int:
    """A score from 0 to 1 as the pages print it: `Math.round`, half up."""
    return int(score * 100 + 0.5)


def _repo_basename(repo: str) -> str:
    """Last path/owner component — "acme/widgets" and "/home/me/beats" → name."""
    return repo.rstrip("/").split("/")[-1]


def _top_key(windows: Sequence[FlowWindow], key_of: Callable[[FlowWindow], str]) -> str | None:
    """Most-frequent non-empty key, tie-broken by higher average flow score.

    Same rule as `_top_bucket` in the signals router and `beatsd top`.
    """
    counts: dict[str, int] = {}
    sums: dict[str, float] = {}
    for w in windows:
        k = key_of(w)
        if not k:
            continue
        counts[k] = counts.get(k, 0) + 1
        sums[k] = sums.get(k, 0.0) + w.flow_score
    if not counts:
        return None
    return max(counts, key=lambda k: (counts[k], sums[k] / counts[k]))


@dataclass(frozen=True, slots=True)
class FlowSummary:
    """The coach's headline for a slice of flow windows: the page's figures,
    and where most of the focused time went."""

    figures: FlowFigures
    top_repo: str | None
    top_language: str | None


def summarize_flow(windows: Sequence[FlowWindow]) -> FlowSummary | None:
    """Reduce flow windows to a summary, or None for an empty slice."""
    figures = flow_figures(windows)
    if figures is None:
        return None
    top_repo = _top_key(windows, lambda w: w.editor_repo or "")
    return FlowSummary(
        figures=figures,
        top_repo=_repo_basename(top_repo) if top_repo else None,
        top_language=_top_key(windows, lambda w: (w.editor_language or "").lower()),
    )
