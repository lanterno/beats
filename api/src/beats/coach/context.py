"""Context builders — assemble structured blocks for the coach's prompt.

Each block maps to a cache-control boundary:
  - SystemBlock: persona + tool schemas (~2k tokens, cached)
  - UserContextBlock: 30-day aggregates + memory (~3–5k tokens, cached nightly)
  - DayContextBlock: today's raw signals (~0.5–2k tokens, not cached)

The blocks are composed into messages by the brief/chat callers.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, time, timedelta
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

from beats.coach.contract_section import contract_section
from beats.coach.feedback import brief_feedback_lines, recent_rated_briefs
from beats.coach.memory import MemoryStore
from beats.coach.prompts import COACH_PERSONA
from beats.coach.reads.base import (
    ENTERED_BY_ORGANISATION,
    NOTE_LENGTH,
    one_line,
    printable,
    quoted,
)
from beats.coach.repos import CoachRepos, build_repos, fmt_contract_goal, fmt_hours, fmt_minutes
from beats.domain.contract_reach import counts_others
from beats.domain.flow import FlowFigures, out_of_100, summarize_flow
from beats.domain.google_health import SOURCE as GOOGLE_HEALTH
from beats.domain.intelligence import IntelligenceService
from beats.domain.utils import local_date, local_dt
from beats.infrastructure.database import Database
from beats.infrastructure.google_health import google_health_of

if TYPE_CHECKING:
    from beats.coach.gateway import CacheSpec

logger = logging.getLogger(__name__)

UTC_TZ = ZoneInfo("UTC")


def _readings(flow: FlowFigures) -> str:
    """What a flow average is over, its distractions said: each counts as 0."""
    distractions = f" ({flow.distractions} distractions, each a 0)" if flow.distractions else ""
    return f"{flow.count} readings{distractions}"


def build_system_block() -> str:
    return COACH_PERSONA


async def build_user_context(user_id: str, repos: CoachRepos, tz: ZoneInfo = UTC_TZ) -> str:
    """30-day aggregates + coach memory. Designed to be cached.

    ``tz`` is the request's, and every week here is a week in it: the goal
    line's, the weekly totals' and the productivity score's. The goal line
    must be the day context's week, since that context's contract week is
    labelled by the term this line names; on UTC's week a user west of
    Greenwich would read next week's term on Sunday evening beside this
    week's figures. Only the 30-day window is a span of time, not of days.
    """
    db = Database.get_db()

    projects = [printable(p) for p in await repos.project.list()]
    active = [p for p in projects if not p.archived]
    project_map = {p.id: p.name for p in projects}

    now = datetime.now(UTC)
    thirty_days_ago = now - timedelta(days=30)

    beats = await repos.beat.list_all_completed()
    recent_beats = [b for b in beats if b.start >= thirty_days_ago]

    # Per-project hours (last 30 days)
    project_hours: dict[str, float] = {}
    for b in recent_beats:
        name = project_map.get(b.project_id, "Unknown")
        project_hours[name] = project_hours.get(name, 0) + b.duration.total_seconds() / 3600

    # Weekly totals for the last 4 weeks: the user's Monday-to-Sunday weeks,
    # each session on the local day it started, as the project page counts
    # them. From every beat, not the 30-day window, which cuts the fourth.
    local_today = now.astimezone(tz).date()
    monday = local_today - timedelta(days=local_today.weekday())
    week_totals: list[str] = []
    for w in range(4):
        start = monday - timedelta(days=7 * (w + 1))
        end = start + timedelta(days=7)
        week_hours = sum(
            b.duration.total_seconds() / 3600
            for b in beats
            if start <= local_date(b.start, tz) < end
        )
        week_totals.append(f"  Week of {start.strftime('%b %d')}: {week_hours:.1f}h")

    # Productivity score
    intel = IntelligenceService(
        beat_repo=repos.beat,
        project_repo=repos.project,
        contracts=repos.contracts,
    )
    try:
        score_data = await intel.compute_productivity_score(tz=tz)
        score_line = (
            f"Productivity score: {score_data['score']}/100 "
            f"(consistency={score_data['components']['consistency']}, "
            f"goals={score_data['components']['goals']}, "
            f"quality={score_data['components']['quality']})"
        )
    except Exception:
        logger.debug("Productivity score unavailable", exc_info=True)
        score_line = "Productivity score: unavailable"

    # Goals — this week's in the request timezone, as the day context's
    # contract week is: the contract's hours on a day job it governs, the
    # personal goal with its overrides elsewhere. One line either way.
    goals = []
    for p in active:
        # A governing term of 0 hours is no goal, and hides the personal one.
        goal, goal_type = p.effective_goal(monday)
        if not goal:
            continue
        term = p.goal_term(monday)
        if term is not None:
            # The hours to the hundredth, as the page's term reads (`fmt_hours`).
            others = (
                ", counting the hours on all of the organisation's projects"
                if counts_others(p, local_today)
                else ""
            )
            goals.append(f"  {p.name}: {fmt_hours(goal)}h/week ({fmt_contract_goal(term)}{others})")
        else:
            goals.append(f"  {p.name}: {goal}h/week ({goal_type})")

    # 30-day flow rollup from the ambient daemon (best-effort — the coach
    # must render even when the daemon has never reported).
    flow_lines: list[str] = []
    try:
        windows = await repos.flow.list_by_range(thirty_days_ago, now)
        fs = summarize_flow(windows)
        if fs:
            parts = [f"avg {out_of_100(fs.figures.avg)}/100 across {_readings(fs.figures)}"]
            if fs.top_repo:
                parts.append(f"most in repo {one_line(fs.top_repo)}")
            if fs.top_language:
                parts.append(f"top language {one_line(fs.top_language)}")
            flow_lines = ["", "### Flow (30 days, from ambient signals)", "  " + ", ".join(parts)]
    except Exception:
        logger.debug("Flow rollup unavailable for user context", exc_info=True)

    # Which recent briefs the user found helpful (best-effort, like the flow
    # rollup: a brief must still render without it).
    feedback_lines: list[str] = []
    try:
        feedback_lines = brief_feedback_lines(await recent_rated_briefs(user_id))
    except Exception:
        logger.debug("Brief feedback unavailable for user context", exc_info=True)

    # Coach memory
    memory_store = MemoryStore(db, user_id)
    memory = await memory_store.read()
    memory_section = memory if memory else "(No coach memory yet — generated after first week.)"

    lines = [
        "## User profile (30-day window)",
        "",
        f"Active projects: {', '.join(p.name for p in active)}",
        "",
        "### Hours by project (last 30 days)",
        *[
            f"  {name}: {hours:.1f}h"
            for name, hours in sorted(project_hours.items(), key=lambda x: -x[1])
        ],
        "",
        "### Weekly totals",
        *week_totals,
        "",
        score_line,
        *flow_lines,
        "",
        "### Weekly goals",
        *(goals if goals else ["  (No goals set)"]),
        *feedback_lines,
        "",
        "## Coach memory",
        memory_section,
    ]
    return "\n".join(lines)


async def _may_have_health(user_id: str) -> bool:
    """Whether Pete may be given what Google Health gave, with last night read if so.
    Asked again after the read, which takes seconds and may find the access ended."""
    health = google_health_of(user_id)
    for read in (True, False):
        connection = await health.connection()
        if connection is None or connection.ended_at or not connection.assistant_reads:
            return False
        if read:
            await health.refresh()
    return True


async def build_day_context(
    user_id: str,
    repos: CoachRepos,
    target_date: date | None = None,
    tz: ZoneInfo = UTC_TZ,
    *,
    body: bool = True,
) -> str:
    """Today's raw signals. Small and NOT cached. Without ``body``, nothing of last
    night: for what is kept longer than the day."""
    projects = [printable(p) for p in await repos.project.list()]
    project_map = {p.id: p.name for p in projects}

    today = target_date or datetime.now(tz).date()
    yesterday = today - timedelta(days=1)

    # Bucket sessions by the user's LOCAL calendar day. Beat.day is the UTC
    # date of b.start, so a late-evening (or early-morning) session would
    # otherwise be attributed to the wrong day; local_date matches the
    # timezone-aware analytics layer.
    all_beats = await repos.beat.list_all_completed()
    today_beats = [b for b in all_beats if local_date(b.start, tz) == today]
    yesterday_beats = [b for b in all_beats if local_date(b.start, tz) == yesterday]

    def beats_summary(beats_list, label: str) -> list[str]:
        if not beats_list:
            return [f"  No sessions {label}."]
        lines = []
        for b in sorted(beats_list, key=lambda b: b.start):
            name = project_map.get(b.project_id, "?")
            dur = fmt_minutes(b.duration.total_seconds() / 60)
            time_str = local_dt(b.start, tz).strftime("%H:%M")
            # As his tools print one (`Session.extras`): somebody else may have
            # written it.
            note = one_line(b.note or "", NOTE_LENGTH)
            note_suffix = f" [note: {quoted(note)}]" if note else ""
            entered = ENTERED_BY_ORGANISATION if b.entered_by is not None else ""
            lines.append(f"  {time_str} — {name} ({dur}){note_suffix}{entered}")
        total = sum(b.duration.total_seconds() / 3600 for b in beats_list)
        lines.append(f"  Total: {total:.1f}h across {len(beats_list)} sessions")
        return lines

    # Calendar events (if connected). The whole block is best-effort —
    # a missing/unconfigured calendar integration must NOT break the
    # day briefing. The previous version had two latent bugs that the
    # broad except hid: (1) `CalendarService(cal_doc)` passed the raw
    # mongo doc as `settings`, but the constructor needs (Settings,
    # CalendarIntegrationRepository); (2) the call was `.get_events`,
    # which doesn't exist — the real method is `fetch_events`. Result:
    # calendar events have never landed in the coach's day context.
    calendar_lines: list[str] = []
    try:
        db = Database.get_db()
        cal_doc = await db.calendar_integrations.find_one({"user_id": user_id, "enabled": True})
        if cal_doc:
            from beats.domain.calendar import CalendarService
            from beats.infrastructure.repositories import MongoCalendarIntegrationRepository
            from beats.settings import settings

            cal_repo = MongoCalendarIntegrationRepository(db.calendar_integrations, user_id=user_id)
            cal_service = CalendarService(settings=settings, repo=cal_repo)
            # The user's day in the request timezone, with its offset: Google
            # refuses a timeMin/timeMax without one (a 400 that fetch_events'
            # per-calendar except swallowed), and a naive midnight would be
            # UTC's day anyway.
            events = await cal_service.fetch_events(
                datetime.combine(today, time.min, tzinfo=tz),
                datetime.combine(today, time.max, tzinfo=tz),
            )

            def clock(raw: str) -> str:
                # HH:MM on the user's clock: Google writes each event's time
                # in its calendar's zone, which need not be the request's.
                return datetime.fromisoformat(raw).astimezone(tz).strftime("%H:%M")

            for ev in events:
                if len(calendar_lines) == 5:
                    break
                # fetch_events returns RFC3339 datetime strings ("2026-05-
                # 01T09:00:00-07:00") or ISO dates for all-day events
                # ("2026-05-01"). Only the dateTime form has a "T"; the
                # date-only rows render as "all-day" instead.
                # Defensive .get("", ...) — Google's API can occasionally
                # return events without a `start.dateTime` key (e.g.
                # cancelled instances of recurring events). Fall through
                # to the all-day branch instead of KeyError'ing the
                # whole calendar block.
                start_raw = ev.get("start") or ""
                end_raw = ev.get("end") or ""
                summary = one_line(ev.get("summary") or "(no title)")
                # A time that does not parse costs its event, not the block:
                # the next readable event takes its place among the five.
                try:
                    start_t = clock(start_raw) if "T" in start_raw else "all-day"
                    end_t = clock(end_raw) if "T" in end_raw else ""
                except ValueError:
                    logger.debug("Calendar event with an unreadable time skipped", exc_info=True)
                    continue
                if start_t == "all-day":
                    calendar_lines.append(f"  all-day {summary}")
                else:
                    calendar_lines.append(f"  {start_t}–{end_t} {summary}")
    except Exception:
        logger.debug("Calendar fetch failed for day context", exc_info=True)

    lines = [
        f"## Today: {today.isoformat()} ({today.strftime('%A')})",
        "",
        "### Yesterday's sessions",
        *beats_summary(yesterday_beats, "yesterday"),
        "",
        "### Today's sessions so far",
        *beats_summary(today_beats, "today"),
    ]

    if calendar_lines:
        lines += ["", "### Calendar today", *calendar_lines]

    # Each day job's week against its contract (best-effort, like the
    # sections around it). Here and not in the cached user context: the
    # figures move with every session and are the request timezone's. The
    # contract service's clock decides whether `today` is today, so a
    # backdated brief gets no section rather than today's balance.
    try:
        weeks = await repos.contracts.current_weeks(projects, tz, today)
        section = contract_section(projects, weeks, today)
        if section:
            lines += ["", *section]
    except Exception:
        logger.debug("Contract weeks unavailable for day context", exc_info=True)

    # Last night, which is dated the day it ended on. What Google Health gave is told
    # only where the person said so by itself (docs/body-data.md).
    try:
        db = Database.get_db()
        last_night: dict[str, object] = {"user_id": user_id, "date": today.isoformat()}
        if body and not await _may_have_health(user_id):
            last_night["source"] = {"$ne": GOOGLE_HEALTH}
        bio_doc = (
            await db.biometric_days.find_one(last_night, sort=[("created_at", -1)])
            if body
            else None
        )
        if bio_doc:
            bio_lines = [""]
            if bio_doc.get("sleep_minutes"):
                efficiency = bio_doc.get("sleep_efficiency")
                eff_str = f" (efficiency {efficiency * 100:.0f}%)" if efficiency else ""
                bio_lines.append(f"  Sleep: {bio_doc['sleep_minutes'] / 60:.1f}h{eff_str}")
            if bio_doc.get("hrv_ms"):
                bio_lines.append(f"  HRV: {bio_doc['hrv_ms']:.0f}ms")
            if bio_doc.get("resting_hr_bpm"):
                bio_lines.append(f"  Resting HR: {bio_doc['resting_hr_bpm']} bpm")
            if bio_doc.get("readiness_score"):
                bio_lines.append(f"  Readiness: {bio_doc['readiness_score']}/100")
            if len(bio_lines) > 1:
                lines += ["", "### Last night's biometrics", *bio_lines]
    except Exception:
        logger.debug("Biometric fetch failed for day context", exc_info=True)

    # Today's flow signals from the ambient daemon (best-effort). Converts the
    # user's local day to a UTC instant range to match how the daemon stores
    # window_start.
    try:
        start_utc = datetime.combine(today, datetime.min.time(), tzinfo=tz).astimezone(UTC)
        end_utc = datetime.combine(today, datetime.max.time(), tzinfo=tz).astimezone(UTC)
        fs = summarize_flow(await repos.flow.list_by_range(start_utc, end_utc))
        if fs:
            flow_lines = [
                f"  {_readings(fs.figures)}, avg {out_of_100(fs.figures.avg)}/100 "
                f"(peak {out_of_100(fs.figures.peak)}/100)"
            ]
            if fs.top_repo:
                flow_lines.append(f"  Most time in repo: {one_line(fs.top_repo)}")
            if fs.top_language:
                flow_lines.append(f"  Dominant language: {one_line(fs.top_language)}")
            lines += ["", "### Flow today (ambient signals)", *flow_lines]
    except Exception:
        logger.debug("Flow fetch failed for day context", exc_info=True)

    return "\n".join(lines)


async def build_coach_messages(
    user_id: str,
    user_message: str,
    *,
    history: list[dict] | None = None,
    target_date: date | None = None,
    tz: ZoneInfo = UTC_TZ,
    body: bool = True,
) -> tuple[str, list[dict], CacheSpec]:
    """Build the full (system, messages, cache_spec) tuple for a coach call.

    Used by brief.py, chat.py and memory_rewrite.py, the last without ``body``: the
    memory goes into every later prompt, whatever the person says about it since.
    Returns (system, messages, cache_spec). ``tz`` is the request's, and
    every day and week of the coach's is that timezone's: the (uncached) day
    context's, and in the cached user-context block the goal line's, the
    weekly totals' and the score's. That block is one user's own anyway, so
    the timezone splits its cache only when the user's timezone changes.
    """
    from beats.coach.gateway import CacheSpec

    repos = await build_repos(user_id)

    system = build_system_block()
    user_ctx = await build_user_context(user_id, repos, tz)
    day_ctx = await build_day_context(user_id, repos, target_date, tz, body=body)

    preamble = [
        {"role": "user", "content": user_ctx},
        {"role": "assistant", "content": "Context loaded."},
        {"role": "user", "content": day_ctx},
        {"role": "assistant", "content": "Ready."},
    ]

    messages = preamble + (history or []) + [{"role": "user", "content": user_message}]
    spec = CacheSpec(system_cached=True, cached_turn_indices=[0])

    return system, messages, spec
