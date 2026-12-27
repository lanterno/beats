"""Tests for the ledger assembly, on fixed dates.

One fixture carries most of them: a day job whose contract went from 60 % to
80 % of 42 h on a Monday, took a full week off, and is read on a Thursday ten
weeks in — so one call shows a week before the first term, six under the old
rate, one under the new, the vacation week, and the open one. The figures are
worked out by hand below and asserted as such; the row-to-row invariant is
then checked for every pair, which is what a reader of the ledger does by eye.
"""

from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

import pytest
from bson import ObjectId

from beats.domain.ledger import assemble_ledger, first_week
from beats.domain.models import (
    Absence,
    AbsenceType,
    AdjustmentKind,
    BalanceAdjustment,
    Contract,
    ContractTerm,
    GoalOverride,
    GoalType,
    LedgerNote,
    LedgerNoteKind,
    Project,
    ProjectKind,
    ProjectOrganisation,
    ScheduleType,
)

TODAY = date(2026, 3, 5)  # a Thursday
MONDAY = date(2026, 3, 2)  # its week
FIRST_TERM = date(2026, 1, 5)  # 60 % of 42 h = 25.2 h/week, 5.04 h/day
SECOND_TERM = date(2026, 2, 16)  # 80 % of 42 h = 33.6 h/week, 6.72 h/day
VACATION = date(2026, 2, 23)  # Mon–Fri off
OPENING = 2.0


def _monday(weeks_back: int) -> date:
    return MONDAY - timedelta(weeks=weeks_back)


def _term(effective_from: date, percentage: float) -> ContractTerm:
    return ContractTerm(
        effective_from=effective_from,
        schedule_type=ScheduleType.PART_TIME,
        full_time_hours=42,
        percentage=percentage,
    )


def _contract(*terms: ContractTerm, **fields) -> Contract:
    return Contract(
        terms=list(terms) or [_term(FIRST_TERM, 0.6), _term(SECOND_TERM, 0.8)],
        opening_balance_hours=OPENING,
        **fields,
    )


def _day_job(contract: Contract | None, **fields) -> Project:
    return Project(id="p1", name="Job", kind=ProjectKind.DAY_JOB, contract=contract, **fields)


def _worked() -> dict[date, float]:
    """6 h every weekday from the first term through Wednesday 4 March, bar
    the vacation week — and 3 h on that Wednesday, the last day worked."""
    hours: dict[date, float] = {}
    day = FIRST_TERM
    while day < TODAY:
        if day.weekday() < 5 and not VACATION <= day < VACATION + timedelta(days=5):
            hours[day] = 6.0
        day += timedelta(days=1)
    hours[TODAY - timedelta(days=1)] = 3.0
    return hours


def _vacation() -> list[Absence]:
    return [
        Absence(project_id="p1", date=VACATION + timedelta(days=n), type=AbsenceType.VACATION)
        for n in range(5)
    ]


def _ledger(
    project: Project | None = None,
    *,
    absences=None,
    holidays=None,
    worked=None,
    adjustments=(),
    today: date = TODAY,
    weeks: int = 10,
):
    if project is None:
        project = _day_job(_contract())
    contract = project.contract if project.kind is ProjectKind.DAY_JOB else None
    return assemble_ledger(
        project,
        contract,
        _vacation() if absences is None else absences,
        holidays or {},
        _worked() if worked is None else worked,
        {},
        adjustments,
        today,
        weeks,
        MONDAY,
    )


def _adjust(day: date, kind: AdjustmentKind, hours: float, note: str | None = None):
    return BalanceAdjustment(
        id=f"a-{day}", project_id="p1", date=day, kind=kind, hours=hours, note=note
    )


class TestLedgerWeeks:
    def test_weeks_are_newest_first_ending_with_the_current_one(self):
        ledger = _ledger()
        assert [w.week_of for w in ledger.weeks] == [_monday(n) for n in range(10)]
        assert _ledger(weeks=1).weeks[0].week_of == MONDAY
        assert len(_ledger(weeks=1).weeks) == 1

    def test_term_change_moves_the_expectation_and_the_goal_together(self):
        by_monday = {w.week_of: w for w in _ledger().weeks}
        old, new = by_monday[_monday(3)], by_monday[SECOND_TERM]
        assert (old.contract_expected, old.effective_goal) == (25.2, 25.2)
        assert (new.contract_expected, new.effective_goal) == (33.6, 33.6)
        assert new.effective_goal_type is GoalType.TARGET
        assert new.effective_goal_overridden is False

    def test_closing_balances_by_hand(self):
        # Opening 2 h; six weeks at +4.8 (30 worked against 25.2), one at −3.6
        # (30 against 33.6), the vacation week carried, the open week not
        # closed, and nothing before the first term.
        closing = [w.balance_end for w in _ledger().weeks]
        assert closing == [None, 27.2, 27.2, 30.8, 26.0, 21.2, 16.4, 11.6, 6.8, None]

    def test_full_vacation_week_expects_nothing_and_carries_the_balance(self):
        vacation, before = _ledger().weeks[1:3]
        assert vacation.week_of == VACATION
        assert vacation.contract_expected == 0  # owed nothing, as distinct from None
        assert vacation.worked == 0
        assert vacation.balance_end == before.balance_end

    def test_week_before_the_first_term_has_the_personal_goal_and_no_contract_figures(self):
        earliest = _ledger(_day_job(_contract(), weekly_goal=5)).weeks[-1]
        assert earliest.week_of < FIRST_TERM
        assert (earliest.contract_expected, earliest.balance_end) == (None, None)
        assert earliest.effective_goal == 5
        assert earliest.worked == 0

    def test_current_week_is_open(self):
        current = _ledger().weeks[0]
        assert current.week_of == MONDAY
        assert current.balance_end is None
        assert current.contract_expected == 33.6
        assert current.days == [6, 6, 3, 0, 0, 0, 0]
        assert current.worked == 15

    def test_each_closing_balance_moves_by_that_weeks_difference(self):
        # The row-to-row proof: balance(this week) − balance(the week before)
        # is worked − expected, to the cent, on every pair that has both.
        weeks = _ledger().weeks
        pairs = [
            (a, b)
            for a, b in pairwise(weeks)
            if a.balance_end is not None and b.balance_end is not None
        ]
        assert len(pairs) == 7
        for week, before in pairs:
            assert week.contract_expected is not None
            assert week.balance_end - before.balance_end == pytest.approx(
                week.worked - week.contract_expected, abs=0.01
            )

    def test_a_term_starting_mid_week_closes_its_first_partial_week(self):
        # First term from Wednesday 7 January. The week has an expectation
        # (three days at 5.04) and so a closing balance; both count from the
        # Wednesday, while `worked` shows every hour logged — Monday's and
        # Tuesday's 6 h are shown and charged nothing. The week before has
        # neither figure, and the next moves by its own worked − expected.
        wednesday = FIRST_TERM + timedelta(days=2)
        ledger = _ledger(_day_job(_contract(_term(wednesday, 0.6), _term(SECOND_TERM, 0.8))))
        by_monday = {w.week_of: w for w in ledger.weeks}
        first = by_monday[FIRST_TERM]
        assert ledger.since == wednesday
        assert first.contract_expected == pytest.approx(15.12)
        assert first.worked == 30
        assert first.balance_end == pytest.approx(OPENING + 18 - 15.12)
        assert first.balance_moved == pytest.approx(18 - 15.12)
        before = by_monday[FIRST_TERM - timedelta(weeks=1)]
        assert (before.contract_expected, before.balance_end) == (None, None)
        assert before.balance_moved is None
        second = by_monday[FIRST_TERM + timedelta(weeks=1)]
        assert second.balance_end == pytest.approx(first.balance_end + 30 - 25.2)
        assert second.balance_moved == pytest.approx(30 - 25.2)

    def test_hours_under_an_objective_term_move_no_close(self):
        # AHM-82. 60 % from 5 January, objective from Wednesday 4 February,
        # 80 % from 16 February. The week of 2 February owes Monday and
        # Tuesday (10.08) and counts only their 12 h of its 30; the week
        # after owes nothing and has no close; the 80 % week moves from the
        # close the 60 % term left, its own 30 h against 33.6. None of the
        # 48 h worked under the objective term is overtime.
        objective = ContractTerm(
            effective_from=date(2026, 2, 4), schedule_type=ScheduleType.OBJECTIVE
        )
        contract = _contract(_term(FIRST_TERM, 0.6), objective, _term(SECOND_TERM, 0.8))
        by_monday = {w.week_of: w for w in _ledger(_day_job(contract)).weeks}
        split = by_monday[date(2026, 2, 2)]
        assert (split.worked, split.contract_expected) == (30, pytest.approx(10.08))
        assert split.balance_moved == pytest.approx(12 - 10.08)
        assert split.balance_end == pytest.approx(OPENING + 4 * 4.8 + 1.92)
        owed_nothing = by_monday[date(2026, 2, 9)]
        assert (owed_nothing.worked, owed_nothing.balance_end) == (30, None)
        after = by_monday[SECOND_TERM]
        assert after.balance_moved == pytest.approx(30 - 33.6)
        assert after.balance_end == pytest.approx(split.balance_end + 30 - 33.6)

    def test_a_term_starting_on_saturday_leaves_its_week_before_the_contract(self):
        # The same rule for both figures: no weekday owes, so no expectation
        # and no closing balance — but the Saturday's hours count, and move
        # the next week's close.
        saturday = FIRST_TERM + timedelta(days=5)
        worked = {**_worked(), saturday: 2.0}
        ledger = _ledger(
            _day_job(_contract(_term(saturday, 0.6), _term(SECOND_TERM, 0.8))), worked=worked
        )
        by_monday = {w.week_of: w for w in ledger.weeks}
        first = by_monday[FIRST_TERM]
        assert (first.contract_expected, first.balance_end, first.worked) == (None, None, 32)
        assert by_monday[FIRST_TERM + timedelta(weeks=1)].balance_end == pytest.approx(
            OPENING + 2 + 30 - 25.2
        )
        # The week that first closes moves from the opening balance, so the
        # Saturday's hours are in a +/− rather than in none.
        assert first.balance_moved is None
        assert by_monday[FIRST_TERM + timedelta(weeks=1)].balance_moved == pytest.approx(
            2 + 30 - 25.2
        )

    def test_a_term_starting_on_saturday_after_one_that_owes_nothing_moves_the_next_close(self):
        # AHM-82. 60 % from 5 January, objective for the week of 12 January,
        # 60 % again from Saturday 17 January with 2 h worked that day. The
        # objective week has no close, and the Saturday's hours count: they
        # are in the next week's +/− rather than in none, so the close
        # before the gap plus the move reaches the close after it.
        saturday = date(2026, 1, 17)
        objective = ContractTerm(
            effective_from=date(2026, 1, 12), schedule_type=ScheduleType.OBJECTIVE
        )
        contract = _contract(
            _term(FIRST_TERM, 0.6), objective, _term(saturday, 0.6), _term(SECOND_TERM, 0.8)
        )
        ledger = _ledger(_day_job(contract), worked={**_worked(), saturday: 2.0})
        by_monday = {w.week_of: w for w in ledger.weeks}
        before, gap, after = (by_monday[FIRST_TERM + timedelta(weeks=n)] for n in range(3))
        assert (gap.balance_end, gap.balance_moved) == (None, None)
        assert after.balance_moved == pytest.approx(2 + 30 - 25.2)
        assert after.balance_end == pytest.approx(before.balance_end + after.balance_moved)

    def test_sunday_hours_close_with_their_own_week(self):
        # 3 h on Sunday 22 February and nothing else: the week ending that
        # Sunday moves by 3 − 33.6, the one after by −33.6 alone. The close
        # is through Sunday, not Saturday, and not into Monday.
        sunday = SECOND_TERM + timedelta(days=6)
        ledger = _ledger(absences=[], worked={sunday: 3.0})
        by_monday = {w.week_of: w for w in ledger.weeks}
        week, before, after = (
            by_monday[SECOND_TERM],
            by_monday[SECOND_TERM - timedelta(weeks=1)],
            by_monday[SECOND_TERM + timedelta(weeks=1)],
        )
        assert (week.worked, week.days[6]) == (3, 3)
        assert week.balance_end - before.balance_end == pytest.approx(3 - 33.6)
        assert after.balance_end - week.balance_end == pytest.approx(-33.6)

    def test_reading_up_the_moves_from_the_opening_balance_reaches_every_close(self):
        # The +/− column's proof: the opening, plus every week's move, plus
        # every adjustment through the week's Sunday, is that week's close —
        # with a payout and a cap among them, which the moves leave out.
        payout = _adjust(_monday(5) + timedelta(days=2), AdjustmentKind.DELTA, -4)
        cap = _adjust(SECOND_TERM + timedelta(days=6), AdjustmentKind.CAP, 20)
        weeks = list(reversed(_ledger(adjustments=[payout, cap]).weeks))
        running = OPENING
        closed = 0
        for week in weeks:
            assert (week.balance_moved is None) == (week.balance_end is None)
            if week.balance_end is None or week.balance_moved is None:
                continue
            running += week.balance_moved + sum(a.applied for a in week.adjustments)
            assert running == pytest.approx(week.balance_end, abs=0.01)
            closed += 1
        assert closed == 8

    def test_the_oldest_row_shown_moves_from_a_close_the_ledger_leaves_out(self):
        # Four weeks: the oldest shown is the week of 9 February, under the
        # first term. Its move is its own 30 − 25.2, read off the close of a
        # week the ledger does not hold.
        oldest = _ledger(weeks=4).weeks[-1]
        assert oldest.week_of == SECOND_TERM - timedelta(weeks=1)
        assert oldest.balance_moved == pytest.approx(30 - 25.2)


class TestLedgerTotals:
    def test_totals_are_the_balance_as_of_today_with_its_terms(self):
        ledger = _ledger()
        assert ledger.since == FIRST_TERM
        assert ledger.totals is not None
        # Through Wednesday: six weeks at 25.2, one at 33.6, none on vacation,
        # three days at 6.72. Worked: 7 × 30 h + 15 h this week.
        assert ledger.totals.expected == pytest.approx(204.96)
        assert ledger.totals.worked == 225
        assert ledger.totals.balance == pytest.approx(22.04)
        # And the last closed week plus this week's days lands on it.
        assert ledger.weeks[1].balance_end + 15 - 3 * 6.72 == pytest.approx(22.04)

    def test_opening_plus_worked_minus_expected_is_the_balance_to_the_cent(self):
        # Odd fractions, so each rounded term differs from its raw value:
        # 7 h 47 m and 5 h 23 m against 6.72 h days.
        worked = {_monday(1): 7 + 47 / 60, _monday(1) + timedelta(days=1): 5 + 23 / 60}
        totals = _ledger(absences=[], worked=worked).totals
        assert totals is not None
        assert totals.adjusted == 0
        assert OPENING + totals.worked - totals.expected == pytest.approx(totals.balance, abs=0.02)

    def test_the_four_terms_add_up_to_the_balance(self):
        # The same odd fractions and a reset to an odd target: four terms
        # and the balance, each rounded on its own, agree within 0.025.
        worked = {_monday(1): 7 + 47 / 60, _monday(1) + timedelta(days=1): 5 + 23 / 60}
        reset = [_adjust(_monday(1) + timedelta(days=1), AdjustmentKind.RESET, 3.333)]
        totals = _ledger(absences=[], worked=worked, adjustments=reset).totals
        assert totals is not None
        assert totals.adjusted != 0
        assert OPENING + totals.worked - totals.expected + totals.adjusted == pytest.approx(
            totals.balance, abs=0.025
        )


class TestLedgerEndedOn:
    def test_weeks_after_the_end_repeat_the_final_balance(self):
        # Ended on Wednesday 18 February, read three weeks later. The week it
        # ended in owes Monday to Wednesday (20.16) and counts the hours
        # through Wednesday (18), though `worked` shows all 30 logged; it
        # closes at 30.8 + 18 − 20.16. The weeks after owe nothing (0, not
        # None: the term still governs) and their hours no longer count, so
        # every later row shows the same final figure — and so does today's.
        ended = _contract(ended_on=SECOND_TERM + timedelta(days=2))
        ledger = _ledger(_day_job(ended), absences=[], today=TODAY + timedelta(weeks=1), weeks=4)
        by_monday = {w.week_of: w for w in ledger.weeks}
        final = pytest.approx(28.64)
        last = by_monday[SECOND_TERM]
        assert (last.contract_expected, last.worked) == (pytest.approx(20.16), 30)
        assert last.balance_end == final
        after = by_monday[SECOND_TERM + timedelta(weeks=1)]
        assert (after.contract_expected, after.worked, after.balance_end) == (0, 0, final)
        worked_after = by_monday[MONDAY]
        assert (worked_after.worked, worked_after.balance_end) == (15, final)
        assert ledger.totals is not None
        assert (ledger.totals.worked, ledger.totals.expected, ledger.totals.balance) == (
            198,
            pytest.approx(171.36),
            final,
        )

    def test_the_oldest_row_moves_by_the_hours_the_balance_counted(self):
        # AHM-81. Full time 40 h from 5 January, ended Wednesday 4 February,
        # 8 h every weekday through Friday 6 February, an opening balance of
        # 5 h, five weeks read on 5 March. The oldest row, the week of
        # 2 February, logged 40 h against 24 expected, but only Monday to
        # Wednesday count: the balance did not move off the close before it,
        # and worked − expected (+16) is not its +/−. Nor is the close itself
        # (5), which a zero opening would leave indistinguishable from no move.
        full_time = ContractTerm(
            effective_from=FIRST_TERM, schedule_type=ScheduleType.FULL_TIME, full_time_hours=40
        )
        ended_on = date(2026, 2, 4)
        contract = Contract(terms=[full_time], opening_balance_hours=5, ended_on=ended_on)
        worked = {
            FIRST_TERM + timedelta(days=n): 8.0
            for n in range((date(2026, 2, 6) - FIRST_TERM).days + 1)
            if (FIRST_TERM + timedelta(days=n)).weekday() < 5
        }
        ledger = _ledger(_day_job(contract), absences=[], worked=worked, weeks=5)
        oldest = ledger.weeks[-1]
        assert oldest.week_of == date(2026, 2, 2)
        assert (oldest.worked, oldest.contract_expected) == (40, 24)
        assert (oldest.balance_end, oldest.balance_moved) == (5, 0)
        assert ledger.ended_balance == 5
        # The three weeks after the end hold the final balance and move nothing.
        after_end = ledger.weeks[1:-1]
        assert [w.week_of for w in after_end] == [
            date(2026, 2, 23),
            date(2026, 2, 16),
            date(2026, 2, 9),
        ]
        assert [(w.balance_end, w.balance_moved) for w in after_end] == [(5, 0)] * 3


class TestLedgerAdjustments:
    def test_each_close_moves_by_its_weeks_difference_and_adjustments(self):
        # A payout on a Wednesday and a cap on a Sunday: the row-to-row proof
        # gains Σ applied, and the Sunday's closes with its own week, so the
        # week after moves by its own worked − expected alone.
        sunday = SECOND_TERM + timedelta(days=6)
        payout = _adjust(_monday(5) + timedelta(days=2), AdjustmentKind.DELTA, -4, "paid out")
        cap = _adjust(sunday, AdjustmentKind.CAP, 20)
        weeks = _ledger(adjustments=[payout, cap]).weeks
        by_monday = {w.week_of: w for w in weeks}
        assert [a.id for a in by_monday[_monday(5)].adjustments] == [payout.id]
        assert by_monday[_monday(5)].adjustments[0].note == "paid out"
        # Saturday's close, 30.8 − 4 + 30 − 33.6 = 23.2, capped to 20.
        assert [a.applied for a in by_monday[SECOND_TERM].adjustments] == [pytest.approx(-3.2)]
        assert by_monday[SECOND_TERM].balance_end == pytest.approx(20)
        assert by_monday[VACATION].balance_end == pytest.approx(20)
        pairs = [
            (a, b)
            for a, b in pairwise(weeks)
            if a.balance_end is not None and b.balance_end is not None
        ]
        assert len(pairs) == 7
        for week, before in pairs:
            applied = sum(a.applied for a in week.adjustments)
            assert week.contract_expected is not None
            assert week.balance_end - before.balance_end - applied == pytest.approx(
                week.worked - week.contract_expected, abs=0.01
            )

    def test_a_reset_this_week_is_applied_against_that_mornings_balance(self):
        # One week asked for, so no close is: the pass still runs through
        # today. Tuesday's reset meets Monday's close — last week's 27.2,
        # plus 6 worked, less 6.72 — and today's balance starts from 0.
        tuesday = MONDAY + timedelta(days=1)
        ledger = _ledger(adjustments=[_adjust(tuesday, AdjustmentKind.RESET, 0)], weeks=1)
        (adjustment,) = ledger.weeks[0].adjustments
        assert adjustment.applied == pytest.approx(-(27.2 + 6 - 6.72))
        assert ledger.totals is not None
        assert ledger.totals.balance == pytest.approx(6 + 3 - 2 * 6.72)

    def test_an_adjustment_before_the_contract_is_neither_counted_nor_shown(self):
        early = _adjust(FIRST_TERM - timedelta(days=3), AdjustmentKind.DELTA, 50)
        ledger = _ledger(adjustments=[early])
        assert all(w.adjustments == [] for w in ledger.weeks)
        assert ledger.totals is not None
        assert (ledger.totals.adjusted, ledger.totals.balance) == (0, pytest.approx(22.04))

    @pytest.mark.parametrize(
        "paid_on",
        [SECOND_TERM + timedelta(days=4), MONDAY],
        ids=["in the week it ended", "weeks later"],
    )
    def test_a_settlement_after_the_end_pays_out_the_final_balance(self, paid_on):
        # Ended on Wednesday 18 February at 28.64 (see TestLedgerEndedOn).
        # The payout counts though it is after the end; `ended_balance`
        # keeps the figure it settled, even from the end week itself, whose
        # Sunday close is already after it.
        ended = _contract(ended_on=SECOND_TERM + timedelta(days=2))
        payout = _adjust(paid_on, AdjustmentKind.DELTA, -28.64)
        ledger = _ledger(
            _day_job(ended),
            absences=[],
            adjustments=[payout],
            today=TODAY + timedelta(weeks=1),
            weeks=4,
        )
        assert ledger.ended_balance == pytest.approx(28.64)
        assert ledger.totals is not None
        assert (ledger.totals.adjusted, ledger.totals.balance) == (-28.64, 0)

    def test_ended_balance_waits_for_the_end(self):
        planned = _contract(ended_on=TODAY + timedelta(days=1))
        assert _ledger(_day_job(planned)).ended_balance is None
        assert _ledger().ended_balance is None

    def test_ended_balance_waits_for_the_day_after_the_last(self):
        # On the last day its hours still count and its 6.72 h is charged
        # only the next morning: the close is still moving, so there is no
        # final balance yet. The day after, it is that day's close.
        ended = _contract(ended_on=TODAY)
        assert _ledger(_day_job(ended)).ended_balance is None
        after = _ledger(_day_job(ended), today=TODAY + timedelta(days=1))
        assert after.totals is not None
        assert after.ended_balance == after.totals.balance

    @pytest.mark.parametrize(
        "last_term",
        [
            ContractTerm(effective_from=SECOND_TERM, schedule_type=ScheduleType.OBJECTIVE),
            ContractTerm(
                effective_from=SECOND_TERM, schedule_type=ScheduleType.CUSTOM, weekly_hours=0
            ),
        ],
        ids=["objective", "0 h"],
    )
    def test_no_ended_balance_when_the_last_term_owes_nothing(self, last_term):
        # Six weeks under the first term left a running figure, but the term
        # in force on the end day keeps no balance, so there is no final
        # one to settle.
        ended = _contract(
            _term(FIRST_TERM, 0.6), last_term, ended_on=SECOND_TERM + timedelta(days=2)
        )
        ledger = _ledger(_day_job(ended), absences=[], today=TODAY + timedelta(weeks=1), weeks=4)
        assert ledger.ended_balance is None


class TestLedgerUngoverned:
    def test_objective_term_has_the_personal_goal_and_no_balance(self):
        objective = Contract(
            terms=[ContractTerm(effective_from=FIRST_TERM, schedule_type=ScheduleType.OBJECTIVE)]
        )
        ledger = _ledger(_day_job(objective, weekly_goal=5), absences=[])
        assert ledger.since == FIRST_TERM
        assert ledger.totals is None
        assert all((w.contract_expected, w.balance_end) == (None, None) for w in ledger.weeks)
        assert all(w.effective_goal == 5 for w in ledger.weeks)
        assert ledger.weeks[0].worked == 15

    @pytest.mark.parametrize(
        "project",
        [
            Project(
                id="p1",
                name="Side",
                weekly_goal=5,
                goal_overrides=[GoalOverride(week_of=VACATION, weekly_goal=None)],
            ),
            Project(
                id="p1",
                name="Job, no contract yet",
                kind=ProjectKind.DAY_JOB,
                weekly_goal=5,
                goal_overrides=[GoalOverride(week_of=VACATION, weekly_goal=None)],
            ),
        ],
        ids=["side project", "day job without a contract"],
    )
    def test_without_a_contract_only_the_goal_and_the_hours_remain(self, project):
        ledger = _ledger(project, absences=[])
        assert (ledger.since, ledger.totals) == (None, None)
        assert all((w.contract_expected, w.balance_end) == (None, None) for w in ledger.weeks)
        current, overridden = ledger.weeks[:2]
        assert (current.effective_goal, current.effective_goal_overridden) == (5, False)
        assert (overridden.effective_goal, overridden.effective_goal_overridden) == (None, True)
        assert current.worked == 15
        assert all(w.notes == [] for w in ledger.weeks)


class TestLedgerNotes:
    def test_notes_are_the_weekdays_absences_and_holidays_of_their_week(self):
        monday, tuesday = SECOND_TERM, SECOND_TERM + timedelta(days=1)
        saturday, sunday = SECOND_TERM + timedelta(days=5), SECOND_TERM + timedelta(days=6)
        ledger = _ledger(
            holidays={monday: "Fasnacht", saturday: "A Saturday holiday"},
            absences=[
                Absence(project_id="p1", date=tuesday, type=AbsenceType.SICK, half_day=True),
                Absence(project_id="p1", date=sunday, type=AbsenceType.VACATION),
            ],
        )
        by_monday = {w.week_of: w for w in ledger.weeks}
        week = by_monday[SECOND_TERM]
        assert week.notes == [
            LedgerNote(date=monday, kind=LedgerNoteKind.HOLIDAY, name="Fasnacht"),
            LedgerNote(date=tuesday, kind=LedgerNoteKind.SICK, half_day=True),
        ]
        # A day off and a half day, off 33.6.
        assert week.contract_expected == pytest.approx(33.6 - 6.72 - 3.36)
        # The weekend's two changed nothing and are not noted; the neighbours
        # carry nothing of this week's.
        assert by_monday[SECOND_TERM + timedelta(weeks=1)].notes == []
        assert by_monday[SECOND_TERM - timedelta(weeks=1)].notes == []


class TestFirstWeek:
    def test_an_organisations_project_begins_with_the_members_assignment(self):
        """The organisation made it months before: those weeks are not the
        member's to have missed, unless they tracked time in one."""
        utc = ZoneInfo("UTC")
        assigned = datetime(2026, 2, 25, 9, tzinfo=UTC)  # a Wednesday
        project = Project(
            id=str(ObjectId.from_datetime(datetime(2025, 6, 2, tzinfo=UTC))),
            name="Theirs",
            organisation=ProjectOrganisation(id="o1", name="Acme", shared_from=assigned),
        )
        assert first_week(project, None, None, TODAY, utc) == VACATION
        logged = datetime(2026, 2, 18, 9, tzinfo=UTC)
        assert first_week(project, None, logged, TODAY, utc) == SECOND_TERM
