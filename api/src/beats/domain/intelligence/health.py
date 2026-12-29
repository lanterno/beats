"""Project health — which projects are thriving, drifting, or stalled."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from beats.domain.ports import ProjectLister, RangeBeatReader, WeekExpectationReader
from beats.domain.utils import local_date

from ._support import UTC_TZ, _monday_of
from .goals import counted_elsewhere


async def get_project_health(
    beat_repo: RangeBeatReader,
    project_repo: ProjectLister,
    tz: ZoneInfo = UTC_TZ,
    contracts: WeekExpectationReader | None = None,
) -> list[dict]:
    """Compute health metrics for each active project. What is held against a
    contract's goal, the weeks' hours and when there last were any, is
    everything the contract counts; how long a session lasts is the project's
    own."""
    today = datetime.now(tz).date()
    range_start = today - timedelta(weeks=4)
    beats = await beat_repo.list_completed_in_range(range_start, today)
    projects = await project_repo.list(archived=False)
    elsewhere = await counted_elsewhere(projects, beats, tz, contracts)

    # Weekly hours and session lengths per project (last 4 weeks)
    results = []
    for p in projects:
        pid = p.id or ""
        proj_beats = [b for b in beats if b.project_id == pid]
        counted = proj_beats + elsewhere.get(pid, [])

        # Weekly goal trend (4 weeks)
        weekly_hours = []
        weekly_avg_session = []
        for w in range(4, 0, -1):
            monday = _monday_of(today) - timedelta(weeks=w)
            sunday = monday + timedelta(days=6)
            week_b = [b for b in proj_beats if monday <= local_date(b.start, tz) <= sunday]
            total = sum(
                b.duration.total_seconds() / 3600
                for b in counted
                if monday <= local_date(b.start, tz) <= sunday
            )
            weekly_hours.append(round(total, 2))
            if week_b:
                avg_len = sum(b.duration.total_seconds() / 60 for b in week_b) / len(week_b)
                weekly_avg_session.append(round(avg_len, 1))
            else:
                weekly_avg_session.append(0)

        last = max((local_date(b.start, tz) for b in counted), default=None)
        days_since = (today - last).days if last else None

        # Alert logic
        alert = None
        goal, goal_type = p.effective_goal(_monday_of(today))
        # Few hours under a cap are what the cap is for.
        if goal_type == "cap":
            goal = None
        if goal and days_since is not None and days_since >= 14:
            alert = f"No activity in {days_since} days despite {goal}h weekly goal"
        elif goal and len(weekly_hours) >= 3:
            trending_down = all(
                weekly_hours[i] < weekly_hours[i - 1] for i in range(1, min(3, len(weekly_hours)))
            )
            if trending_down:
                alert = "Goal completion trending down for 3 consecutive weeks"

        results.append(
            {
                "project_id": pid,
                "project_name": p.name,
                "days_since_last": days_since,
                "weekly_goal_trend": weekly_hours,
                "avg_session_length_trend": weekly_avg_session,
                "alert": alert,
            }
        )

    # Sort: projects with alerts first
    results.sort(key=lambda x: (x["alert"] is None, x["project_name"]))
    return results
