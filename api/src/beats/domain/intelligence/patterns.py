"""Pattern detection — the insight cards shown on the dashboard.

Each detector is a pure function of the beats it is handed, so they can be
tested directly rather than through a service that only exists to hold repos.
"""

import uuid
from collections import defaultdict
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo

from beats.domain.contract_reach import counts_others
from beats.domain.models import Beat, FlowWindow, InsightCard, Project
from beats.domain.ports import ProjectLister, RangeBeatReader, WeekExpectationReader
from beats.domain.utils import local_date, local_dt

from ._support import UTC_TZ, _beats_covering, _format_hours, _monday_of
from .goals import WeekGoal, counted_elsewhere, hours_in_week, nominal_week_goals, week_goals

DAYS_READ = 60
"""How far back the cards look. A project with nothing in it may have been
tracked before, so its card says no more than that."""


async def detect_patterns(
    beat_repo: RangeBeatReader,
    project_repo: ProjectLister,
    tz: ZoneInfo = UTC_TZ,
    contracts: WeekExpectationReader | None = None,
) -> list[InsightCard]:
    """Detect non-obvious patterns in the user's data."""
    today = datetime.now(tz).date()
    insights: list[InsightCard] = []

    beats = await _beats_covering(beat_repo, today - timedelta(days=DAYS_READ), today)
    projects = await project_repo.list(archived=False)
    goals = await week_goals(projects, _monday_of(today), contracts)
    elsewhere = await counted_elsewhere(projects, beats, tz, contracts)

    insights.extend(detect_day_pattern(beats, today, tz))
    insights.extend(detect_peak_hours(beats, tz))
    insights.extend(detect_stale_projects(beats, projects, today, tz, goals, elsewhere))
    insights.extend(detect_session_trend(beats, today, tz))
    insights.extend(detect_goal_pacing(beats, projects, today, tz, goals, elsewhere))

    insights.sort(key=lambda x: -x.priority)
    return insights


def detect_day_pattern(beats: list[Beat], today: date, tz: ZoneInfo = UTC_TZ) -> list[InsightCard]:
    """Check if any day of week is significantly more productive."""
    # Aggregate hours per weekday over the last 8 weeks
    day_hours: dict[int, list[float]] = defaultdict(list)
    for w in range(8):
        monday = _monday_of(today) - timedelta(weeks=w)
        for dow in range(7):
            d = monday + timedelta(days=dow)
            mins = sum(
                b.duration.total_seconds() / 60 for b in beats if local_date(b.start, tz) == d
            )
            day_hours[dow].append(mins)

    day_avgs = {dow: sum(hrs) / len(hrs) for dow, hrs in day_hours.items() if hrs}
    if not day_avgs:
        return []

    overall_avg = sum(day_avgs.values()) / len(day_avgs)
    if overall_avg < 10:  # Less than 10 min avg per day — not enough data
        return []

    day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    for dow, avg in day_avgs.items():
        if avg > overall_avg * 1.5 and avg > 30:
            ratio = avg / overall_avg
            return [
                InsightCard(
                    id=str(uuid.uuid4()),
                    type="day_pattern",
                    title=f"{day_names[dow]}s are your power day",
                    body=f"You average {ratio:.1f}x more tracked time on {day_names[dow]}s "
                    f"({_format_hours(avg)} vs {_format_hours(overall_avg)} overall).",
                    data={"day": day_names[dow], "ratio": round(ratio, 1)},
                    priority=3,
                )
            ]
    return []


def detect_peak_hours(beats: list[Beat], tz: ZoneInfo = UTC_TZ) -> list[InsightCard]:
    """Find peak productivity time blocks."""
    blocks: dict[int, float] = defaultdict(float)  # 2-hour blocks: 0=0-2, 1=2-4, etc.
    for b in beats:
        block = local_dt(b.start, tz).hour // 2
        blocks[block] += b.duration.total_seconds() / 60

    if len(blocks) < 3:
        return []

    values = list(blocks.values())
    med = median(values)
    if med < 1:
        return []

    peak_block = max(blocks, key=lambda b: blocks[b])
    if blocks[peak_block] > med * 2:
        start_h = peak_block * 2
        end_h = start_h + 2
        return [
            InsightCard(
                id=str(uuid.uuid4()),
                type="time_pattern",
                title=f"Peak hours: {start_h}:00–{end_h}:00",
                body=f"Your longest and most frequent sessions happen between "
                f"{start_h}:00 and {end_h}:00. Consider protecting this time for deep work.",
                data={"start_hour": start_h, "end_hour": end_h},
                priority=3,
            )
        ]
    return []


def detect_stale_projects(
    beats: list[Beat],
    projects: list[Project],
    today: date,
    tz: ZoneInfo = UTC_TZ,
    goals: Mapping[str, WeekGoal] | None = None,
    elsewhere: Mapping[str, list[Beat]] | None = None,
) -> list[InsightCard]:
    """Alert on projects with goals but no recent activity.

    `goals` is what each project's week asks for (`week_goals`): on a day job
    the contract governs, the week's expectation after holidays and absences,
    so the figure quoted is the week card's — and a week the contract expects
    nothing of, every day a holiday or an absence, is no week to need
    attention. Left out, the nominal goals. `elsewhere` is the sessions on
    other projects that a project's contract counts (`counted_elsewhere`):
    while there are any, a contract is not one that nothing is worked under.
    """
    last_beat: dict[str, date] = {}
    for b in beats:
        pid = b.project_id
        d = local_date(b.start, tz)
        if pid not in last_beat or d > last_beat[pid]:
            last_beat[pid] = d

    monday = _monday_of(today)
    if goals is None:
        goals = nominal_week_goals(projects, monday)
    results = []
    for p in projects:
        if p.archived:
            continue
        week_goal = goals.get(p.id or "")
        # A cap asks for no hours, so a project under one is never missing any.
        if week_goal is None or not week_goal.hours or week_goal.goal_type != "target":
            continue
        goal, by_contract = week_goal.hours, week_goal.source == "contract"
        last = last_beat.get(p.id or "")
        if by_contract:
            counted = [local_date(b.start, tz) for b in (elsewhere or {}).get(p.id or "", [])]
            last = max([*counted, *([last] if last else [])], default=None)
        if last is None or (today - last).days >= 14:
            days = (today - last).days if last else None
            since = f"{days} days" if days is not None else f"the last {DAYS_READ} days"
            gap = f"You haven't tracked time on {p.name} in {since}, but "
            if by_contract and counts_others(p, today):
                body = (
                    f"You haven't tracked any time that your contract on {p.name} counts in "
                    f"{since}, but it still expects {goal}h this week."
                )
            elif by_contract:
                body = gap + f"your contract still expects {goal}h of it this week."
            else:
                body = gap + f"it still has a weekly goal of {goal}h."
            results.append(
                InsightCard(
                    id=str(uuid.uuid4()),
                    type="stale_project",
                    title=f"{p.name} needs attention",
                    body=body,
                    data={"project_id": p.id, "days_since": days},
                    priority=4,
                )
            )
    return results


def detect_session_trend(
    beats: list[Beat], today: date, tz: ZoneInfo = UTC_TZ
) -> list[InsightCard]:
    """Compare this week's avg session length to 4-week average."""
    this_monday = _monday_of(today)
    four_weeks_ago = this_monday - timedelta(weeks=4)

    this_week = [b for b in beats if local_date(b.start, tz) >= this_monday]
    prev_weeks = [b for b in beats if four_weeks_ago <= local_date(b.start, tz) < this_monday]

    if len(this_week) < 3 or len(prev_weeks) < 5:
        return []

    this_avg = sum(b.duration.total_seconds() / 60 for b in this_week) / len(this_week)
    prev_avg = sum(b.duration.total_seconds() / 60 for b in prev_weeks) / len(prev_weeks)

    if prev_avg < 5:
        return []

    change = (this_avg - prev_avg) / prev_avg * 100
    if abs(change) < 30:
        return []

    direction = "longer" if change > 0 else "shorter"
    return [
        InsightCard(
            id=str(uuid.uuid4()),
            type="session_trend",
            title=f"Sessions are {abs(change):.0f}% {direction}",
            body=f"Your average session is {_format_hours(this_avg)} this week vs "
            f"{_format_hours(prev_avg)} over the last 4 weeks.",
            data={"change_pct": round(change, 1), "this_week_avg": round(this_avg, 1)},
            priority=2,
        )
    ]


def detect_goal_pacing(
    beats: list[Beat],
    projects: list[Project],
    today: date,
    tz: ZoneInfo = UTC_TZ,
    goals: Mapping[str, WeekGoal] | None = None,
    elsewhere: Mapping[str, list[Beat]] | None = None,
) -> list[InsightCard]:
    """Warn about weekly goals that need attention.

    `goals` is what each project's week asks for (`week_goals`): on a day job
    the contract governs, the week's expectation after holidays and absences,
    counted against the hours of the days the balance counts, so the hours
    "to go" are the week card's Remaining. Left out, the nominal goals.
    `elsewhere` is the sessions on other projects that a project's contract
    counts (`counted_elsewhere`), which are off its hours to go.
    """
    monday = _monday_of(today)
    days_left = 7 - (today - monday).days
    if days_left <= 0:
        return []
    if goals is None:
        goals = nominal_week_goals(projects, monday)

    project_hours = hours_in_week(beats, elsewhere or {}, monday, tz, goals)

    results = []
    for p in projects:
        if p.archived:
            continue
        week_goal = goals.get(p.id or "")
        if week_goal is None or not week_goal.hours or week_goal.goal_type != "target":
            continue
        goal = week_goal.hours
        tracked = project_hours.get(p.id or "", 0)
        remaining = goal - tracked
        if remaining > 0 and tracked < goal * 0.5 and days_left <= 3:
            left = f"{days_left} day{'s' if days_left > 1 else ''} left"
            if week_goal.source == "contract" and counts_others(p, today):
                # Not "on" it: any of the organisation's projects will do.
                body = (
                    f"You need {remaining:.1f}h more this week under your contract on "
                    f"{p.name} — {left}."
                )
            elif week_goal.source == "contract":
                body = (
                    f"You need {remaining:.1f}h more on {p.name} this week under "
                    f"your contract — {left}."
                )
            else:
                body = (
                    f"You need {remaining:.1f}h more on {p.name} to hit "
                    f"your {goal}h weekly goal — {left}."
                )
            results.append(
                InsightCard(
                    id=str(uuid.uuid4()),
                    type="goal_pacing",
                    title=f"{p.name}: {remaining:.1f}h to go",
                    body=body,
                    data={
                        "project_id": p.id,
                        "remaining": round(remaining, 1),
                        "days_left": days_left,
                    },
                    priority=4,
                )
            )
    return results


CHRONOTYPE_LABELS = {
    "early": (6, 10),
    "midday": (10, 14),
    "afternoon": (14, 18),
    "evening": (18, 22),
    "night": (22, 26),  # wraps: 22-2 AM
}


def detect_chronotype(flow_windows: list[FlowWindow]) -> list[InsightCard]:
    """Detect the user's chronotype from Flow Score × time-of-day data.

    Requires at least 14 days of flow window data.
    """
    if len(flow_windows) < 50:  # ~14 days × ~4 windows/day minimum
        return []

    # Bin flow scores by hour of day
    hour_scores: dict[int, list[float]] = defaultdict(list)
    for w in flow_windows:
        hour = w.window_start.hour
        hour_scores[hour].append(w.flow_score)

    if len(hour_scores) < 4:
        return []

    # Compute hourly medians
    hourly_medians = {h: median(scores) for h, scores in hour_scores.items() if scores}

    # 3-hour rolling average (smoothing)
    smoothed: dict[int, float] = {}
    for h in range(24):
        neighbors = [hourly_medians.get((h + d) % 24, 0) for d in [-1, 0, 1]]
        valid = [v for v in neighbors if v > 0]
        smoothed[h] = sum(valid) / len(valid) if valid else 0

    if not any(v > 0 for v in smoothed.values()):
        return []

    # Find peak: hours where smoothed >= 75th percentile
    all_values = [v for v in smoothed.values() if v > 0]
    if not all_values:
        return []
    p75 = sorted(all_values)[int(len(all_values) * 0.75)]

    peak_hours = sorted(h for h, v in smoothed.items() if v >= p75)
    if not peak_hours:
        return []

    # Label chronotype by where the peak center falls
    peak_center = sum(peak_hours) / len(peak_hours)
    label = "midday"
    for name, (start, end) in CHRONOTYPE_LABELS.items():
        is_night = name == "night" and (peak_center >= 22 or peak_center < 2)
        if start <= peak_center < end or is_night:
            label = name
            break

    peak_start = min(peak_hours)
    peak_end = max(peak_hours) + 1  # inclusive hour

    return [
        InsightCard(
            id=str(uuid.uuid4()),
            type="chronotype",
            title=f"You're a {label} person",
            body=(
                f"Your Flow Score peaks between {peak_start}:00–{peak_end}:00. "
                f"Protect this window for deep work — it's when you're naturally most focused."
            ),
            data={
                "label": label,
                "peak_hours": peak_hours,
                "peak_start": peak_start,
                "peak_end": peak_end,
            },
            priority=4,
        )
    ]
