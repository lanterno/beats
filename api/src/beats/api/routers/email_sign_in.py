"""Signing in by a code sent to an address (docs/account-controls.md § Signing in by
email), where `EMAIL_SIGN_IN` has the door open.

The code is asked for the same way for every address, and looks nobody up, so that
nobody learns here who has an account. What comes of it is said once the code was
right, to somebody who reads the mail:

- the address opens an account: a session, or the step left where its authenticator
  app is on;
- it is on an account and opens none: how to have it do that;
- it is on none: they are asked whether to make one or to let it open the one they
  have (`/api/account/addresses/claim`). Nothing is made before they answer.

An address, a code and a ticket are in bodies only, never in a path, which is logged.
"""

from datetime import UTC, datetime

from bson import ObjectId
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError

from beats.api.email_codes import (
    RESEND_IN_SECONDS,
    EmailCodesDep,
    code_expired,
    code_refusals,
    door_closed,
    kept_where_codes_are_spent,
)
from beats.api.mail import EmailDoorDep
from beats.api.notices import NoticesDep
from beats.api.routers.auth import (
    CodeSentResponse,
    UserRepoDep,
    WebAuthnDep,
    address_on_account,
    limiter,
    refuse_suspended,
    was_abandoned,
)
from beats.api.second_factor import SecondFactorDep, SecondStep, signed_in
from beats.api.sso_sign_ups import Closed, closed_by, refuse_closed, sign_up_over
from beats.api.ways_in import WaysInDep
from beats.auth import signup_networks
from beats.auth.email_codes import CodeExpired, CodeFor
from beats.brand import CONTACT_EMAIL
from beats.domain.addresses import may_be_an_address, may_be_mailed
from beats.domain.models import EmailCode, ProvedAddress, User
from beats.domain.ways_in import WayIn
from beats.infrastructure.database import Database

router = APIRouter(prefix="/api/auth/email", tags=["auth"])


class EmailDoorResponse(BaseModel):
    offered: bool


class EmailStartRequest(BaseModel):
    # Refused below when it is too long for an address, with words of its own.
    address: str = Field(max_length=1000)


class EmailTicket(BaseModel):
    ticket: str = Field(max_length=100)


class EmailVerifyRequest(EmailTicket):
    code: str = Field(max_length=100)


class FirstTimeByEmail(BaseModel):
    """What making them an account would take. The ticket they have goes with the
    answer."""

    # Letting the address open an account they have works all the same.
    closed: Closed | None
    # Whether an account was made with this address and nobody ever confirmed it there:
    # most likely theirs. Said to them alone, since the code showed that they read it.
    unconfirmed: bool


class EmailVerifyResponse(BaseModel):
    """What came of it: one of the three."""

    token: str | None = None
    second_factor: SecondStep | None = None
    first_time: FirstTimeByEmail | None = None


class EmailAccountResponse(BaseModel):
    token: str


def _visitor(request: Request) -> str | None:
    return request.client.host if request.client else None


def _opens_nothing() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={
            "code": "ADDRESS_NO_SIGN_IN",
            "message": "This address is on an account, but it doesn't sign you in. Sign in the "
            "way you usually do, then let it sign you in, in Settings under Security. If that "
            f"account isn't yours, write to {CONTACT_EMAIL}.",
        },
    )


@router.get("", response_model=EmailDoorResponse)
async def email_door(door: EmailDoorDep) -> EmailDoorResponse:
    """Whether this deployment signs people in by email."""
    return EmailDoorResponse(offered=door)


@router.post("/start", response_model=CodeSentResponse)
@limiter.limit("5/minute")
async def start(
    request: Request,
    body: EmailStartRequest,
    door: EmailDoorDep,
    codes: EmailCodesDep,
    notices: NoticesDep,
) -> CodeSentResponse:
    """Mail a code. Nobody is looked up, and no sign-up is counted or refused: whether it
    is one is known only once the code is right."""
    if codes is None or not door:
        raise door_closed()
    # Both, as at a sign-up: it is kept as typed if an account is made with it.
    address = body.address.strip()
    if not (may_be_an_address(address) and may_be_mailed(address)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={"code": "EMAIL_INVALID", "message": "That doesn't look like an email address."},
        )
    asked = CodeFor("sign_in", address, str(ObjectId()))
    with code_refusals():
        async with kept_where_codes_are_spent(address, notices):
            ticket = await codes.send(asked, _visitor(request))
    return CodeSentResponse(ticket=ticket, resend_in_seconds=RESEND_IN_SECONDS)


@router.post("/verify", response_model=EmailVerifyResponse)
@limiter.limit("10/minute")
async def verify(
    request: Request,
    body: EmailVerifyRequest,
    door: EmailDoorDep,
    codes: EmailCodesDep,
    users: UserRepoDep,
    webauthn: WebAuthnDep,
    ways: WaysInDep,
    second_factor: SecondFactorDep,
) -> EmailVerifyResponse:
    """The code, in the browser that asked for it. It signs in once. One that found
    nobody is kept for the answer to the question, and signs in to nothing any more,
    whoever has the address by then."""
    if codes is None or not door:
        raise door_closed()
    with code_refusals():
        code = await codes.check_sign_in(body.ticket, body.code)
        user = await users.get_by_proved_address(code.address)
        if user is None:
            await codes.keep_proved(code)
            return EmailVerifyResponse(
                first_time=FirstTimeByEmail(
                    closed=await closed_by(None, _visitor(request)),
                    unconfirmed=await _was_typed(code, users, webauthn),
                )
            )
        await codes.use_up(code)
    cut = user.sessions_valid_after
    if code.proved_at or (cut and (code.asked_at is None or code.asked_at < cut)):
        raise code_expired()
    user_id = user.id or ""

    def came_by(way: WayIn) -> bool:
        return way.kind == "address" and way.id == code.address and way.works

    # Through the ways in, so that one whose seven days are over is gone first.
    if not any(came_by(way) for way in await ways.of(user_id)):
        raise _opens_nothing()
    refuse_suspended(user, with_id=not await second_factor.is_on(user_id))
    token, step = await signed_in(second_factor, ways, user_id, came_by, can_second_factor=True)
    return EmailVerifyResponse(token=token, second_factor=step)


async def _was_typed(code: EmailCode, users: UserRepoDep, webauthn: WebAuthnDep) -> bool:
    # Every spelling: theirs may have capitals that they didn't type today.
    for user in await users.typed_as(code.address):
        if not await was_abandoned(user, webauthn):
            return True
    return False


@router.post("/create", response_model=EmailAccountResponse)
@limiter.limit("10/minute")
async def create_account(
    request: Request,
    body: EmailTicket,
    door: EmailDoorDep,
    codes: EmailCodesDep,
    users: UserRepoDep,
    ways: WaysInDep,
    second_factor: SecondFactorDep,
    notices: NoticesDep,
) -> EmailAccountResponse:
    """Make the account, which the address opens, and sign in to it. Never to one that is
    there: of two requests with one ticket the other is told that it is over."""
    if codes is None or not door:
        raise door_closed()
    try:
        code = await codes.proved_sign_in(body.ticket)
    except CodeExpired as e:
        raise sign_up_over() from e
    visitor = _visitor(request)
    refuse_closed(await closed_by(None, visitor))
    # One moment for both, so that the web app tells of one thing and not of two.
    now = datetime.now(UTC)
    opens = ProvedAddress(address=code.address, proved_at=now, signs_in_since=now)
    try:
        await users.create(User(id=code.user_id, email=code.typed or code.address, emails=[opens]))
    except DuplicateKeyError as e:
        if await users.get_by_id(code.user_id):
            raise sign_up_over() from e
        raise address_on_account() from e
    # Started and finished at once, and counted as both: a network's slow-down reads
    # what was started (docs/backoffice.md § Trust and safety).
    await signup_networks.count_started(Database.get_db(), visitor)
    await signup_networks.count_completed(Database.get_db(), visitor)
    if notices:
        await notices.opens_an_account(code.address)
    token, _ = await signed_in(
        second_factor,
        ways,
        code.user_id,
        lambda way: way.kind == "address" and way.id == code.address,
        can_second_factor=True,
    )
    # Nothing is on an account this new that would ask for more.
    assert token is not None
    return EmailAccountResponse(token=token)
