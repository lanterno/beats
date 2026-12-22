# Dates at the calendar's ends, and timezone names of any length

**Blocks:** nothing. **Blocked by:** nothing.

Nobody asks for a day in year 1 or 9999, or names a timezone in 256 letters, but a request can. It gets the
answer any other does: the days there are, or a 4xx that names what was refused. For a day, `utc_range`, the
heatmap's week and the focus scores' week answer so; for a name, every route with `tz` in its query. What is
known to be left is below, found on 2026-12-22 while `GET /api/beats/` learned to read `tz`.

## Work

- [ ] **1. The dates** (S).
  - `GET /api/analytics/gaps` (`get_untracked_gaps`, `api/src/beats/domain/analytics.py`) reads a day on each
    side of the one asked for: `max(target_date, date.min + day) - day` and
    `min(target_date, date.max - day) + day`, with `day = timedelta(days=1)`.
  - `POST /api/intelligence/digests/generate` takes `_within_focus_reach` on its `week_of`, as the focus
    scores do (`api/src/beats/api/routers/intelligence.py`). `MondayDate` refuses the other end already.
  - `GET /api/intelligence/suggestions` answers 422 to a `date` outside 0001-02-27 to 9999-12-26. The later
    one is the end of the last whole week, which a day job's contract is read over.
  - `GET /api/projects/{id}/git-activity` asks GitHub up to the day after `end`
    (`api/src/beats/domain/github.py:93`): `min(end, date.max - day) + day`.
  - `POST /api/organisations/{id}/timesheets` looks for the month after the one submitted
    (`api/src/beats/domain/employment.py:546`): ask `month_end(month) >= today` instead.
  - `GET /api/projects/{id}/ledger` reads from the day before the contract's first
    (`api/src/beats/domain/contract_service.py:186`): `max(first_day, date.min + day) - day`.
  - An instant with no date in UTC, such as 0001-01-01T00:30+05:00, is a 422 in `POST` and `PUT /api/beats/`,
    the timer's start and stop, an organisation's `/entries` and `/api/signals`. So is a session on the
    calendar's first or last day, which may have no date in another timezone.
- [ ] **2. The names** (S). `timezone` of `POST /api/organisations/` (`api/src/beats/domain/organisations.py:205`)
  and `tz` of `POST /api/clients/{id}/links` (`api/src/beats/domain/billing_service.py:626`) catch `OSError`
  beside the two errors they catch, as `known_zone` does (`api/src/beats/api/dependencies.py`).
- [ ] **3. A week that starts on another day** (S), found with them. `PUT /api/projects/{id}/goal-overrides`
  answers 422 to an override that `GoalOverride` refuses, such as one whose week is no Monday
  (`api/src/beats/api/routers/projects.py:218`).
