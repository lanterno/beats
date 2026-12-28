"""The startup migrations: the one that gives every project a `kind`, the one
that then clears the personal goal where the contract has replaced it, the one
that moves a Sunday-stored plan to its Monday, the one that gives a connected
assignment back the history it kept, the one that dates pairing codes, and the
one that says who entered each balance adjustment.

Documents are seeded raw through the synchronous test client and read back
raw, because what is under test is the on-disk shape: which fields each pass
sets or unsets and which it leaves exactly as they were. Two tests read the
result back through `MongoProjectRepository`, since the migration writes the
contract by hand and the repository must agree with it.
"""

import os
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pytest
from bson import ObjectId
from pymongo import AsyncMongoClient

from beats.domain.contracts import term_on
from beats.domain.models import PairingCode, ProjectKind, User
from beats.infrastructure.database import ensure_indexes
from beats.infrastructure.migrations import (
    clear_personal_goal_on_day_jobs,
    date_pairing_codes,
    drop_erased_invitees_invites,
    drop_retired_collections,
    forget_erased_invitees,
    migrate_project_kinds,
    respell_invited_addresses,
    unname_invented_addresses,
)
from beats.infrastructure.project_repositories import MongoProjectRepository
from beats.infrastructure.repositories import MongoUserRepository

USER = "user-1"


@pytest.fixture
async def db():
    client = AsyncMongoClient(os.environ.get("DB_DSN", "mongodb://localhost:27017"))
    try:
        yield client[os.environ.get("DB_NAME", "beats_test")]
    finally:
        await client.close()


@pytest.fixture(autouse=True)
def _fresh(mongo):
    """Each test seeds its own projects; the report's counts must be about them alone."""
    mongo.projects.delete_many({})
    mongo.timeLogs.delete_many({})


def _seed_project(mongo, **fields: Any) -> ObjectId:
    doc: dict[str, Any] = {"name": "job", "user_id": USER, "archived": False, **fields}
    return mongo.projects.insert_one(doc).inserted_id


def _created(day: date) -> ObjectId:
    """An id whose creation date is `day` — the base date of a project never worked on."""
    return ObjectId.from_datetime(datetime(day.year, day.month, day.day, 12, tzinfo=UTC))


def _seed_beat(mongo, project_id: ObjectId, start: Any, end: Any) -> None:
    mongo.timeLogs.insert_one(
        {"user_id": USER, "project_id": str(project_id), "start": start, "end": end, "tags": []}
    )


def _terms(doc: dict[str, Any]) -> list[tuple[str, float]]:
    return [(t["effective_from"], t["weekly_hours"]) for t in doc["contract"]["terms"]]


class TestMigrateProjectKinds:
    async def test_target_with_dated_overrides_becomes_terms_in_order(self, db, mongo):
        overrides = [
            {"effective_from": "2026-06-01", "note": "sabbatical"},
            {"effective_from": "2026-03-02", "weekly_goal": 30, "goal_type": "cap"},
        ]
        pid = _seed_project(
            mongo, weekly_goal=20, goal_type="target", goal_overrides=overrides, color="#123456"
        )
        _seed_beat(
            mongo,
            pid,
            datetime(2026, 1, 13, 9, tzinfo=UTC),
            datetime(2026, 1, 13, 10, tzinfo=UTC),
        )

        report = await migrate_project_kinds(db)

        assert (report.day_job, report.side_project, report.skipped) == (1, 0, 0)
        doc = mongo.projects.find_one({"_id": pid})
        assert doc["kind"] == "day_job"
        assert _terms(doc) == [("2026-01-13", 20.0), ("2026-03-02", 30.0), ("2026-06-01", 0.0)]
        # The personal goal is left as it was: clearing it is the second pass's.
        assert doc["weekly_goal"] == 20
        assert doc["goal_overrides"] == overrides
        assert doc["color"] == "#123456"

        project = await MongoProjectRepository(db.projects, USER).get_by_id(str(pid))
        assert project.kind is ProjectKind.DAY_JOB
        assert project.contract is not None
        assert project.contract.starts_on == date(2026, 1, 13)
        assert [t.note for t in project.contract.terms] == [None, None, "sabbatical"]

    @pytest.mark.parametrize(
        "fields",
        [{}, {"weekly_goal": 0, "goal_type": "target"}, {"weekly_goal": -5, "goal_type": "target"}],
        ids=["absent", "zero", "negative"],
    )
    async def test_no_goal_or_a_goal_of_nothing_is_a_side_project(self, db, mongo, fields):
        pid = _seed_project(mongo, **fields)

        report = await migrate_project_kinds(db)

        assert (report.day_job, report.side_project) == (0, 1)
        doc = mongo.projects.find_one({"_id": pid})
        assert doc["kind"] == "side_project"
        assert "contract" not in doc

    async def test_cap_stays_a_side_project_and_keeps_its_goal(self, db, mongo):
        pid = _seed_project(mongo, weekly_goal=10, goal_type="cap")

        report = await migrate_project_kinds(db)

        assert (report.day_job, report.side_project) == (0, 1)
        doc = mongo.projects.find_one({"_id": pid})
        assert doc["kind"] == "side_project"
        assert doc["weekly_goal"] == 10
        assert "contract" not in doc

    async def test_week_of_override_gives_one_term_and_stays_in_place(self, db, mongo):
        overrides = [{"week_of": "2026-04-06", "weekly_goal": 10}]
        pid = _seed_project(
            mongo,
            _id=_created(date(2026, 1, 5)),
            weekly_goal=20,
            goal_type="target",
            goal_overrides=overrides,
        )

        report = await migrate_project_kinds(db)

        doc = mongo.projects.find_one({"_id": pid})
        assert doc["kind"] == "day_job"
        assert _terms(doc) == [("2026-01-05", 20.0)]
        assert doc["goal_overrides"] == overrides
        # The week is in the log, so the user can be told it no longer applies.
        assert "2026-04-06" in report.lines[0]

    async def test_rerun_changes_nothing(self, db, mongo):
        _seed_project(mongo, weekly_goal=20, goal_type="target")
        _seed_project(mongo, weekly_goal=10, goal_type="cap")
        _seed_project(mongo)
        await migrate_project_kinds(db)
        before = list(mongo.projects.find().sort("_id"))

        report = await migrate_project_kinds(db)

        assert (report.migrated, report.skipped) == (0, 0)
        assert list(mongo.projects.find().sort("_id")) == before

    async def test_overrides_before_the_first_beat_the_latest_is_the_base_term(self, db, mongo):
        """Two terms on one day, or out of order, is what `Contract` rejects; an
        override already in force on the base date *is* the base term, and
        when two were, the latest — which is what `effective_goal` resolved to."""
        pid = _seed_project(
            mongo,
            weekly_goal=20,
            goal_type="target",
            goal_overrides=[
                {"effective_from": "2025-12-01", "weekly_goal": 35},
                {"effective_from": "2025-11-03", "weekly_goal": 30},
            ],
        )
        _seed_beat(
            mongo,
            pid,
            datetime(2026, 3, 10, 9, tzinfo=UTC),
            datetime(2026, 3, 10, 10, tzinfo=UTC),
        )

        await migrate_project_kinds(db)

        assert _terms(mongo.projects.find_one({"_id": pid})) == [("2026-03-10", 35.0)]

    async def test_a_term_restating_the_hours_before_it_is_dropped(self, db, mongo):
        pid = _seed_project(
            mongo,
            _id=_created(date(2026, 1, 5)),
            weekly_goal=20,
            goal_type="target",
            goal_overrides=[
                {"effective_from": "2026-03-02", "weekly_goal": 30},
                {"effective_from": "2026-04-06", "weekly_goal": 30},
                {"effective_from": "2026-05-04", "weekly_goal": 20},
            ],
        )

        await migrate_project_kinds(db)

        assert _terms(mongo.projects.find_one({"_id": pid})) == [
            ("2026-01-05", 20.0),
            ("2026-03-02", 30.0),
            ("2026-05-04", 20.0),
        ]

    async def test_the_contract_says_what_the_goal_said_every_week(self, db, mongo):
        """Decision 10, Monday by Monday: from the first beat on, `term_on` must
        give what `effective_goal` gave — through overrides before the first
        beat, two on one day, one restating the hours, and one to no goal."""
        overrides = [
            {"effective_from": "2025-12-01", "weekly_goal": 35},
            {"effective_from": "2025-11-03", "weekly_goal": 30},
            {"effective_from": "2026-03-02", "weekly_goal": 25},
            {"effective_from": "2026-03-02", "weekly_goal": 15},
            {"effective_from": "2026-04-06", "weekly_goal": 25},
            {"effective_from": "2026-06-01", "weekly_goal": None},
        ]
        pid = _seed_project(mongo, weekly_goal=20, goal_type="target", goal_overrides=overrides)
        _seed_beat(
            mongo,
            pid,
            datetime(2026, 1, 13, 9, tzinfo=UTC),
            datetime(2026, 1, 13, 10, tzinfo=UTC),
        )
        repo = MongoProjectRepository(db.projects, USER)
        before = await repo.get_by_id(str(pid))

        await migrate_project_kinds(db)

        contract = (await repo.get_by_id(str(pid))).contract
        assert contract is not None
        mondays = [date(2026, 1, 19) + timedelta(weeks=n) for n in range(26)]
        for monday in mondays:
            term = term_on(contract, monday)
            assert term is not None, monday
            assert term.hours_per_week == (before.effective_goal(monday)[0] or 0), monday

    async def test_base_term_starts_on_the_first_beat_or_the_documents_creation(self, db, mongo):
        worked = _seed_project(mongo, weekly_goal=20, goal_type="target")
        _seed_beat(
            mongo,
            worked,
            datetime(2026, 1, 13, 9, tzinfo=UTC),
            datetime(2026, 1, 13, 10, tzinfo=UTC),
        )
        # A restored backup: the import path stores the JSON's strings as they
        # are, and BSON sorts a string before every date — so this later beat
        # is the one a `$min` would pick.
        _seed_beat(mongo, worked, "2026-01-14T09:00:00+00:00", "2026-01-14T10:00:00+00:00")
        untouched = _seed_project(
            mongo, _id=_created(date(2025, 5, 6)), weekly_goal=20, goal_type="target"
        )

        await migrate_project_kinds(db)

        assert _terms(mongo.projects.find_one({"_id": worked})) == [("2026-01-13", 20.0)]
        assert _terms(mongo.projects.find_one({"_id": untouched})) == [("2025-05-06", 20.0)]

    async def test_a_beat_still_running_counts_as_the_earliest(self, db, mongo):
        pid = _seed_project(
            mongo, _id=_created(date(2026, 1, 1)), weekly_goal=20, goal_type="target"
        )
        _seed_beat(mongo, pid, datetime(2026, 2, 2, 9, tzinfo=UTC), None)
        _seed_beat(
            mongo,
            pid,
            datetime(2026, 2, 9, 9, tzinfo=UTC),
            datetime(2026, 2, 9, 10, tzinfo=UTC),
        )

        await migrate_project_kinds(db)

        assert _terms(mongo.projects.find_one({"_id": pid})) == [("2026-02-02", 20.0)]

    async def test_document_with_a_kind_is_left_alone(self, db, mongo):
        pid = _seed_project(mongo, kind="side_project", weekly_goal=20, goal_type="target")

        report = await migrate_project_kinds(db)

        assert (report.migrated, report.skipped) == (0, 0)
        doc = mongo.projects.find_one({"_id": pid})
        assert doc["kind"] == "side_project"
        assert doc["weekly_goal"] == 20
        assert "contract" not in doc

    @pytest.mark.parametrize(
        "fields",
        [
            {"weekly_goal": "20", "goal_type": "target"},
            {"weekly_goal": 20, "goal_type": "target", "goal_overrides": [None]},
        ],
        ids=["goal-not-a-number", "override-not-an-object"],
    )
    async def test_a_document_the_pass_cannot_read_is_skipped_and_the_rest_migrated(
        self, db, mongo, fields
    ):
        """The pass runs in `lifespan`: one document it cannot read must be logged and
        left without a kind, and must stop neither the other projects nor the boot."""
        bad = _seed_project(mongo, **fields)
        good = _seed_project(mongo, weekly_goal=20, goal_type="target")

        report = await migrate_project_kinds(db)

        assert (report.day_job, report.skipped) == (1, 1)
        assert "kind" not in mongo.projects.find_one({"_id": bad})
        assert mongo.projects.find_one({"_id": good})["kind"] == "day_job"


TODAY = date(2026, 9, 12)


def _contract(*terms: dict[str, Any]) -> dict[str, Any]:
    return {"terms": list(terms)}


def _custom(effective_from: str, weekly_hours: float) -> dict[str, Any]:
    return {
        "effective_from": effective_from,
        "schedule_type": "custom",
        "weekly_hours": weekly_hours,
    }


class TestClearPersonalGoalOnDayJobs:
    async def test_clears_where_the_contract_sets_the_goal_and_nowhere_else(self, db, mongo):
        overrides = [{"week_of": "2026-04-06", "weekly_goal": 10, "note": "conference"}]
        governed = _seed_project(
            mongo,
            kind="day_job",
            weekly_goal=20,
            goal_overrides=overrides,
            contract=_contract(_custom("2026-01-05", 20), _custom("2026-06-01", 30)),
        )
        objective = _seed_project(
            mongo,
            kind="day_job",
            weekly_goal=20,
            contract=_contract({"effective_from": "2026-01-05", "schedule_type": "objective"}),
        )
        not_started = _seed_project(
            mongo, kind="day_job", weekly_goal=20, contract=_contract(_custom("2026-10-05", 40))
        )
        no_contract = _seed_project(mongo, kind="day_job", weekly_goal=20)
        side = _seed_project(mongo, kind="side_project", weekly_goal=20, goal_type="target")

        report = await clear_personal_goal_on_day_jobs(db, today=TODAY)

        assert (report.cleared, report.skipped) == (1, 0)
        doc = mongo.projects.find_one({"_id": governed})
        assert "weekly_goal" not in doc
        # The overrides are the user's notes on weeks; the panel still lists them.
        assert doc["goal_overrides"] == overrides
        assert doc["contract"]["terms"][1]["weekly_hours"] == 30
        for untouched in (objective, not_started, no_contract, side):
            assert mongo.projects.find_one({"_id": untouched})["weekly_goal"] == 20

    async def test_rerun_is_a_no_op(self, db, mongo):
        _seed_project(
            mongo, kind="day_job", weekly_goal=20, contract=_contract(_custom("2026-01-05", 20))
        )
        _seed_project(mongo, kind="day_job", weekly_goal=20)
        await clear_personal_goal_on_day_jobs(db, today=TODAY)
        before = list(mongo.projects.find().sort("_id"))

        report = await clear_personal_goal_on_day_jobs(db, today=TODAY)

        assert (report.cleared, report.skipped) == (0, 0)
        assert list(mongo.projects.find().sort("_id")) == before

    async def test_a_contract_the_pass_cannot_read_is_skipped_and_the_rest_cleared(self, db, mongo):
        bad = _seed_project(mongo, kind="day_job", weekly_goal=20, contract={"terms": []})
        good = _seed_project(
            mongo, kind="day_job", weekly_goal=20, contract=_contract(_custom("2026-01-05", 20))
        )

        report = await clear_personal_goal_on_day_jobs(db, today=TODAY)

        assert (report.cleared, report.skipped) == (1, 1)
        assert mongo.projects.find_one({"_id": bad})["weekly_goal"] == 20
        assert "weekly_goal" not in mongo.projects.find_one({"_id": good})

    async def test_both_passes_in_one_boot_leave_a_contract_and_no_goal(self, db, mongo):
        """The order `lifespan` runs them in: a target goal becomes the contract,
        and the same boot then drops the goal the contract was derived from."""
        pid = _seed_project(
            mongo, _id=_created(date(2026, 1, 5)), weekly_goal=20, goal_type="target"
        )

        await migrate_project_kinds(db)
        await clear_personal_goal_on_day_jobs(db, today=TODAY)

        doc = mongo.projects.find_one({"_id": pid})
        assert doc["kind"] == "day_job"
        assert _terms(doc) == [("2026-01-05", 20.0)]
        assert "weekly_goal" not in doc
        project = await MongoProjectRepository(db.projects, USER).get_by_id(str(pid))
        assert project.effective_goal(date(2026, 9, 7)) == (20.0, project.goal_type)


class TestMoveSundayPlans:
    """The Plan page stored weeks under their UTC Monday, a Sunday east of Greenwich."""

    @pytest.fixture(autouse=True)
    def _no_plans(self, mongo):
        mongo.weekly_plans.delete_many({})

    @staticmethod
    def _plan(mongo, week_of: str, user_id: str = USER, hours: float = 10) -> ObjectId:
        return mongo.weekly_plans.insert_one(
            {
                "user_id": user_id,
                "week_of": week_of,
                "budgets": [{"project_id": "p1", "planned_hours": hours}],
            }
        ).inserted_id

    async def test_a_sunday_plan_moves_to_the_monday_after_it(self, db, mongo):
        from beats.infrastructure.plan_migration import move_sunday_plans_to_monday

        pid = self._plan(mongo, "2026-10-11")
        assert await move_sunday_plans_to_monday(db) == []
        doc = mongo.weekly_plans.find_one({"_id": pid})
        assert doc["week_of"] == "2026-10-12"
        assert doc["budgets"] == [{"project_id": "p1", "planned_hours": 10}]

    async def test_a_monday_plan_stays(self, db, mongo):
        from beats.infrastructure.plan_migration import move_sunday_plans_to_monday

        pid = self._plan(mongo, "2026-10-12")
        await move_sunday_plans_to_monday(db)
        assert mongo.weekly_plans.find_one({"_id": pid})["week_of"] == "2026-10-12"

    async def test_an_existing_monday_plan_wins_and_the_sunday_one_is_kept(self, db, mongo):
        from beats.infrastructure.plan_migration import move_sunday_plans_to_monday

        sunday = self._plan(mongo, "2026-10-11", hours=5)
        monday = self._plan(mongo, "2026-10-12", hours=8)
        assert await move_sunday_plans_to_monday(db) == [str(sunday)]
        assert mongo.weekly_plans.find_one({"_id": sunday})["week_of"] == "2026-10-11"
        assert mongo.weekly_plans.find_one({"_id": monday})["budgets"][0]["planned_hours"] == 8

    async def test_another_users_monday_does_not_block_the_move(self, db, mongo):
        from beats.infrastructure.plan_migration import move_sunday_plans_to_monday

        mine = self._plan(mongo, "2026-10-11")
        self._plan(mongo, "2026-10-12", user_id="user-2")
        assert await move_sunday_plans_to_monday(db) == []
        assert mongo.weekly_plans.find_one({"_id": mine})["week_of"] == "2026-10-12"

    async def test_a_second_boot_has_nothing_to_do(self, db, mongo):
        from beats.infrastructure.plan_migration import move_sunday_plans_to_monday

        pid = self._plan(mongo, "2026-10-11")
        await move_sunday_plans_to_monday(db)
        await move_sunday_plans_to_monday(db)
        assert mongo.weekly_plans.find_one({"_id": pid})["week_of"] == "2026-10-12"


class TestMarkConnectedAssignments:
    """#404: until `private_before`, an assignment made by a connect had only
    `shared_from` to say what the member kept back — and a reassignment moves
    that. The connects made before the field existed are read back out of the
    audit log, which has recorded every one of them since stage 2."""

    @pytest.fixture(autouse=True)
    def _fresh_org(self, mongo):
        for name in ("org_assignments", "org_audit", "organisations"):
            mongo[name].delete_many({})

    @staticmethod
    def _organisation(mongo, timezone: str = "Europe/Berlin") -> str:
        return str(
            mongo.organisations.insert_one({"name": "Acme", "timezone": timezone}).inserted_id
        )

    @staticmethod
    def _assignment(mongo, org_id: str, project_id: str, shared_from: str) -> ObjectId:
        return mongo.org_assignments.insert_one(
            {
                "organisation_id": org_id,
                "project_id": project_id,
                "user_id": USER,
                "shared_from": shared_from,
            }
        ).inserted_id

    @staticmethod
    def _connected(mongo, org_id: str, project_id: str, shared_from: str) -> None:
        mongo.org_audit.insert_one(
            {
                "organisation_id": org_id,
                "at": "2026-03-04T10:00:00+00:00",
                "actor_user_id": USER,
                "event": "project.connected",
                "subject_user_id": USER,
                "project_id": project_id,
                "details": {"shared_from": shared_from},
            }
        )

    async def test_a_connect_gets_its_day_back_and_an_assignment_gets_nothing(self, db, mongo):
        from beats.infrastructure.migrations import mark_connected_assignments

        org = self._organisation(mongo)
        # Local midnight in Berlin on 4 March, as the connect stored it.
        connected = self._assignment(mongo, org, "p-connected", "2026-03-03T23:00:00+00:00")
        assigned = self._assignment(mongo, org, "p-assigned", "2026-03-04T09:00:00+00:00")
        self._connected(mongo, org, "p-connected", "2026-03-03T23:00:00+00:00")

        report = await mark_connected_assignments(db)
        assert (report.marked, report.skipped) == (1, 0)

        marked = mongo.org_assignments.find_one({"_id": connected})
        assert marked["private_before"] == "2026-03-03T23:00:00+00:00"
        # The day is read in the organisation's timezone, so the member's
        # choice comes back as the 4th and not as the 3rd.
        assert marked["private_before_day"] == "2026-03-04"
        # A project the organisation has owned all along keeps nothing back.
        assert "private_before" not in mongo.org_assignments.find_one({"_id": assigned})

    async def test_a_second_boot_has_nothing_to_do(self, db, mongo):
        from beats.infrastructure.migrations import mark_connected_assignments

        org = self._organisation(mongo)
        self._assignment(mongo, org, "p1", "2026-03-03T23:00:00+00:00")
        self._connected(mongo, org, "p1", "2026-03-03T23:00:00+00:00")

        assert (await mark_connected_assignments(db)).marked == 1
        assert (await mark_connected_assignments(db)).marked == 0

    async def test_an_event_it_cannot_read_is_counted_and_the_rest_marked(self, db, mongo):
        from beats.infrastructure.migrations import mark_connected_assignments

        org = self._organisation(mongo)
        self._assignment(mongo, org, "p1", "2026-03-03T23:00:00+00:00")
        self._connected(mongo, org, "p1", "2026-03-03T23:00:00+00:00")
        self._connected(mongo, org, "p2", "not a date")

        report = await mark_connected_assignments(db)
        assert (report.marked, report.skipped) == (1, 1)


class TestDatePairingCodes:
    """Pairing codes were stored with ISO-string dates, which their TTL index never expires."""

    NOW = datetime(2026, 10, 30, 12, 0, tzinfo=UTC)

    @pytest.fixture(autouse=True)
    def _no_codes(self, mongo):
        mongo.pairing_codes.delete_many({})

    @staticmethod
    def _stored_as_strings(mongo, code_hash: str, expires_at: datetime) -> ObjectId:
        """A code as the repository wrote it before: through `model_dump(mode="json")`."""
        code = PairingCode(
            user_id=USER,
            code_hash=code_hash,
            created_at=expires_at - timedelta(minutes=5),
            expires_at=expires_at,
        )
        doc = code.model_dump(mode="json", exclude_none=True)
        assert isinstance(doc["expires_at"], str)
        return mongo.pairing_codes.insert_one(doc).inserted_id

    async def test_an_expired_code_is_deleted(self, db, mongo):
        pid = self._stored_as_strings(mongo, "old", self.NOW - timedelta(days=90))
        report = await date_pairing_codes(db, now=self.NOW)
        assert (report.converted, report.deleted) == (0, 1)
        assert mongo.pairing_codes.find_one({"_id": pid}) is None

    async def test_a_live_code_is_given_dates_and_kept(self, db, mongo):
        """Issued by the revision being replaced, minutes before the boot: a
        daemon being paired across the deploy can still redeem it."""
        expires_at = self.NOW + timedelta(minutes=3)
        pid = self._stored_as_strings(mongo, "live", expires_at)
        report = await date_pairing_codes(db, now=self.NOW)
        assert (report.converted, report.deleted) == (1, 0)
        doc = mongo.pairing_codes.find_one({"_id": pid})
        # BSON dates come back naive, in UTC.
        assert doc["expires_at"] == expires_at.replace(tzinfo=None)
        assert doc["created_at"] == (expires_at - timedelta(minutes=5)).replace(tzinfo=None)
        assert (doc["user_id"], doc["code_hash"]) == (USER, "live")

    async def test_a_code_whose_date_cannot_be_read_is_deleted(self, db, mongo):
        pid = mongo.pairing_codes.insert_one(
            {"user_id": USER, "code_hash": "garbled", "expires_at": "soon"}
        ).inserted_id
        report = await date_pairing_codes(db, now=self.NOW)
        assert report.deleted == 1
        assert mongo.pairing_codes.find_one({"_id": pid}) is None

    async def test_a_code_already_stored_with_dates_is_left_alone(self, db, mongo):
        """Expired or not, a dated code is the TTL index's to remove."""
        expired = self.NOW.replace(tzinfo=None) - timedelta(minutes=1)
        pid = mongo.pairing_codes.insert_one(
            {"user_id": USER, "code_hash": "dated", "expires_at": expired}
        ).inserted_id
        report = await date_pairing_codes(db, now=self.NOW)
        assert (report.converted, report.deleted) == (0, 0)
        assert mongo.pairing_codes.find_one({"_id": pid})["expires_at"] == expired

    async def test_a_second_boot_has_nothing_to_do(self, db, mongo):
        self._stored_as_strings(mongo, "old", self.NOW - timedelta(days=1))
        self._stored_as_strings(mongo, "live", self.NOW + timedelta(minutes=1))
        await date_pairing_codes(db, now=self.NOW)
        report = await date_pairing_codes(db, now=self.NOW)
        assert (report.converted, report.deleted) == (0, 0)
        assert mongo.pairing_codes.count_documents({"expires_at": {"$type": "string"}}) == 0


class TestDropErasedInviteesInvites:
    """Erasure used to keep an accepted invitation's address, which no purge reaches."""

    @pytest.fixture(autouse=True)
    def _no_invites(self, mongo):
        mongo.org_invites.delete_many({})

    @staticmethod
    def _invite(mongo, **fields: Any) -> ObjectId:
        doc = {
            "organisation_id": "org",
            "token": str(ObjectId()),
            "email": "person@example.com",
            "created_by": USER,
            "expires_at": datetime(2026, 11, 1, tzinfo=UTC),
            **fields,
        }
        return mongo.org_invites.insert_one(doc).inserted_id

    async def test_only_the_invitations_an_erasure_left_are_deleted(self, db, mongo):
        taken = datetime(2026, 10, 20, tzinfo=UTC).isoformat()
        left = self._invite(mongo, accepted_at=taken)
        kept = self._invite(mongo, accepted_at=taken, accepted_by=USER)
        waiting = self._invite(mongo)
        link = self._invite(mongo, email=None)

        assert await drop_erased_invitees_invites(db) == 1
        assert mongo.org_invites.find_one({"_id": left}) is None
        for oid in (kept, waiting, link):
            assert mongo.org_invites.find_one({"_id": oid}) is not None
        assert await drop_erased_invitees_invites(db) == 0


class TestForgetErasedInvitees:
    """The audit log's line on an invitation named the address after its account was
    erased. Erasure clears it now; this clears the ones from before."""

    @pytest.fixture(autouse=True)
    def _fresh(self, mongo):
        for name in ("org_members", "org_audit", "org_invites", "users"):
            mongo[name].delete_many({})

    @staticmethod
    def _invited(mongo, at: str, email: str, org: str = "org") -> ObjectId:
        details = {"email": email, "role": "member", "link": False}
        doc = {"organisation_id": org, "event": "member.invited", "at": at, "details": details}
        return mongo.org_audit.insert_one(doc).inserted_id

    async def test_only_the_lines_from_before_the_erasure_lose_the_address(self, db, mongo):
        member = mongo.org_members.insert_one(
            {"organisation_id": "org", "email": "Ana@example.com"}
        ).inserted_id
        before, after = "2026-11-01T09:00:00+00:00", "2026-12-01T09:00:00+00:00"
        invited = self._invited(mongo, before, "ana@example.com")
        elsewhere = self._invited(mongo, before, "ana@example.com", org="another")
        mongo.org_audit.insert_one(
            {
                "organisation_id": "org",
                "event": "account.erased",
                "at": "2026-11-20T09:00:00+00:00",
                "subject_user_id": f"erased:{member}",
            }
        )
        # Them with a new account, or somebody who has the address now.
        again = self._invited(mongo, after, "ana@example.com")
        other = self._invited(mongo, before, "bob@example.com")

        for token, at in (("old", before), ("new", after)):
            mongo.org_invites.insert_one(
                {
                    "organisation_id": "org",
                    "token": token,
                    "email": "ana@example.com",
                    "created_at": at,
                    "accepted_at": None,
                }
            )

        assert await forget_erased_invitees(db) == 2
        assert mongo.org_invites.distinct("token") == ["new"]
        kept = {doc["_id"]: doc.get("details") for doc in mongo.org_audit.find()}
        assert kept[invited] == {"role": "member", "link": False}
        for oid in (elsewhere, again, other):
            assert "email" in kept[oid]
        assert await forget_erased_invitees(db) == 0

    async def test_an_address_an_account_has_now_is_left(self, db, mongo):
        mongo.users.insert_one({"email": "ANA@example.com"})
        member = mongo.org_members.insert_one(
            {"organisation_id": "org", "email": "ana@example.com"}
        ).inserted_id
        self._invited(mongo, "2026-11-01T09:00:00+00:00", "ana@example.com")
        mongo.org_audit.insert_one(
            {
                "organisation_id": "org",
                "event": "account.erased",
                "at": "2026-11-20T09:00:00+00:00",
                "subject_user_id": f"erased:{member}",
            }
        )
        assert await forget_erased_invitees(db) == 0

    async def test_who_asked_to_join_and_has_no_account_is_not_named(self, db, mongo):
        gone, here = str(ObjectId()), str(mongo.users.insert_one({}).inserted_id)
        for person in (gone, here):
            mongo.org_audit.insert_one(
                {"event": "member.requested", "actor_user_id": person, "subject_user_id": person}
            )
        mongo.org_audit.insert_one({"event": "request.rejected", "subject_user_id": gone})

        assert await forget_erased_invitees(db) == 3
        assert mongo.org_audit.distinct("subject_user_id") == sorted(["erased", here])
        assert mongo.org_audit.distinct("actor_user_id") == sorted(["erased", here])
        assert await forget_erased_invitees(db) == 0

    async def test_an_invitation_from_before_the_normal_form_gets_it(self, db, mongo):
        old, new = "ana@m\u00fcnchen.example", "ana@xn--mnchen-3ya.example"
        invite = mongo.org_invites.insert_one({"token": "t", "email": old}).inserted_id
        line = self._invited(mongo, "2026-11-01T09:00:00+00:00", old)

        assert await respell_invited_addresses(db) == 2
        assert mongo.org_invites.find_one({"_id": invite})["email"] == new
        assert mongo.org_audit.find_one({"_id": line})["details"]["email"] == new
        assert await respell_invited_addresses(db) == 0


class TestMarkEnteredAdjustments:
    """An adjustment did not say who entered it, so the employer's write could
    not tell the member's own from its own. The audit log has every
    employer-entered one since stage 3; the rest are the member's."""

    @pytest.fixture(autouse=True)
    def _fresh_adjustments(self, mongo):
        for name in ("balance_adjustments", "org_audit"):
            mongo[name].delete_many({})

    @staticmethod
    def _adjustment(mongo, day: str, hours: float = -8, project: str = "p1") -> ObjectId:
        return mongo.balance_adjustments.insert_one(
            {"user_id": USER, "project_id": project, "date": day, "kind": "delta", "hours": hours}
        ).inserted_id

    @staticmethod
    def _event(mongo, event: str, at: str, project: str = "p1", **details: Any) -> None:
        mongo.org_audit.insert_one(
            {
                "organisation_id": "org",
                "at": at,
                "actor_user_id": "admin-1",
                "event": event,
                "subject_user_id": USER,
                "project_id": project,
                "details": details,
            }
        )

    def _entered(self, mongo, day: str, at: str, project: str = "p1") -> None:
        self._event(mongo, "adjustment.entered", at, project, date=day, kind="delta", hours=-8)

    async def test_the_employers_are_marked_and_the_rest_are_the_members(self, db, mongo):
        from beats.infrastructure.migrations import mark_entered_adjustments

        theirs = self._adjustment(mongo, "2026-03-02")
        own = self._adjustment(mongo, "2026-03-09", hours=4)
        self._entered(mongo, "2026-03-02", "2026-03-10T09:00:00+00:00")

        report = await mark_entered_adjustments(db)
        assert (report.marked, report.own) == (1, 1)
        assert mongo.balance_adjustments.find_one({"_id": theirs})["entered_by"] == "admin-1"
        doc = mongo.balance_adjustments.find_one({"_id": own})
        assert "entered_by" in doc
        assert doc["entered_by"] is None
        # Every document now has the field, so the next boot reads nothing.
        again = await mark_entered_adjustments(db)
        assert (again.marked, again.own) == (0, 0)

    async def test_where_the_member_may_have_rewritten_it_it_stays_theirs(self, db, mongo):
        """After the contract was handed back, or the project assigned anew,
        the member could write on that day again; a document that no longer
        has the event's hours is a rewrite. Either way it is left as theirs:
        they can change one wrongly called theirs, never one wrongly called
        the employer's."""
        from beats.infrastructure.migrations import mark_entered_adjustments

        released = self._adjustment(mongo, "2026-03-02", project="p-released")
        self._entered(mongo, "2026-03-02", "2026-03-10T09:00:00+00:00", project="p-released")
        self._event(mongo, "contract.released", "2026-03-11T09:00:00+00:00", "p-released")
        rewritten = self._adjustment(mongo, "2026-03-02", hours=-2, project="p-rewritten")
        self._entered(mongo, "2026-03-02", "2026-03-10T09:00:00+00:00", project="p-rewritten")
        # An assignment before the entry let nothing be rewritten after it.
        kept = self._adjustment(mongo, "2026-03-02", project="p-kept")
        self._event(mongo, "project.assigned", "2026-03-01T09:00:00+00:00", "p-kept")
        self._entered(mongo, "2026-03-02", "2026-03-10T09:00:00+00:00", project="p-kept")

        report = await mark_entered_adjustments(db)
        assert (report.marked, report.own) == (1, 2)
        for oid in (released, rewritten):
            assert mongo.balance_adjustments.find_one({"_id": oid})["entered_by"] is None
        assert mongo.balance_adjustments.find_one({"_id": kept})["entered_by"] == "admin-1"


class TestDateMcpTokens:
    """A token made before lifetimes never expired. It gets the default one
    from the day it was made, as the BSON date the TTL index acts on."""

    async def test_a_token_without_a_lifetime_gets_the_default_once(self, db, mongo):
        from beats.infrastructure.migrations import date_mcp_tokens

        mongo.mcp_tokens.delete_many({})
        made = datetime(2026, 12, 1, 9, 30, tzinfo=UTC)
        old = mongo.mcp_tokens.insert_one(
            {"user_id": USER, "name": "a", "token_hash": "old", "created_at": made.isoformat()}
        ).inserted_id
        chosen = datetime(2027, 1, 1, tzinfo=UTC)
        new = mongo.mcp_tokens.insert_one(
            {"user_id": USER, "name": "b", "token_hash": "new", "expires_at": chosen}
        ).inserted_id

        assert await date_mcp_tokens(db) == 1
        # BSON dates come back naive, in UTC.
        stamped = mongo.mcp_tokens.find_one({"_id": old})["expires_at"]
        assert stamped == (made + timedelta(days=90)).replace(tzinfo=None)
        assert mongo.mcp_tokens.find_one({"_id": new})["expires_at"] == chosen.replace(tzinfo=None)
        assert await date_mcp_tokens(db) == 0


class TestUnnameInventedAddresses:
    """The address invented for an account a provider made named the provider."""

    async def test_only_those_and_once(self, db, mongo):
        digest = "0123456789abcdef01234567"
        named = [
            f"my-idp-{digest}@sso.invalid",
            f"1a2b3c4d-my-idp-{digest}@sso.invalid",
            "z6Mkidp@sso.home.space.invalid",
        ]
        kept = ["ana@example.test", f"{digest}@sso.invalid"]
        made = mongo.users.insert_many(
            [{"email": email, "sso_provisioned": True} for email in (*named, *kept)]
        ).inserted_ids
        try:
            assert await unname_invented_addresses(db) == 3
            now = [mongo.users.find_one({"_id": one})["email"] for one in made]
            assert now[3:] == kept
            assert all("idp" not in email and digest not in email for email in now[:3])
            assert await unname_invented_addresses(db) == 0
        finally:
            mongo.users.delete_many({"_id": {"$in": made}})


class TestUserIndexes:
    """Two indexes on `users` took the place of two that an older API built."""

    async def test_the_older_ones_go_and_two_may_share_an_address(self, db, mongo):
        mongo.users.create_index("email", unique=True)
        mongo.users.create_index(
            [("identities.issuer", 1), ("identities.subject", 1)],
            unique=True,
            partialFilterExpression={"identities.subject": {"$type": "string"}},
        )
        await ensure_indexes(db)
        await ensure_indexes(db)
        names = set(mongo.users.index_information())
        assert {"email_label", "identity_holder"} <= names
        assert not {"email_1", "identities.issuer_1_identities.subject_1"} & names
        two = mongo.users.insert_many([{"email": "ana@two.test"}, {"email": "ana@two.test"}])
        mongo.users.delete_many({"_id": {"$in": two.inserted_ids}})

    async def test_a_linked_identity_is_looked_up_by_its_index(self, db, mongo):
        """Measured by what is read: the planner passes over a partial index
        whose condition it cannot find in the question."""
        identity = {"issuer": "https://idp.test", "subject": "ana"}
        made = mongo.users.insert_many(
            [{"email": f"{n}@looked.test"} for n in range(5)]
            + [{"email": "ana@looked.test", "identities": [{"provider": "idp", **identity}]}]
        ).inserted_ids
        asked: list[dict[str, Any]] = []

        class Asked(MongoUserRepository):
            async def _find_one(self, query: dict[str, Any]) -> User | None:
                asked.append(query)
                return await super()._find_one(query)

        try:
            found = await Asked(db.users).get_by_identity("https://idp.test", "ana")
            assert found is not None
            assert found.email == "ana@looked.test"
            stats = mongo.users.find(asked[0]).explain()["executionStats"]
            assert stats["totalDocsExamined"] == 1
        finally:
            mongo.users.delete_many({"_id": {"$in": made}})


class TestDropRetiredCollections:
    """Everybody's rows go for good, so what it leaves matters as much as what it drops."""

    async def test_the_retired_go_and_nothing_else_does(self, db, mongo):
        retired = {
            "daily_notes",
            "intentions",
            "recurring_intentions",
            "review_answers",
            "signal_summaries",
            "weekly_reviews",
        }
        near = {"weekly_plans", "weekly_digests", "daily_briefs", "coach_memory", "flow_windows"}
        for name in retired | near:
            mongo[name].insert_one({"user_id": "retired-test"})
        before = set(mongo.list_collection_names())

        assert set(await drop_retired_collections(db)) == retired
        assert before - set(mongo.list_collection_names()) == retired
        for name in near:
            assert mongo[name].delete_many({"user_id": "retired-test"}).deleted_count == 1
        assert await drop_retired_collections(db) == []
