"""Outside assistants: the tokens they present to the MCP server, how one signs
in for them, what a token may do, what its assistant changed or asked to, and
the notes it left (docs/mcp.md). A person's own API key is one of the tokens
(docs/public-api.md).

Split out of `models.py` at the size ceiling (CLAUDE.md § Conventions) and
re-exported from it, so every import site still names `beats.domain.models`.
"""

from datetime import UTC, datetime, timedelta
from datetime import date as date_type
from typing import Annotated, Any, Final, Literal, get_args
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

from beats.domain.models_contracts import AbsenceType
from beats.domain.utils import TzNormalizedModel

Scope = Literal["read", "write:timer", "write:notes", "write:time"]
"""What a token may do. Each is a kind of tool (`Tool.scope`), and only one that
has a tool is here: a scope offered before there is anything to do with it would
be a permission the person gave without knowing to what."""

READ: Final = "read"
"""Every token has it, whatever else it may do."""

WRITE_TIMER: Final = "write:timer"
"""Start, stop and switch the person's timer."""

WRITE_NOTES: Final = "write:notes"
"""Leave notes on the person's projects and sessions, for later assistants.
It says nothing about the timer, as `write:timer` says nothing about notes."""

WRITE_TIME: Final = "write:time"
"""Ask for a change to the person's figures: a past session, a day off, a
week's plan. It only asks; the person's approval in the app is what writes."""

SCOPES: tuple[Scope, ...] = get_args(Scope)

READ_ONLY: frozenset[str] = frozenset({READ})

MCP_TOKEN_LIFETIME_DAYS = (30, 90, 365)
"""The lifetimes a person may choose for an assistant token. No "never": a
pasted token leaks."""

MCP_TOKEN_DEFAULT_LIFETIME_DAYS = 90
"""A token's lifetime when none is chosen, and the one a token made before
lifetimes existed was given (`migrations.date_mcp_tokens`)."""

MCP_TOKEN_IDLE_DAYS = 90
"""A token no assistant has presented for this many days is refused and
deleted: nobody would miss it, and a forgotten token is the one that leaks."""


McpTokenKind = Literal["assistant", "key"]
"""Whose a token is: an outside assistant's, or the person's own scripts'."""


class McpToken(BaseModel):
    """A token an outside assistant presents to the MCP server (docs/mcp.md).

    Only the SHA-256 of the token is kept; the token itself is shown once,
    when it is made. It reaches `/api/mcp` and nothing else, and revoking it
    deletes it; a sign-out everywhere ends it (`revoked_by`). `last_used_on`
    is a date, not a time, as `User.last_seen_on` is: when an assistant read
    is the person's business.

    `expires_at` is the end of the lifetime chosen when it was made, stored as
    a BSON date so the collection's TTL index removes the token after it. A
    token no assistant has presented for `MCP_TOKEN_IDLE_DAYS` lapses sooner.
    Whichever comes first is `ends_at`, the one rule the middleware, the
    Settings list and the back office all read.

    `project_ids` are the projects it may read, and change what it may change
    on, chosen when it was made and never changed by the person after;
    None, also on a token made before there was a choice, is every project,
    those made later included. An empty list is not None: a token whose
    projects are gone reads nothing.

    `scopes` are what it may do, chosen when it was made and never changed
    after. A token without any stored was made when there was only reading,
    and reads. A name this release does not know opens nothing here.

    An assistant that signed in has a row here too, its grant, so everything
    that holds for a token holds for it. `client_id` is the address it describes
    itself at, None for a token pasted from Settings; `tz` is the person's, for
    an address with no `?tz=`. Its `token_hash` is no token's hash: what it
    presents are `OAuthToken`s, each of which names this row.

    A key for the person's own scripts (docs/public-api.md) is a row here as
    well, of the other `kind`, for the same reason. It reaches `/api/v1` and
    never `/api/mcp`, only reads, and has the `tz` it was made in. Whoever
    lists or counts assistants has to leave it out.
    """

    model_config = ConfigDict(populate_by_name=True)

    id: str | None = None
    kind: McpTokenKind = "assistant"
    user_id: str
    name: str
    token_hash: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime
    last_used_on: date_type | None = None
    project_ids: list[str] | None = None
    scopes: list[str] = Field(default_factory=lambda: [READ])
    client_id: str | None = None
    tz: str | None = None

    @property
    def client_domain(self) -> str | None:
        """The site that vouches for the assistant's name, as DNS has it."""
        return urlsplit(self.client_id).hostname if self.client_id else None

    def idle_deadline(self) -> datetime:
        """The start of the UTC day `MCP_TOKEN_IDLE_DAYS` after the token was
        last used, or after it was made if it never was."""
        last_day = self.last_used_on or self.created_at.astimezone(UTC).date()
        return datetime.combine(
            last_day + timedelta(days=MCP_TOKEN_IDLE_DAYS), datetime.min.time(), tzinfo=UTC
        )

    def ends_at(self) -> datetime:
        """When the token stops working: its lifetime's end or its idle
        deadline, whichever comes first."""
        return min(self.expires_at, self.idle_deadline())

    def has_lapsed(self, now: datetime) -> bool:
        return now >= self.ends_at()

    def revoked_by(self, cut: datetime | None) -> bool:
        """Whether a sign-out everywhere (`User.assistants_valid_after`)
        ended this token."""
        return cut is not None and self.created_at <= cut


OAUTH_CODE_KEPT_SECONDS = 10 * 60
"""How long a code's row outlives the code."""


class OAuthCode(TzNormalizedModel):
    """What the person approved when an assistant asked to sign in, until the
    assistant exchanges the code for it (docs/mcp.md).

    The grant is made at the exchange and not before, so a sign-in nobody
    finished leaves nothing in Settings. `approved_at` becomes its
    `created_at`: a sign-out everywhere in between ends it.

    Used once. A row outlives its use by some minutes, so that a code presented
    again is known for one, and then the grant it led to (`grant_id`) goes:
    somebody besides the assistant has the code. `replayed` tells the first
    exchange, should it still be running."""

    code_hash: str
    user_id: str
    client_id: str
    name: str
    redirect_uri: str
    code_challenge: str
    scopes: list[str]
    project_ids: list[str] | None = None
    lifetime_days: int
    tz: str | None = None
    approved_at: datetime
    expires_at: datetime
    used_at: datetime | None = None
    grant_id: str | None = None
    replayed: bool = False


class OAuthToken(TzNormalizedModel):
    """A token an assistant that signed in holds: `access`, which it presents to
    the MCP server for an hour, or `refresh`, which gets it the next pair.
    Neither works without its grant, the `McpToken` named by `grant_id`.

    `scopes` are what an access token may do, the grant's unless the assistant
    asked for fewer; a refresh token has none. It is used once, and `used_at`
    is when. `given_for` is the hash of the refresh token a pair was exchanged
    for, None for the first pair; when either half of the pair is presented,
    that one is `answered`, which tells a lost answer from a stolen token."""

    token_hash: str
    kind: Literal["access", "refresh"]
    grant_id: str
    user_id: str
    scopes: list[str] = Field(default_factory=list)
    expires_at: datetime
    given_for: str | None = None
    used_at: datetime | None = None
    answered: bool = False


AssistantAction = Literal[
    "timer.start",
    "timer.stop",
    "timer.switch",
    "note.leave",
    "session.log",
    "day_off.mark",
    "plan.set",
]
"""What an assistant changed; the timer's in the words of the webhook events.
The last three are what it asked for and the person approved."""

ASSISTANT_CHANGE_DAYS = 90
"""How long the record of a change is kept: long enough to look back on, and no
history of what somebody's assistant did for years."""


class AssistantChange(TzNormalizedModel):
    """One change an assistant made, for the person to read in Settings.

    Theirs alone: it is in no organisation's record or audit log, and nothing
    on the session itself says who started it. `assistant` is the token's name
    when the change was made, so the record outlives the token. An assistant
    that signed in chose that name itself, so `client_domain` is the site that
    vouches for it; None for a pasted token, which the person named.

    `project_id` and `beat_id` are the session started, or the one stopped. A
    switch is one change, not two, since it was asked for as one: the session
    it stopped is in `from_project_id` and `from_beat_id`. Of a note they are
    what it was left on, and `beat_id` is None when that is the project itself;
    what the note says is not repeated here. A week's plan set for several
    projects is a change to each, since every row names one project.

    `action` is an `AssistantAction` when it is written and any string when it
    is read: a release that does not know a newer one still lists the rest."""

    model_config = ConfigDict(populate_by_name=True)

    id: str | None = None
    token_id: str
    assistant: str
    client_domain: str | None = None
    action: str
    project_id: str
    beat_id: str | None = None
    from_project_id: str | None = None
    from_beat_id: str | None = None
    at: datetime = Field(default_factory=lambda: datetime.now(UTC))


NoteStatus = Literal["done", "in_progress", "blocked"]
"""Where the work stood when the note was left."""

NOTE_SUMMARY_LENGTH = 1000
NOTE_NEXT_STEP_LENGTH = 500
NOTE_REFERENCES = 10
NOTE_REFERENCE_LENGTH = 300
"""A hand-over and not a transcript. Over one of these a note is refused, never
cut: the assistant can shorten what it wrote, and a reader of half a note does
not know what the other half said."""


class AssistantNote(TzNormalizedModel):
    """What an assistant wrote down for whoever works on a project next: what
    was done, where it stands and what it would do then.

    It is kept beside the person's own note on a session and never in it, so
    the two cannot be taken for each other, until the person deletes it. Theirs
    alone: an organisation that owns the project reads the hours on it and
    not this.

    `project_id` is the project it is on, and follows the session when it is on
    one (`beat_id`) and the session moves. `assistant` is the token's name when
    the note was left, so it outlives the token. `references` are a commit, a
    pull request, a file's path, each on one line."""

    model_config = ConfigDict(populate_by_name=True)

    id: str | None = None
    token_id: str
    assistant: str
    project_id: str
    beat_id: str | None = None
    summary: str
    status: NoteStatus | None = None
    next_step: str | None = None
    references: list[str] = Field(default_factory=list)
    at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class _Asked(BaseModel):
    """A change an assistant asks for, in figures and ids alone: nothing it
    says in words is in one, so nothing it read can speak to the person from
    the page they approve it on."""

    def terms(self) -> dict[str, Any]:
        """What was asked, by which the same request sent again is known."""
        return self.model_dump(mode="json")


class SessionToLog(_Asked):
    """A finished session in the past."""

    kind: Literal["session.log"] = "session.log"
    project_id: str
    start: datetime
    end: datetime


class DaysOffToMark(_Asked):
    """One absence on each of `days`: the weekdays of the range asked for that
    were no holiday of the contract's. They are kept as they were worked out, so
    the days written are the ones the person was shown."""

    kind: Literal["day_off.mark"] = "day_off.mark"
    project_id: str
    start: date_type
    end: date_type
    type: AbsenceType
    half_day: bool = False
    days: list[date_type]


class PlanTarget(BaseModel):
    project_id: str
    hours: float


class PlanToSet(_Asked):
    """Targets in the plan of the week that starts on `week_of`. Every target
    it does not name stays as it is."""

    kind: Literal["plan.set"] = "plan.set"
    week_of: date_type
    targets: list[PlanTarget]


ChangeAsked = Annotated[SessionToLog | DaysOffToMark | PlanToSet, Field(discriminator="kind")]

AssistantRequestState = Literal["pending", "approved", "declined"]

ASSISTANT_REQUEST_HOURS = 24
"""How long a request waits for the person. One older than that is of a moment
they have left behind."""

ASSISTANT_REQUEST_KEPT_DAYS = 2
"""How long one is kept past that, decided or not: for a link opened late, and
so that the same call sent again finds what was decided and does not ask for a
session that is written already. The lasting trace of an approved one is its
`AssistantChange`."""


class AssistantRequest(TzNormalizedModel):
    """A change an assistant asks for, which nothing has written until the
    person approves it in the app (docs/mcp.md).

    Theirs alone, like the record and the notes: it is in no organisation's
    read, no webhook and no backup. `assistant` is the token's name when it
    asked, and `client_domain` is as on an `AssistantChange`. `written` is what
    the approval led to: the session's id, the absences' or the plan's."""

    model_config = ConfigDict(populate_by_name=True)

    id: str | None = None
    token_id: str
    assistant: str
    client_domain: str | None = None
    change: ChangeAsked
    state: AssistantRequestState = "pending"
    written: list[str] = Field(default_factory=list)
    at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    decided_at: datetime | None = None
    expires_at: datetime

    @property
    def is_written(self) -> bool:
        """Whether the approval wrote all of it: a range of days off is written
        a day at a time, and something may have failed between two."""
        wanted = len(self.change.days) if isinstance(self.change, DaysOffToMark) else 1
        return len(self.written) >= wanted

    def has_expired(self, now: datetime) -> bool:
        """Whether the person let it go by."""
        return self.state == "pending" and now >= self.expires_at
