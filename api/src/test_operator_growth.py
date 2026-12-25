"""The Results page's figures (docs/backoffice.md § The pages): who came, who
stayed and who is in no figure; and its own wall, since the one account and the
one session the wall of `test_operator.py` plants make no group at all.
"""

from datetime import UTC, date, datetime, timedelta

import pytest
from bson import ObjectId

from beats.infrastructure.operator_cohorts import Person, is_regular, monday, signup_groups

TODAY = date(2026, 12, 23)


def _person(came: date, *after: int) -> Person:
    return Person(came, frozenset(came + timedelta(days=n) for n in after))


class TestGroups:
    def test_weeks_are_joined_until_they_hold_five(self):
        first = date(2026, 9, 7)
        came = [first] * 3 + [first + timedelta(days=21)] * 4 + [first + timedelta(days=28)] * 2
        groups, waiting, since = signup_groups([_person(day) for day in came], TODAY)
        assert [(g.since, g.until, g.people) for g in groups] == [("2026-09-07", "2026-10-04", 7)]
        assert (waiting, since) == (2, date(2026, 10, 5))

    def test_a_group_counts_who_came_back_and_when(self):
        came = date(2026, 10, 14)
        people = [
            _person(came),
            _person(came, 0),
            _person(came, 0, 6),
            _person(came, 6, 7),
            _person(came, 13, 28),
            _person(came, 14, 27, 35),
        ]
        [group], _, _ = signup_groups(people, TODAY)
        assert (group.people, group.logged) == (6, 5)
        assert group.second_day.people == 1
        assert group.second_week.people == 2
        assert group.fifth_week.people == 1

    def test_a_window_still_open_for_the_last_of_them_says_when_it_closes(self):
        """The group's week ends on a Sunday, and somebody may have come on it."""
        group_of = lambda today: signup_groups([_person(date(2026, 12, 7), 0, 1)] * 5, today)  # noqa: E731
        [before], _, _ = group_of(date(2026, 12, 19))
        assert (before.second_day.people, before.second_day.closes) == (None, "2026-12-20")
        [after], _, _ = group_of(date(2026, 12, 20))
        assert after.second_day.people == 5
        assert (after.second_week.people, after.second_week.closes) == (None, "2026-12-27")


def test_a_regular_logged_time_in_three_weeks_the_last_within_14_days():
    came = TODAY - timedelta(days=60)

    def back(*days: int) -> Person:
        return Person(came, frozenset(TODAY - timedelta(days=n) for n in days))

    assert is_regular(back(13, 20, 27), TODAY)
    assert not is_regular(back(14, 21, 28), TODAY)
    assert not is_regular(back(0, 1, 7), TODAY)
    assert not is_regular(back(), TODAY)


@pytest.fixture
def people(mongo):
    """Makes an account that somebody finished, with a session on each of the
    days asked for, counted from the day it was made."""
    collections = ("users", "timeLogs", "projects", "org_members", "device_registrations")
    for name in collections:
        mongo[name].delete_many({})

    def make(came: datetime, *after: float, kind: str = "side_project", app: str | None = None):
        uid = ObjectId()
        mongo.users.insert_one(
            {
                "_id": uid,
                "email": f"{uid}@example.test",
                "created_at": came.isoformat(),
                "last_seen_on": datetime.now(UTC).date().isoformat(),
            }
        )
        mongo.projects.insert_one({"user_id": str(uid), "name": "P", "kind": kind})
        for days in after:
            start = came + timedelta(days=days)
            mongo.timeLogs.insert_one(
                {"user_id": str(uid), "start": start, "end": start + timedelta(hours=1)}
            )
        if app:
            mongo.device_registrations.insert_one(
                {"user_id": str(uid), "device_id": str(uid), "app": app, "revoked": True}
            )
        return str(uid)

    yield make
    for name in collections:
        mongo[name].delete_many({})


def _noon(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, 12, tzinfo=UTC)


class TestGrowthRead:
    def test_the_owner_and_an_organisations_members_are_in_no_figure(
        self, operator_client, mongo, people, monkeypatch
    ):
        came = _noon(datetime.now(UTC).date() - timedelta(days=60))
        for _ in range(5):
            people(came, 0.1, 40)
        own, member = people(came, 0.1), people(came, 0.1)
        mongo.org_members.insert_one({"user_id": member, "left_at": datetime.now(UTC).isoformat()})
        monkeypatch.setattr(operator_client.app.state.operator_settings, "own_accounts", [own])
        body = operator_client.get("/api/operator/growth").json()
        assert (body["own_left_out"], body["members_left_out"]) == (1, 1)
        assert body["everybody"]["people"] == 5
        assert [g["people"] for g in body["groups"]] == [5]

    def test_time_brought_along_makes_nobody_active(self, operator_client, mongo, people):
        """The browser extension brings in weeks from before the account, the
        morning of the day it was made included; and a running timer, and time
        dated ahead, are not yet time logged."""
        came = _noon(datetime.now(UTC).date() - timedelta(days=60))
        ids = [people(came, -20, -10, -0.1) for _ in range(5)]
        ahead = datetime.now(UTC) + timedelta(days=3)
        mongo.timeLogs.insert_many(
            [
                {"user_id": ids[0], "start": came + timedelta(days=1), "end": None},
                {"user_id": ids[1], "start": ahead, "end": ahead + timedelta(hours=1)},
            ]
        )
        [group] = operator_client.get("/api/operator/growth").json()["groups"]
        assert (group["people"], group["logged"]) == (5, 0)

    def test_regulars_since_a_day_wait_until_five_have_come(self, operator_client, people):
        now = _noon(datetime.now(UTC).date())
        since = now.date() - timedelta(days=30)
        for back in (60, 30, 29, 28, 27):
            people(now - timedelta(days=back), back - 1, back - 8, back - 15)
        url = f"/api/operator/growth?since={since.isoformat()}"
        body = operator_client.get(url).json()
        assert body["everybody"] == {"people": 5, "regulars": 5}
        assert body["since_then"] == {"people": 4, "regulars": None}
        people(now - timedelta(days=3))
        assert operator_client.get(url).json()["since_then"] == {"people": 5, "regulars": 4}

    def test_a_kind_of_work_and_an_app_are_said_from_five_people_up(self, operator_client, people):
        came = _noon(datetime.now(UTC).date() - timedelta(days=60))
        for n in range(5):
            people(came, 50, kind="day_job", app="beatsd" if n else "companion")
        people(came, 50, kind="freelance", app="beatsd")
        # Logged nothing in the last four weeks.
        people(came, 1, kind="freelance")
        body = operator_client.get("/api/operator/growth").json()
        assert (body["day_jobs"], body["freelancers"]) == (5, None)
        assert body["apps"] == [{"app": "beatsd", "accounts": 5}]


def test_no_person_and_no_day_they_worked_is_in_the_answer(operator_client, people):
    """The wall, over a group that is there: each of them has a session on a
    Wednesday, and a group is named by its Monday and its Sunday."""
    week = monday(datetime.now(UTC).date()) - timedelta(weeks=8)
    ids = [people(_noon(week), 2, 9, 30) for _ in range(5)]
    answer = operator_client.get("/api/operator/growth")
    [group] = answer.json()["groups"]
    assert (group["since"], group["people"], group["logged"]) == (week.isoformat(), 5, 5)
    for uid in ids:
        assert uid not in answer.text
    assert "@" not in answer.text
    for after in (2, 9, 30):
        assert (week + timedelta(days=after)).isoformat() not in answer.text
