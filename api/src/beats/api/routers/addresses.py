"""The email addresses on an account (docs/account-controls.md § Addresses).

One is added by typing a code sent to it, which shows that the person reads its mail
and no more: it opens nothing until they let it, with another code, since one proved
long ago may be somebody else's by now. It stops as any way into the account does
(`routers/ways_in.py`). Each change takes a recent sign-in, and is told to the
addresses that were there.

An address is in the body and never in the path, which is logged.
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from webauthn.helpers import bytes_to_base64url

from beats.api.dependencies import CurrentUserId
from beats.api.email_codes import (
    RESEND_IN_SECONDS,
    EmailCodesDep,
    code_expired,
    code_refusals,
    door_closed,
)
from beats.api.fresh_sign_in import require_fresh_sign_in, require_live_session
from beats.api.mail import EmailDoorDep
from beats.api.notices import NoticesDep
from beats.api.rate_limits import session_key
from beats.api.routers.auth import CodeSentResponse, limiter
from beats.api.sso_sign_ups import sign_up_over
from beats.api.ways_in import WaysInDep
from beats.auth.email_codes import CodeExpired, CodeFor
from beats.domain.addresses import may_be_mailed, normal_form
from beats.domain.models import ProvedAddress
from beats.infrastructure.addresses import MOST, MongoAddresses
from beats.infrastructure.database import Database
from beats.settings import settings

router = APIRouter(prefix="/api/account/addresses", tags=["account"])


def get_addresses() -> MongoAddresses:
    return MongoAddresses(Database.get_db())


AddressesDep = Annotated[MongoAddresses, Depends(get_addresses)]


class AddressRequest(BaseModel):
    # Refused below when it is too long for an address, with words of its own.
    address: str = Field(max_length=1000)


class AddressCodeRequest(AddressRequest):
    # Whether the code is to let an address of theirs sign them in, and not to add one.
    to_sign_in: bool = False


class ProveAddressRequest(BaseModel):
    ticket: str = Field(max_length=100)
    code: str = Field(max_length=100)


class ClaimRequest(BaseModel):
    # Of a sign-in by email whose code was right and found nobody.
    ticket: str = Field(max_length=100)


class ProvedAddressResponse(BaseModel):
    address: str
    proved_at: datetime


class SigningAddress(ProvedAddressResponse):
    signs_in_since: datetime


class MainAddressResponse(BaseModel):
    """The new main address, and what a browser needs to tell the person's passkeys
    of it: they show the one they were made with
    (`PublicKeyCredential.signalCurrentUserDetails`)."""

    email: str
    rp_id: str
    # The account's id as a passkey keeps it, in base64url.
    user_handle: str
    display_name: str


def _refusal(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


def _not_there() -> HTTPException:
    return _refusal(
        status.HTTP_404_NOT_FOUND, "ADDRESS_NOT_FOUND", "It isn't on your account any more."
    )


def _another_accounts() -> HTTPException:
    return _refusal(
        status.HTTP_409_CONFLICT,
        "ADDRESS_ON_ACCOUNT",
        "Another account has this address already, and only one can.",
    )


def _too_many() -> HTTPException:
    return _refusal(
        status.HTTP_409_CONFLICT,
        "TOO_MANY_ADDRESSES",
        f"An account can have {MOST} addresses. Remove one first.",
    )


@router.post("/code", response_model=CodeSentResponse)
@limiter.limit("5/minute", key_func=session_key)
async def send_address_code(
    request: Request,
    body: AddressCodeRequest,
    user_id: CurrentUserId,
    addresses: AddressesDep,
    codes: EmailCodesDep,
    email_door: EmailDoorDep,
) -> CodeSentResponse:
    """Mail a code to an address the person wants on their account, or to the main one
    to confirm it. Whether another account has it is said only once the code is
    right, to somebody who reads its mail. With `to_sign_in`, to one on the account
    that is to open it."""
    wants = "let an address sign you in" if body.to_sign_in else "add an email address"
    await require_fresh_sign_in(request, user_id, wants)
    if codes is None:
        raise _refusal(
            status.HTTP_409_CONFLICT, "MAIL_OFF", "No mail is sent here, so none can be confirmed."
        )
    if not may_be_mailed(body.address):
        raise _refusal(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "EMAIL_INVALID",
            "That doesn't look like an email address.",
        )
    user = await addresses.of(user_id)
    proved = [one.address for one in user.emails] if user else []
    is_theirs = normal_form(body.address) in proved
    if body.to_sign_in:
        if not email_door:
            raise door_closed()
        if not is_theirs:
            raise _not_there()
    elif is_theirs:
        raise _refusal(
            status.HTTP_409_CONFLICT, "ADDRESS_YOURS", "That address is on your account already."
        )
    elif len(proved) >= MOST:
        raise _too_many()
    visitor = request.client.host if request.client else None
    purpose = "let_in" if body.to_sign_in else "prove"
    asked = CodeFor(purpose, body.address, user_id, session_id=request.state.session_id)
    with code_refusals():
        ticket = await codes.send(asked, visitor)
    return CodeSentResponse(ticket=ticket, resend_in_seconds=RESEND_IN_SECONDS)


@router.post("/prove", response_model=ProvedAddressResponse)
@limiter.limit("10/minute", key_func=session_key)
async def prove_address(
    request: Request,
    body: ProveAddressRequest,
    user_id: CurrentUserId,
    addresses: AddressesDep,
    codes: EmailCodesDep,
    notices: NoticesDep,
) -> ProvedAddressResponse:
    """The code, good only in the sign-in that asked for it, and once."""
    await require_live_session(request, user_id)
    if codes is None:
        raise code_expired()
    with code_refusals():
        code = await codes.check_proof(body.ticket, body.code, user_id, request.state.session_id)
    proved = ProvedAddress(address=code.address, proved_at=datetime.now(UTC))
    came_of_it = await addresses.add(user_id, proved)
    if came_of_it == "another_accounts":
        raise _another_accounts()
    if came_of_it == "full":
        raise _too_many()
    if came_of_it == "there" and (user := await addresses.of(user_id)):
        # Another code for it was typed first: the day it was proved is that one's.
        proved = next((one for one in user.emails if one.address == proved.address), proved)
    if came_of_it == "added" and notices:
        await notices.tell(user_id, "address_added", added=proved.address)
    return ProvedAddressResponse(address=proved.address, proved_at=proved.proved_at)


@router.post("/sign-in", response_model=SigningAddress)
@limiter.limit("10/minute", key_func=session_key)
async def let_address_sign_in(
    request: Request,
    body: ProveAddressRequest,
    user_id: CurrentUserId,
    addresses: AddressesDep,
    codes: EmailCodesDep,
    email_door: EmailDoorDep,
    ways: WaysInDep,
    notices: NoticesDep,
) -> SigningAddress:
    """Have an address open the account from now on, with the code sent to it for that:
    good only in the sign-in that asked for it, and once."""
    await require_live_session(request, user_id)
    if codes is None or not email_door:
        raise door_closed()
    with code_refusals():
        code = await codes.check_proof(
            body.ticket, body.code, user_id, request.state.session_id, "let_in"
        )
    # One whose seven days are over goes first, or what it is told now ends as it is read.
    await ways.of(user_id)
    now = datetime.now(UTC)
    address = await addresses.let_in(user_id, code.address, now)
    if address is None or address.signs_in_since is None:
        raise _not_there()
    if address.signs_in_since == now and notices:
        await notices.tell(user_id, "address_signs_in")
    return SigningAddress(**address.model_dump())


@router.post("/claim", response_model=SigningAddress)
@limiter.limit("5/minute", key_func=session_key)
async def claim_address(
    request: Request,
    body: ClaimRequest,
    user_id: CurrentUserId,
    addresses: AddressesDep,
    codes: EmailCodesDep,
    email_door: EmailDoorDep,
    ways: WaysInDep,
    notices: NoticesDep,
) -> SigningAddress:
    """Put the address somebody signed in with, which no account had, on the account they
    have signed in to since, and have it open that one, once they said so there. Asked
    again it changes nothing, and says the same."""
    await require_fresh_sign_in(request, user_id, "let an address sign you in")
    if codes is None or not email_door:
        raise door_closed()
    try:
        code = await codes.proved_sign_in(body.ticket)
    except CodeExpired as e:
        raise sign_up_over() from e
    await ways.of(user_id)  # As above.
    # One moment for both, so that the web app tells of one thing and not of two.
    now = datetime.now(UTC)
    address = ProvedAddress(address=code.address, proved_at=now, signs_in_since=now)
    came_of_it = await addresses.add(user_id, address)
    if came_of_it == "another_accounts":
        raise _another_accounts()
    if came_of_it == "full":
        raise _too_many()
    if came_of_it == "there":
        address = await addresses.let_in(user_id, code.address, now)
        if address is None:
            raise _not_there()
    if address.signs_in_since == now and notices:
        await notices.tell(user_id, "address_signs_in", added=code.address)
        await notices.opens_an_account(code.address)
    return SigningAddress(**address.model_dump())


@router.post("/main", response_model=MainAddressResponse)
@limiter.limit("5/minute", key_func=session_key)
async def make_address_main(
    request: Request,
    body: AddressRequest,
    user_id: CurrentUserId,
    addresses: AddressesDep,
    notices: NoticesDep,
) -> MainAddressResponse:
    """Make a proved address the one the account is known by. The one it takes the
    place of stays if it was proved, and is gone if it was only typed. What an
    organisation wrote down as somebody joined it keeps the address of that day."""
    await require_fresh_sign_in(request, user_id, "change your main address")
    before = await addresses.of(user_id)
    address = normal_form(body.address)
    if before is None or not await addresses.make_main(user_id, address):
        raise _not_there()
    if normal_form(before.email) != address and notices:
        await notices.tell(user_id, "main_address")
    return MainAddressResponse(
        email=address,
        rp_id=settings.webauthn_rp_id,
        user_handle=bytes_to_base64url(user_id.encode()),
        display_name=before.display_name or address,
    )


@router.post("/remove", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("5/minute", key_func=session_key)
async def remove_address(
    request: Request,
    body: AddressRequest,
    user_id: CurrentUserId,
    addresses: AddressesDep,
    notices: NoticesDep,
) -> None:
    """Take an address off the account. It opened nothing, so it takes no more than a
    recent sign-in, and the address itself is told."""
    await require_fresh_sign_in(request, user_id, "remove an email address")
    address = normal_form(body.address)
    came_of_it = await addresses.remove(user_id, address)
    if came_of_it == "not_there":
        raise _not_there()
    if came_of_it == "main":
        raise _refusal(
            status.HTTP_409_CONFLICT,
            "MAIN_ADDRESS",
            "This is your main address. Make another one the main one first.",
        )
    if came_of_it == "opens_the_account":
        raise _refusal(
            status.HTTP_409_CONFLICT,
            "ADDRESS_OPENS_ACCOUNT",
            "This address signs you in. Stop that first.",
        )
    if notices:
        await notices.tell(user_id, "address_removed", taken_off=address)
