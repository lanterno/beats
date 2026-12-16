"""The authenticator app, for the routes: a sign-in past its first step, what each
refusal says, and the app turned off or kept once a way in signed for it.

No refusal of a code is a 401, 403, 404 or 429, for the reason in `email_codes.py`.
"""

from collections.abc import Callable, Generator
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, status
from pydantic import BaseModel

from beats.api.notices import Notices, NoticesDep
from beats.api.routers.auth import _session_manager, suspended
from beats.api.ways_in import WayInActResponse, WaysInDep, carry_out, removal_refusals
from beats.auth import account_access
from beats.auth.email_codes import MailsOfTheDay
from beats.auth.sealed import Sealer, Unreadable
from beats.auth.second_factor import (
    AppOff,
    AppOn,
    CodeNotRight,
    KeptOn,
    NoneForNow,
    SecondFactor,
    SetupExpired,
    SignInExpired,
    TriesSpent,
)
from beats.domain.mails import AccountNews, second_factor_going
from beats.domain.models import WayInAct
from beats.domain.second_factor import AuthenticatorApp, WaitingSignIn, goes_off_at
from beats.domain.ways_in import AccountWays, NotForThisOne, WayIn
from beats.infrastructure.database import Database
from beats.infrastructure.email_codes import MongoEmailCodes
from beats.infrastructure.second_factors import MongoSecondFactors
from beats.settings import settings


def get_second_factor(ways: WaysInDep, notices: NoticesDep) -> SecondFactor:
    async def tell(user_id: str, news: AccountNews) -> None:
        if notices:
            await notices.tell(user_id, news)

    db = Database.get_db()
    return SecondFactor(
        MongoSecondFactors(db),
        ways,
        MailsOfTheDay(MongoEmailCodes(db), settings.jwt_secret),
        Sealer(settings.second_factor_keys),
        tell,
    )


SecondFactorDep = Annotated[SecondFactor, Depends(get_second_factor)]


class SecondStep(BaseModel):
    """What a sign-in still needs: a code from the authenticator app."""

    # Goes back with the code.
    ticket: str
    # Whether the way in they came by turns the app off at once, for somebody who
    # didn't set it up. With any other it goes in seven days.
    goes_now: bool


async def signed_in(
    second_factor: SecondFactor,
    ways: AccountWays,
    user_id: str,
    came_by: Callable[[WayIn], bool],
    can_second_factor: bool,
) -> tuple[str | None, SecondStep | None]:
    """The session of somebody who signed in with anything but a passkey, or the step
    that is left where the authenticator app is on. Every such door ends here, so that
    none goes round the app."""
    app = await second_factor.of(user_id)
    if app is None:
        return _session_manager.create_session_token(user_id), None
    if not can_second_factor:
        raise second_factor_required(
            "This account asks for a code from your authenticator app. "
            "Reload the page and sign in again."
        )
    by = next((way for way in await ways.of(user_id) if came_by(way)), None)
    if by is None:
        raise _expired()
    ticket = await second_factor.ticket_for(user_id, by.added_at)
    now = datetime.now(UTC)
    return None, SecondStep(ticket=ticket, goes_now=goes_off_at(app, by, now) <= now)


async def past_first_step(
    second_factor: SecondFactor, ways: AccountWays, ticket: str
) -> tuple[WaitingSignIn, WayIn]:
    """The sign-in this ticket is for, with a try spent, and the way in it began with.
    Not once that was removed, the account suspended or everybody signed out since."""
    with second_factor_refusals():
        waiting = await second_factor.waiting(ticket)
    # Past the middleware's cache, which never sees a public route.
    access = await account_access.lookup(Database.get_db(), waiting.user_id)
    cut = access.sessions_valid_after
    if not access.exists or (cut is not None and waiting.made_at < cut):
        raise _expired()
    if access.suspended:
        raise suspended(access.suspended_kind, access.suspended_at)
    theirs = await ways.of(waiting.user_id)
    by = next((way for way in theirs if way.added_at == waiting.came_by), None)
    if by is None:
        raise _expired()
    return waiting, by


def session_after(waiting: WaitingSignIn) -> str:
    """As old as its first step, so that a sign-out everywhere since then ends it."""
    return _session_manager.create_session_token(
        waiting.user_id, auth_time=int(waiting.made_at.timestamp())
    )


async def act_on(
    ways: AccountWays,
    second_factor: SecondFactor,
    notices: Notices | None,
    user_id: str,
    act: WayInAct,
    by: WayIn,
    signing_in: bool = False,
) -> WayInActResponse:
    """Remove or keep a way in, or the authenticator app, signed for with `by`."""
    if act.kind != "second_factor":
        return await carry_out(ways, notices, user_id, act, by)

    async def warn(at: datetime) -> bool:
        return notices is None or await notices.warn_of_removal(user_id, at, second_factor_going)

    goes_at = None
    with second_factor_refusals(), removal_refusals():
        if act.act == "remove":
            goes_at = await second_factor.turn_off_by(user_id, by, warn, signing_in)
        else:
            try:
                await second_factor.keep_by(user_id, by)
            except NotForThisOne as e:
                raise _refusal(
                    status.HTTP_403_FORBIDDEN,
                    "NEWER_WAY_IN",
                    "Confirm with a code from the app, or with a way in you added before it.",
                ) from e
    return WayInActResponse(act=act, goes_at=goes_at)


class SecondFactorInfo(BaseModel):
    """The authenticator app, as Settings shows it."""

    # Whether it can be turned on: where this deployment has a key for it, and the
    # account something to sign in with that asks for it, as a passkey doesn't.
    offered: bool
    on_since: datetime | None
    # When it goes off, if that has been asked for.
    goes_at: datetime | None
    # The ways in that turn it off at once: with the others it goes in seven days.
    goes_now_with: list[str]
    recovery_codes_left: int


def may_be_offered(second_factor: SecondFactor, ways: list[WayIn]) -> bool:
    return second_factor.can_be_turned_on and any(
        way.works and way.kind != "passkey" for way in ways
    )


def second_factor_info(
    second_factor: SecondFactor, app: AuthenticatorApp | None, ways: list[WayIn]
) -> SecondFactorInfo:
    now = datetime.now(UTC)
    return SecondFactorInfo(
        offered=may_be_offered(second_factor, ways),
        on_since=app.added_at if app else None,
        goes_at=app.going.at if app and app.going else None,
        goes_now_with=[
            way.id for way in ways if app and way.confirms and goes_off_at(app, way, now) <= now
        ],
        recovery_codes_left=len(app.recovery) if app else 0,
    )


@contextmanager
def second_factor_refusals(tries_left: int | None = None) -> Generator[None]:
    """What went wrong, as the person is told it. `tries_left` is a sign-in's."""
    try:
        yield
    except CodeNotRight as e:
        if tries_left == 0:
            raise _expired() from e
        why = (
            "That isn't one of your recovery codes, or it was used already."
            if e.recovery
            else "That isn't the code, or it was used already. Wait for the next one."
        )
        left = f" You have {_tries(tries_left)} left." if tries_left else ""
        raise _refusal(status.HTTP_400_BAD_REQUEST, "CODE_WRONG", f"{why}{left}") from e
    except SignInExpired as e:
        raise _expired() from e
    except TriesSpent as e:
        raise _refusal(
            status.HTTP_409_CONFLICT,
            "SECOND_FACTOR_SPENT",
            "Too many codes were tried today. Use a recovery code or a passkey, "
            "or try again tomorrow.",
        ) from e
    except Unreadable as e:
        raise _refusal(
            status.HTTP_409_CONFLICT,
            "SECOND_FACTOR_UNREADABLE",
            "Codes from your app can't be checked right now. Use a recovery code or a passkey.",
        ) from e
    except SetupExpired as e:
        raise _refusal(
            status.HTTP_400_BAD_REQUEST, "SETUP_EXPIRED", "That took too long. Start again."
        ) from e
    except AppOn as e:
        raise _refusal(
            status.HTTP_409_CONFLICT,
            "SECOND_FACTOR_ON",
            "An authenticator app is on already. Turn it off before you set up another.",
        ) from e
    except NoneForNow as e:
        raise _refusal(
            status.HTTP_409_CONFLICT,
            "SECOND_FACTOR_LATER",
            "An authenticator app was turned off today by somebody signing in without its "
            "code. For a day after that none can be turned on, or whoever turned that one "
            "on could put it straight back.",
        ) from e
    except KeptOn as e:
        raise _refusal(
            status.HTTP_409_CONFLICT,
            "SECOND_FACTOR_KEPT",
            "Somebody typed a code from the app meanwhile, so it stays on.",
        ) from e
    except AppOff as e:
        raise _refusal(
            status.HTTP_409_CONFLICT, "NO_SECOND_FACTOR", "No authenticator app is on."
        ) from e


def second_factor_required(message: str) -> HTTPException:
    return _refusal(status.HTTP_409_CONFLICT, "SECOND_FACTOR_REQUIRED", message)


def not_offered() -> HTTPException:
    return _refusal(
        status.HTTP_409_CONFLICT,
        "SECOND_FACTOR_NOT_OFFERED",
        "Nothing you sign in with asks for a code from an authenticator app.",
    )


def _tries(n: int) -> str:
    return "1 try" if n == 1 else f"{n} tries"


def _expired() -> HTTPException:
    return _refusal(
        status.HTTP_400_BAD_REQUEST,
        "SECOND_FACTOR_EXPIRED",
        "This sign-in is no longer good. Start again.",
    )


def _refusal(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})
