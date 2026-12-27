# Hours from another time tracker

Somebody who changes tracker has years of hours in the old one. Settings → Data & API →
*Coming from another tracker* takes the CSV file it exports, shows what is in it, and
brings the sessions along. What a person is told is in
[site/docs/switching.md](../site/docs/switching.md); this file has why it is as it is.

## Decisions

1. **A file, not a connection.** Clockify, Harvest and Toggl Track each have an API, which
   would need a key to somebody's whole account there for something done once. The file is
   what the person already has, and it works for a tracker nobody thought of.
2. **Read by its columns, not by its maker** (`domain/time_import.py`). The three name
   their columns differently and mean the same, so there is one table of names and no
   format to choose. A date, a project, and the hours or a start and an end are needed; the
   rest is taken where it is there. The names are English: a report exported in another
   language is refused with a sentence that says what to do.
3. **Asked only what the file can't say.** Whose rows, when a column names more than one
   person: a colleague's hours are not written, and two of one name are told apart by
   their address. A file with no such column is taken for the person's own, which the
   privacy policy and the help page say. Whether 03/04 is in April, when no date in the file
   settles it: guessing would put a year's hours on wrong days without a word.
4. **Nothing is written before it was shown, and the file is kept nowhere.** So it is sent
   to `/preview`, again after each answer, and with the choices.
5. **Each project's place is a choice, with a first guess.** A project of the same name, or
   the one an earlier import made, is offered first; else work for a client is freelance
   and the rest a side project. One of the same name that is billed to somebody else, or
   was made for another client's, is not offered, nor is any where two clients in the file
   have a project of that name, and the new one is then called by both
   names, *Finch: Blog*. What an earlier import made goes on where it is, or is left
   out. Never an organisation's project: its record is not a file's to fill
   ([organisations.md](organisations.md)). An imported project that was connected to an
   organisation since keeps its id there, so what comes after makes a new one under the
   next id (`project_id`), and what is in the organisation's is not brought in again.
6. **Safe to repeat.** A session's id is worked out from the account and the entry
   (`session_id`): its client, project, start and length, where it has no start its task,
   and a number where two are the same. So a file read twice, or two whose days overlap, leave one session, and an import
   that broke off is finished by the next, its billing included: a project it made and didn't bill is
   offered to be billed again. A project whose sessions are all here is not made anew,
   wherever they are by now. The client and the
   project are in it as the file names them, so renaming one over there makes its entries
   new, and the earlier copies stay. The note is not in it, so one corrected here is
   not brought in again; an entry whose time or project was changed over there is. A project
   it made and never billed is offered to be billed even when every session in the file is here.
7. **Times made up are said to be.** Entries with hours and no time of day, as all of
   Harvest's, are put one after another from nine, or earlier where they would run past
   midnight, or today past now. The days and the hours are right, which is what every balance and every
   bill counts; the page says of how many the times are not. Where
   there are both and they differ by whole hours, the written length is right: a break the
   tracker took off, or an hour that a clock shows twice, whose second is then meant where
   that fits.
8. **The clock is the browser's.** No export names its timezone, so its times are read in
   the `tz` that is sent, and the page names it.
9. **The task becomes a tag**, since it says what kind of work it was.
10. **Billing only when a currency is chosen, and from the 1st of this month.** Months
    before were invoiced from the old tracker, and appearing here as unbilled hours would
    be wrong. Each new freelance project is then billed to its client, who is found by name,
    an archived one brought back, or made. A row marked not billable is marked so here
    on any freelance project, billed yet or not, so that it stays so once a client is set. A
    project whose rows are all marked so comes in as not billable. A file with no billable row
    at all says nothing by it: many people never set the mark. The file's rates are
    not taken along: they stand on each row, after whatever rounding the report had, and
    the person sets theirs once.

## The routes

| Route | What it does |
|---|---|
| `POST /api/time-import/preview?tz=` | `file` and `reading` (`{person, day_first}`, JSON in a form field). What is in it: the people, a date that reads two ways, the sessions, hours and days, how many are here already or can't be taken, and each project with the one of the account it matches. While a question is open the rest is empty |
| `POST /api/time-import?tz=` | `file` and `choices` (the same, and `projects`: a place for each project's `key`, and `currency`). Writes it, and answers how many sessions, projects and clients |

`NOT_A_TIME_EXPORT` (422) says why a file can't be read. A file has at most 20 MB and
50,000 entries in 1,000 projects, and is read a row at a time, so that one which is no
report is refused before it takes the memory of a server. An import counts with the backups
among the account's imports an hour, and the switch that pauses them stops the preview too
([account-controls.md](account-controls.md)); its size is logged
as a backup's is, and nothing that is in it.

A row is left out, and counted, when it has no length, is still running, ends in the
future, is a break, names nobody in a file that names people, or has a date or time that
can't be read.
