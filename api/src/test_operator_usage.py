"""The People and Hours pages (docs/backoffice.md § The pages, decided
2026-11-16): every account with its dates and counts, and the hours logged
across the platform all told and in buckets the reader picks. The wall over
both is `test_operator.py`'s; this is what the figures are.
"""

from datetime import UTC, date, datetime, timedelta

import pytest
from bson import ObjectId

from beats.infrastructure.operator_usage import bucket_start, periods_back
from beats.operator.reads import HOURS_DEFAULT_PERIODS, HOURS_MAX_PERIODS
from conftest import OPERATOR_ORIGIN


class TestBuckets:
    """The pure half: which day a bucket starts on, and how far back
    `periods` of them reach."""

    def test_a_week_starts_on_its_monday_and_a_month_on_its_first(self):
        wed = date(2026, 11, 18)
        assert bucket_start(wed, "day") == wed
        assert bucket_start(wed, "week") == date(2026, 11, 16)
        assert bucket_start(wed, "month") == date(2026, 11, 1)
        assert bucket_start(date(2026, 11, 16), "week") == date(2026, 11, 16)
        assert bucket_start(date(2026, 11, 15), "week") == date(2026, 11, 9)

    def test_periods_back_ends_on_todays_bucket(self):
        today = date(2026, 11, 16)
        assert periods_back(today, "day", 1) == today
        assert periods_back(today, "day", 30) == date(2026, 10, 18)
        assert periods_back(today, "week", 2) == date(2026, 11, 9)
        assert periods_back(today, "month", 12) == date(2025, 12, 1)
        # Across a year end, to the first of January.
        assert periods_back(date(2026, 1, 20), "month", 2) == date(2025, 12, 1)

    def test_every_unit_has_a_default_inside_its_bound(self):
        for unit, default in HOURS_DEFAULT_PERIODS.items():
            assert 1 <= default <= HOURS_MAX_PERIODS[unit]


def _session(user_id: str, start: datetime, hours: float, **extra) -> dict:
    return {
        "user_id": user_id,
        "project_id": str(ObjectId()),
        "start": start,
        "end": start + timedelta(hours=hours) if hours else None,
        **extra,
    }


class TestHoursRead:
    @pytest.fixture(autouse=True)
    def _clean(self, mongo):
        yield
        mongo.timeLogs.delete_many({})
        mongo.users.delete_many({})
        mongo.projects.delete_many({})

    def test_hours_are_summed_by_the_day_a_session_started_and_a_timer_is_none(
        self, operator_client, mongo
    ):
        ana, ben = str(ObjectId()), str(ObjectId())
        now = datetime.now(UTC)
        today = datetime(now.year, now.month, now.day, tzinfo=UTC)
        mongo.timeLogs.insert_many(
            [
                _session(ana, today + timedelta(hours=9), 1.5),
                _session(ben, today + timedelta(hours=10), 0.5),
                # Started yesterday at 23:30, so yesterday's, though it ends today.
                _session(ana, today - timedelta(minutes=30), 1),
                # Still running: not hours yet.
                _session(ana, today + timedelta(hours=12), 0),
                # Decades back: in the totals, outside the buckets.
                _session(ben, datetime(1999, 4, 12, 9, tzinfo=UTC), 1),
            ]
        )
        body = operator_client.get("/api/operator/hours?unit=day&periods=7").json()
        assert body["unit"] == "day"
        assert body["periods"] == 7
        assert body["total_hours"] == 4.0
        assert body["total_sessions"] == 4
        assert body["accounts_ever"] == 2
        # The hours and the people of the same 30 days: not the hour of 1999.
        assert body["hours_last_30d"] == 3.0
        assert body["accounts_last_30d"] == 2
        by_day = {b["period"]: b for b in body["buckets"]}
        assert set(by_day) == {
            today.date().isoformat(),
            (today - timedelta(days=1)).date().isoformat(),
        }
        assert by_day[today.date().isoformat()] == {
            "period": today.date().isoformat(),
            "hours": 2.0,
            "sessions": 2,
            "accounts": 2,
        }
        assert by_day[(today - timedelta(days=1)).date().isoformat()]["hours"] == 1.0

    def test_the_last_30_days_are_the_30_the_chart_draws(self, operator_client, mongo):
        """Whole UTC days, today's among them: the page's title and its chart
        both say "the last 30 days", and say one figure."""
        now = datetime.now(UTC)
        first = datetime(now.year, now.month, now.day, tzinfo=UTC) - timedelta(days=29)
        mongo.timeLogs.insert_many(
            [
                _session(str(ObjectId()), first, 2),
                _session(str(ObjectId()), first - timedelta(minutes=1), 8),
            ]
        )
        body = operator_client.get("/api/operator/hours?unit=day&periods=30").json()
        assert body["hours_last_30d"] == 2.0 == sum(b["hours"] for b in body["buckets"])
        assert body["accounts_last_30d"] == 1

    def test_a_title_and_a_chart_that_add_up_to_the_same(self, operator_client, mongo):
        """The page adds the buckets up, so what a bucket loses by rounding it
        loses thirty times. And a session may be dated tomorrow, which is no
        hour of the last 30 days."""
        now = datetime.now(UTC)
        noon = datetime(now.year, now.month, now.day, 12, tzinfo=UTC)
        ana = str(ObjectId())
        mongo.timeLogs.insert_many(
            [_session(ana, noon - timedelta(days=back), 1 / 3) for back in range(30)]
            + [_session(ana, noon + timedelta(days=1), 8)]
        )
        body = operator_client.get("/api/operator/hours?unit=day&periods=30").json()
        assert body["hours_last_30d"] == 10.0
        assert round(sum(b["hours"] for b in body["buckets"]), 2) == 10.0
        assert len(body["buckets"]) == 30

    def test_an_erased_members_hours_stay_and_are_nobodys(self, operator_client, mongo):
        """An organisation keeps them under an id that is no account's, one
        for each it was in."""
        now = datetime.now(UTC)
        mongo.timeLogs.insert_many(
            [
                _session(str(ObjectId()), now - timedelta(hours=2), 1),
                _session(f"erased:{ObjectId()}", now - timedelta(hours=2), 1),
                _session(f"erased:{ObjectId()}", now - timedelta(hours=2), 1),
            ]
        )
        body = operator_client.get("/api/operator/hours?unit=month&periods=2").json()
        assert body["hours_last_30d"] == 3.0
        assert (body["accounts_ever"], body["accounts_last_30d"]) == (1, 1)
        assert sum(b["accounts"] for b in body["buckets"]) == 1

    def test_a_week_bucket_is_named_by_its_monday(self, operator_client, mongo):
        now = datetime.now(UTC)
        monday = now.date() - timedelta(days=now.weekday())
        mongo.timeLogs.insert_one(
            _session(
                str(ObjectId()), datetime(monday.year, monday.month, monday.day, 8, tzinfo=UTC), 2
            )
        )
        body = operator_client.get("/api/operator/hours?unit=week&periods=4").json()
        assert body["since"] == (monday - timedelta(weeks=3)).isoformat()
        assert [b["period"] for b in body["buckets"]] == [monday.isoformat()]

    def test_periods_are_held_to_the_units_bound_and_a_bad_unit_is_422(
        self, operator_client, mongo
    ):
        body = operator_client.get("/api/operator/hours?unit=month&periods=5000").json()
        assert body["periods"] == HOURS_MAX_PERIODS["month"]
        assert operator_client.get("/api/operator/hours?unit=year").status_code == 422

    def test_an_empty_platform_reads_as_nothing(self, operator_client):
        body = operator_client.get("/api/operator/hours").json()
        assert body["total_hours"] == 0
        assert body["buckets"] == []
        assert body["periods"] == HOURS_DEFAULT_PERIODS["day"]


class TestPeopleRead:
    @pytest.fixture(autouse=True)
    def _clean(self, mongo):
        # The page counts every account there is, so the harness's own row
        # goes too, before as well as after.
        mongo.users.delete_many({})
        yield
        mongo.timeLogs.delete_many({})
        mongo.users.delete_many({})
        mongo.projects.delete_many({})
        mongo.credentials.delete_many({})

    def test_newest_first_with_counts_and_the_summary(self, operator_client, mongo):
        now = datetime.now(UTC)
        old, new, quiet = ObjectId(), ObjectId(), ObjectId()
        mongo.users.insert_many(
            [
                {
                    "_id": old,
                    "email": "old@example.test",
                    # A BSON date, as older rows have it.
                    "created_at": now - timedelta(days=400),
                    "last_seen_on": (now - timedelta(days=2)).date().isoformat(),
                    "suspended_at": now.isoformat(),
                },
                {
                    "_id": new,
                    "email": "new@example.test",
                    "created_at": (now - timedelta(days=3)).isoformat(),
                    "last_seen_on": now.date().isoformat(),
                },
                # Made and never opened since, which is still somebody's.
                {
                    "_id": quiet,
                    "email": "quiet@example.test",
                    "emails": [{"address": "quiet@example.test", "proved_at": now.isoformat()}],
                },
            ]
        )
        mongo.projects.insert_many(
            [
                {"user_id": str(old), "name": "a"},
                {"user_id": str(old), "name": "b"},
                # An organisation's project has no user_id and is nobody's count.
                {"organisation_id": str(ObjectId()), "name": "c"},
            ]
        )
        mongo.timeLogs.insert_one(_session(str(old), now - timedelta(hours=3), 1))
        body = operator_client.get("/api/operator/accounts").json()
        assert body["total"] == 3
        assert body["created_last_30d"] == 1
        assert body["seen_last_7d"] == 2
        assert body["seen_last_30d"] == 2
        assert body["suspended"] == 1
        assert [r["email"] for r in body["rows"]] == [
            "new@example.test",
            "old@example.test",
            "quiet@example.test",
        ]
        oldest = body["rows"][1]
        assert oldest["projects"] == 2
        assert oldest["sessions"] == 1
        assert oldest["suspended"]
        assert oldest["last_seen_on"] == (now - timedelta(days=2)).date().isoformat()
        assert body["rows"][2]["last_seen_on"] is None

    def test_whom_switching_a_door_off_would_shut_out(self, operator_client, mongo):
        added = "2026-12-01T10:00:00+00:00"

        def opened_by(*providers: str, passkeys: int = 0, emails: tuple[bool, ...] = ()) -> str:
            def address(opens: bool) -> dict:
                proved = {"address": f"{ObjectId()}@example.test", "proved_at": added}
                return proved | ({"signs_in_since": added} if opens else {})

            user = {
                "email": "typed@example.test",
                "identities": [{"provider": one} for one in providers],
                "emails": [address(opens) for opens in emails],
            }
            id = str(mongo.users.insert_one(user).inserted_id)
            for n in range(passkeys):
                passkey = {"user_id": id, "credential_id": f"{id}{n}", "created_at": added}
                mongo.credentials.insert_one(passkey)
            return id

        opened_by(passkeys=2, emails=(False,))
        opened_by("google")
        opened_by("google", emails=(False,))
        opened_by("work")
        opened_by(emails=(True, True, False))
        # One more way in each, and one that was never finished.
        opened_by("google", "work")
        opened_by("google", passkeys=1)
        both = opened_by(passkeys=1, emails=(True,))
        opened_by()
        body = operator_client.get("/api/operator/accounts").json()
        one = operator_client.get(f"/api/operator/accounts/{both}").json()
        doors = {(door["kind"], door["provider"]): door["accounts"] for door in body["only_door"]}
        assert doors == {
            ("passkey", None): 1,
            ("provider", "google"): 2,
            ("provider", "work"): 1,
            ("address", None): 1,
        }
        assert (one["passkeys"], one["email_sign_ins"]) == (1, 1)

    def test_an_account_made_by_email_is_a_finished_sign_up(self, operator_client, mongo):
        now = datetime.now(UTC)
        made = {"email": "a@example.test", "created_at": now.strftime("%Y-%m-%dT%H:%M:%S.%fZ")}
        proved = {"address": "a@example.test", "proved_at": now.isoformat()}
        mongo.users.insert_many([made | {"emails": [proved]}, made])
        wave = operator_client.get("/api/operator/abuse").json()["signup_wave"]
        assert wave["completed"] == 1

    def test_a_sign_up_nobody_finished_is_listed_and_is_nobody(self, operator_client, mongo):
        """The app's own rule for one (`was_abandoned`): no way in, and never
        used. Each other row has one sign that somebody was there."""
        now = datetime.now(UTC)
        today = now.date().isoformat()

        def signed_up(name: str, **signs) -> str:
            made = {"email": f"{name}@example.test", "created_at": now.isoformat()}
            return str(mongo.users.insert_one(made | signs).inserted_id)

        signed_up(
            "proved", emails=[{"address": "proved@example.test", "proved_at": now.isoformat()}]
        )
        identity = {"issuer": "https://idp.example", "subject": "1", "linked_at": now.isoformat()}
        signed_up("linked", identities=[{"provider": "google"} | identity])
        signed_up("seen", last_seen_on=today)
        signed_up("provider-made", sso_provisioned=True)
        signed_up("suspended", suspended_at=now.isoformat())
        passkey = signed_up("passkey")
        mongo.credentials.insert_one(
            {"user_id": passkey, "credential_id": "one", "created_at": now.isoformat()}
        )
        # Neither a way in nor a day, and yet something in it.
        worked = signed_up("worked")
        mongo.timeLogs.insert_one(_session(worked, now - timedelta(hours=3), 1))
        planned = signed_up("planned")
        mongo.projects.insert_one({"user_id": planned, "name": "a"})
        signed_up("left")

        body = operator_client.get("/api/operator/accounts").json()
        assert (body["total"], body["unfinished"], body["created_last_30d"]) == (8, 1, 8)
        assert len(body["rows"]) == 9
        unfinished = [r["email"] for r in body["rows"] if not r["finished"]]
        assert unfinished == ["left@example.test"]
        # The account's own page says the same of each, and so does the lookup,
        # by the address and by the id.
        own = {"Origin": OPERATOR_ORIGIN}
        for row in body["rows"]:
            one = operator_client.get(f"/api/operator/accounts/{row['id']}").json()
            found = [
                operator_client.post("/api/operator/accounts/lookup", json=by, headers=own).json()
                for by in ({"email": row["email"]}, {"id": row["id"]})
            ]
            said = {one["finished"], *(match["finished"] for [match] in found)}
            assert said == {row["finished"]}, row["email"]
        # Nor is it a sign-up on Trust and safety.
        signups = operator_client.get("/api/operator/abuse").json()["signups_per_day"]
        assert signups == [{"day": today, "value": 8.0}]

    def test_the_limit_cuts_the_rows_and_not_the_total(self, operator_client, mongo):
        seen = datetime.now(UTC).date().isoformat()
        mongo.users.insert_many(
            [{"email": f"p{i}@example.test", "last_seen_on": seen} for i in range(3)]
        )
        body = operator_client.get("/api/operator/accounts?limit=2").json()
        assert body["total"] == 3
        assert len(body["rows"]) == 2


class TestSeatsRead:
    def test_an_organisations_months_count_who_came_back_once(self, operator_client, mongo):
        """And nobody of another organisation. The times come without who it was."""
        org = mongo.organisations.insert_one({"name": "Quay"}).inserted_id
        now = datetime.now(UTC)
        year_ago = (now - timedelta(days=400)).isoformat()
        this_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        before = (this_month - timedelta(days=40)).isoformat()
        came_back = {"earlier": [{"joined_at": year_ago, "left_at": before}]}
        row = {"organisation_id": str(org), "role": "member"}
        try:
            mongo.org_members.insert_many(
                [
                    {**row, "user_id": "a", "joined_at": this_month.isoformat(), **came_back},
                    {**row, "user_id": "b", "joined_at": year_ago},
                    {**row, "organisation_id": "another", "user_id": "b", "joined_at": year_ago},
                ]
            )
            detail = operator_client.get(f"/api/operator/organisations/{org}").json()
        finally:
            mongo.org_members.delete_many({})
            mongo.organisations.delete_many({})
        months = detail["seats_by_month"]
        assert len(months) == 12
        # Forty days before the 1st is always in the month before the last.
        assert [m["seats"] for m in months[:4]] == [2, 1, 1, 2]
        assert months[0]["month"] == this_month.date().isoformat()
