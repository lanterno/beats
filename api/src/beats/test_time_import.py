"""Reading other trackers' exports (domain/time_import.py): the three layouts, the dates
and clocks they are written with, and what a file leaves open."""

import tracemalloc
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from beats.domain.time_import import NotATimeExport, read_export, session_id

NOW = datetime(2026, 12, 27, 12, tzinfo=UTC)
ZURICH = ZoneInfo("Europe/Zurich")
CLOCKIFY = (
    '"Project","Client","Description","Task","User","Group","Email","Tags","Billable",'
    '"Start Date","Start Time","End Date","End Time","Duration (h)","Duration (decimal)",'
    '"Billable Rate (USD)","Billable Amount (USD)"\n'
)
HARVEST = (
    "Date,Client,Project,Project Code,Task,Notes,Hours,Billable?,Invoiced?,First Name,Last Name,"
    "Employee?\n"
)
TOGGL = (
    "User,Email,Client,Project,Task,Description,Billable,Start date,Start time,End date,"
    "End time,Duration,Tags\n"
)


def read(text: str, **said):
    return read_export(text.encode(), now=NOW, tz=ZURICH, **said)


def clockify(*rows: tuple[str, str, str, str]) -> str:
    return CLOCKIFY + "".join(
        f'"Site","Acme","Home page","Design","Ana","","a@x.test","web, urgent","Yes",'
        f'"{a}","{b}","{c}","{d}","01:30:00","1.50","50.00","75.00"\n'
        for a, b, c, d in rows
    )


class TestTheLayouts:
    @pytest.mark.parametrize("delimiter", [";", "\t"])
    def test_blank_lines_before_the_heading(self, delimiter):
        text = "\r\n  \rDate;Project;Hours\r2026-03-15;Web;2,0\r"
        (entry,) = read(text.replace(";", delimiter)).entries
        assert entry.length == timedelta(hours=2)

    def test_the_numbers_set_the_order_of_dotted_dates(self):
        text = "Date,Project,Hours\n03.04.2026,Web,1\n03.15.2026,Web,2\n"
        assert [e.begins.day for e in read(text).entries] == [4, 15]
        (entry,) = read("Date,Project,Hours\n03.04.2026,Web,1\n").entries
        assert entry.begins.day == 3
        with pytest.raises(NotATimeExport, match="more than one way"):
            read(text + "16.03.2026,Web,1\n")

    @pytest.mark.parametrize("duration", ["01:60", "01:59:60", "8784:00:01", "99999:00:00"])
    def test_invalid_clock_durations_are_left_out(self, duration):
        text = f"Date,Project,Hours\n2010-01-01,Web,{duration}\n2012-01-01,Web,8784:00\n"
        export = read(text)
        assert export.left_out == 1
        assert [e.length for e in export.entries] == [timedelta(days=366)]

    def test_clockify(self):
        (entry,) = read(
            clockify(("12/25/2026", "11:30:00 AM", "12/25/2026", "01:00:00 PM"))
        ).entries
        assert (entry.project.client, entry.project.project) == ("Acme", "Site")
        assert entry.begins == datetime(2026, 12, 25, 11, 30)
        assert entry.length == timedelta(hours=1, minutes=30)
        assert entry.note == "Home page"
        assert entry.tags == ("Design", "web", "urgent")
        assert entry.billable

    def test_toggl_over_midnight(self):
        row = "Ana,a@x.test,,Site,,,No,2026-12-24,22:30:00,2026-12-25,01:00:00,02:30:00,\n"
        (entry,) = read(TOGGL + row).entries
        assert entry.length == timedelta(hours=2.5)
        assert not entry.billable
        assert entry.note is None

    def test_harvest_has_no_times_so_a_day_runs_on_from_nine(self):
        rows = [
            "2026-12-21,Acme,Site,,Design,One,1.5,Yes,No,Ana,B,Yes\n",
            '2026-12-21,Acme,Site,,Design,Two,"2,25",Yes,No,Ana,B,Yes\n',
            "2026-12-22,Acme,Site,,Design,,20,Yes,No,Ana,B,Yes\n",
        ]
        export = read(HARVEST + "".join(rows))
        assert export.without_times == 3
        assert [(e.begins.day, e.begins.hour, e.begins.minute) for e in export.entries] == [
            (21, 9, 0),
            (21, 10, 30),
            # Earlier, so that it ends on its day.
            (22, 4, 0),
        ]
        assert export.entries[1].length == timedelta(hours=2, minutes=15)

    def test_todays_made_up_times_are_over(self):
        # It is one in Zurich. From nine, five hours would end in the future and be left out.
        rows = [f"2026-12-27,Acme,Site,,,,{hours},Yes,No,Ana,B,Yes\n" for hours in (3, 2)]
        export = read(HARVEST + "".join(rows))
        assert [e.begins.hour for e in export.entries] == [8, 11]
        assert export.left_out == 0

    def test_a_row_without_a_start_is_placed_and_an_unreadable_one_left_out(self):
        rows = [
            "Ana,,,Site,,,No,2026-12-21,,,,02:00:00,\n",
            "Ana,,,Site,,,No,2026-12-21,morning,,,02:00:00,\n",
            "Ana,,,Site,,,No,2026-12-21,14:00:00,2026-12-21,15:00:00,01:00:00,\n",
        ]
        export = read(TOGGL + "".join(rows))
        assert [e.begins.hour for e in export.entries] == [9, 14]
        assert (export.without_times, export.left_out) == (1, 1)

    @pytest.mark.parametrize("said", ["No", "false", "Non-billable"])
    def test_every_way_to_say_not_billable(self, said):
        row = f"Ana,,,Site,,,{said},2026-12-21,14:00:00,2026-12-21,15:00:00,01:00:00,\n"
        assert not read(TOGGL + row).entries[0].billable

    def test_another_ones_with_semicolons_and_no_seconds(self):
        text = "Datum;Date;Project;Start time;End time\nx;24.12.2026;Büro;9:05;10:00\n"
        (entry,) = read_export(text.encode("cp1252"), now=NOW, tz=ZURICH).entries
        assert (entry.project.project, entry.begins) == ("Büro", datetime(2026, 12, 24, 9, 5))

    @pytest.mark.parametrize("text", ["", "a,b\n1,2\n", "Date,Project\n2026-01-01,x\n", "{}"])
    def test_what_is_no_time_report_is_refused(self, text):
        with pytest.raises(NotATimeExport):
            read(text)


class TestWhatHasToBeAsked:
    def test_a_date_that_reads_two_ways(self):
        text = clockify(("03/04/2026", "09:00", "03/04/2026", "10:00"))
        asked = read(text)
        assert (asked.unclear_date, asked.entries) == ("03/04/2026", [])
        assert read(text, day_first=True).entries[0].begins.month == 4
        assert read(text, day_first=False).entries[0].begins.month == 3

    def test_not_where_another_date_says_it(self):
        text = clockify(
            ("03/04/2026", "09:00", "03/04/2026", "10:00"),
            ("13/04/2026", "09:00", "13/04/2026", "10:00"),
        )
        # And what was said for some other file does not count against it.
        assert {e.begins.month for e in read(text, day_first=False).entries} == {4}

    def test_the_ends_date_counts_too(self):
        # A night in April, or a month and a night.
        night = clockify(("03/03/2026", "23:00", "04/03/2026", "00:30"))
        assert read(night).unclear_date == "04/03/2026"

    def test_two_people_of_one_name_are_told_apart(self):
        rows = [
            f"Ana,{address},,Site,,,No,2026-12-21,09:00,2026-12-21,{end}:00,,\n"
            for address, end in (("a@x.test", 10), ("a@x.test", 11), ("b@x.test", 12))
        ]
        text = TOGGL + "".join(rows)
        assert read(text).people == [("Ana (a@x.test)", 2), ("Ana (b@x.test)", 1)]
        (hers,) = read(text, person="Ana (b@x.test)").entries
        assert hers.length == timedelta(hours=3)

    @pytest.mark.parametrize("heading", ["Member", "Employee", "Person", "Email"])
    def test_whose_under_another_heading(self, heading):
        text = f"Date,Project,Hours,{heading}\n2026-12-21,Site,1,Ana\n2026-12-21,Site,1,Bo\n"
        assert len(read(text).people) == 2

    def test_whose_rows_of_a_teams(self):
        rows = [
            "2026-12-21,Acme,Site,,,,1,Yes,No,Ana,B,Yes\n",
            "2026-12-21,Acme,Site,,,,2,Yes,No,Bo,C,Yes\n",
            "2026-12-22,Acme,Site,,,,3,Yes,No,Bo,C,Yes\n",
        ]
        asked = read(HARVEST + "".join(rows))
        assert asked.people == [("Bo C", 2), ("Ana B", 1)]
        assert asked.entries == []
        ana = read(HARVEST + "".join(rows), person="Ana B")
        assert [e.length for e in ana.entries] == [timedelta(hours=1)]
        assert ana.left_out == 0
        # Nobody's is not hers, and is said.
        nobodys = "2026-12-22,Acme,Site,,,,3,Yes,No,,,Yes\n"
        assert read(HARVEST + "".join(rows) + nobodys, person="Ana B").left_out == 1


def test_what_is_no_session_is_left_out_and_counted():
    text = clockify(
        ("2026-12-21", "09:00", "2026-12-21", "10:00"),
        ("2026-12-28", "09:00", "2026-12-28", "10:00"),
        ("someday", "09:00", "2026-12-21", "10:00"),
        ("2026-02-30", "09:00", "2026-02-30", "10:00"),
        # What a tracker may write for no date.
        ("0001-01-01", "09:00", "0001-01-01", "10:00"),
        ("9999-12-31", "09:00", "9999-12-31", "10:00"),
    )
    running = TOGGL + "Ana,,,Site,,,No,2026-12-24,22:30:00,,,,\n"
    assert (len(read(text).entries), read(text).left_out) == (1, 5)
    assert (read(running).entries, read(running).left_out) == ([], 1)


def test_a_night_with_a_clock_change_keeps_its_length():
    row = "Ana,,,Site,,,No,2026-03-28,23:00:00,2026-03-29,04:00:00,04:00:00,\n"
    (entry,) = read(TOGGL + row).entries
    start, end = entry.instants(ZURICH)
    assert start == datetime(2026, 3, 28, 22, tzinfo=UTC)
    assert end - start == timedelta(hours=4)


def test_the_hour_a_clock_shows_twice_is_the_one_the_file_counted():
    row = "Ana,,,Site,,,No,2026-10-25,01:30:00,2026-10-25,02:30:00,{},\n"
    for written, hours in (("01:00:00", 1), ("02:00:00", 2)):
        (entry,) = read(TOGGL + row.format(written)).entries
        assert entry.length == timedelta(hours=hours)


@pytest.mark.parametrize("text", ["a\n" * 300_000, "ab," * 300_000, 'x,"' + "a\n" * 300_000])
def test_a_large_file_that_is_no_report_is_not_read_whole(text):
    """20 MB of line ends as lists took a gigabyte."""
    raw = text.encode()
    tracemalloc.start()
    with pytest.raises(NotATimeExport):
        read_export(raw, now=NOW, tz=ZURICH)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert peak < 20 * len(raw)


def test_an_entry_that_starts_in_the_second_of_the_two_hours_is_placed_there():
    row = "Ana,,,Site,,,No,2026-10-25,02:15:00,2026-10-25,04:00:00,{},\n"
    for written, first in (("01:45:00", 1), ("02:45:00", 0)):
        (entry,) = read(TOGGL + row.format(written)).entries
        start, end = entry.instants(ZURICH)
        assert (start.hour, end) == (first, datetime(2026, 10, 25, 3, tzinfo=UTC))


def test_an_untimed_entry_keeps_its_id_beside_a_new_one_of_another_task():
    old = "2026-12-01,Acme,Site,,Design,x,1,Yes,No,Ana,B,Yes\n"
    new = "2026-12-01,Acme,Site,,Admin,y,1,No,No,Ana,B,Yes\n"
    (before,) = read(HARVEST + old).entries
    first, second = read(HARVEST + new + old).entries
    assert session_id("me", second) == session_id("me", before) != session_id("me", first)


def test_two_alike_are_two_and_each_keeps_its_id_in_a_longer_file():
    row = "2026-12-21,Acme,Site,,Design,x,1,Yes,No,Ana,B,Yes\n"
    earlier = "2026-12-01,Acme,Site,,Design,x,1,Yes,No,Ana,B,Yes\n"
    ids = [session_id("me", e) for e in read(HARVEST + row * 2).entries]
    longer = [session_id("me", e) for e in read(HARVEST + earlier + row * 2).entries]
    assert len(set(ids)) == 2
    assert set(ids) < set(longer)
    assert session_id("you", read(HARVEST + row).entries[0]) not in ids
