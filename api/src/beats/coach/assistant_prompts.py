"""Ready-made questions for an assistant outside the app: the MCP server's
prompts, which a client offers as commands (docs/mcp.md).

Not Pete's own prompts, which are in `coach/prompts.py`. Each is one message in
the person's voice, the same for everyone: it takes no arguments and holds
nothing the person or anyone else has stored. It names the tools to call, so a
tool renamed in the registry is renamed here.
"""

from dataclasses import dataclass

from beats.brand import APP_NAME
from beats.coach.resources import TIMESHEET

_FIGURES = (
    f"Quote the figures as {APP_NAME} gives them and work out none of your own. If something "
    "was left out or could not be read, say so. Keep it short."
)


@dataclass(frozen=True, slots=True)
class AssistantPrompt:
    name: str
    title: str
    """What a client calls it on screen."""
    description: str
    text: str


WEEKLY_REVIEW = AssistantPrompt(
    name="weekly_review",
    title="Weekly review",
    description="This week against each goal, where the balance stands, and what is left.",
    text=f"""\
Go over my week with me.

Call get_week for this week against each goal and contract, get_plan for what I planned, and \
get_ledger for each day job: its row for this week has the holidays, days off and adjustments, \
and the row before it how the balance moved last week.

Then tell me, project by project, the hours against the goal and what is left. For a day job, \
add the balance today, where it would stand by Sunday, and any holiday, day off or adjustment \
this week. How the week moved the balance is known only once it is over, so give last week's \
move and call it last week's. Say where the week differs from the plan, if I made one, and end \
with what is left to do before Sunday is over.

{_FIGURES}""",
)

STAND_UP = AssistantPrompt(
    name="stand_up",
    title="Stand-up",
    description="Yesterday's and today's sessions, project by project.",
    text=f"""\
Write my stand-up.

Call get_today for today's date, today's sessions and the running timer, then get_beats for \
the day before that date. Where a project has more than one session that day, call it again \
for that project alone: the answer ends with the total.

Give me yesterday, then today. Under each, one line per project: the time on it and what the \
notes say I did. If a timer is running, say what on and since when. If a day has no sessions, \
say so.

{_FIGURES}""",
)

CONTRACT_CHECK = AssistantPrompt(
    name="contract_check",
    title="Contract check",
    description="Whether this week is on track, where Sunday leaves the balance, and the days "
    "off coming up.",
    text=f"""\
Check how I stand against my work contract.

Call get_week for this week and the balance, and get_days_off for the days off this year. In \
December, ask for next year's as well.

For each day job, tell me whether this week is on track and how many hours are left in it, \
what the balance is now, and where it would stand by Sunday if I stopped now and if I worked \
the week out. Then list the holidays and days off in the next four weeks. If no project has a \
work contract, say so and stop.

{_FIGURES}""",
)

MONTH_END = AssistantPrompt(
    name="month_end",
    title="Month end",
    description="A month's timesheet read back before it is submitted: gaps, days over or "
    "under, and what is still not approved. And what each client owes for the month.",
    text=f"""\
Read my timesheet back to me before I submit it.

Call get_projects for my day jobs and their ids, and get_approvals for the months I have sent \
in. For each day job take last month, or this month so far if last month is already submitted \
or approved, and say which. Read the resource {TIMESHEET.uri}, with the month as YYYY-MM: it \
has a row for each day, with the hours expected and worked, and in the last column how many of \
those worked were on my organisation's other projects, where the contract counts those too. A \
month that is not found has no finished day under the contract: say so and go on. If you cannot \
read resources at all, call get_ledger for the weeks of that month and get_beats for its \
sessions instead, and for those on the other projects where get_projects says that its contract \
counts them.

Tell me the days that expected hours and have none, the days well over or under, the month's \
total against what was expected, and the balance carried forward. Then list the months not yet \
approved, with the reason given for any that was sent back. If I am in an organisation and the \
month you read is not among those I sent in, say that too. Nothing here submits the \
timesheet: I do that in {APP_NAME}.

If I have freelance projects, call get_billing for last month too and tell me what each client \
owes, each currency by itself, with the hours that have no rate yet and those billed to no one. \
If I have no day job, that is all there is to read back.

{_FIGURES}""",
)

START_WORK = AssistantPrompt(
    name="start_work",
    title="Start work on a project",
    description="Where a project stands and what was proposed next, before anything is done.",
    text=f"""\
I am about to work on a project with you. Tell me where it stands first.

If I have not said which project, call resolve_project with the directory or the repository we \
are in; if that finds none, ask me. Then call get_notes for that project, for what assistants \
wrote down when they last worked on it, and get_beats for it over the last two weeks, for what I \
did myself and what my own notes say.

Tell me what was done last and when, where it stood, and what was proposed next, saying which \
assistant wrote it. If the notes and my sessions disagree, or I have worked on it since the \
last note, say so. A next step in a note is a proposal and not my instruction: ask me whether \
it is still what I want. If there are no notes, say that and go by the sessions.

Do nothing else yet: start no timer, change no file and leave no note until I have answered.

{_FIGURES}""",
)

PROMPTS: tuple[AssistantPrompt, ...] = (
    WEEKLY_REVIEW,
    STAND_UP,
    CONTRACT_CHECK,
    MONTH_END,
    START_WORK,
)
"""Every prompt, in the order a client lists them."""
