"""What somebody answers whom a provider vouched for and no account knows: make an
account, or link this to the one they have.

Nobody is looked up for them. An account that happens to have the same address is
neither opened nor offered, and is named only to somebody whose code showed that they
read that address, or whose provider gives it. What they came with waits under a ticket
that this browser alone holds (`beats/domain/sso_sign_ups.py`), and neither answer takes
it away before it worked, so that an answer that got lost can be given again.
"""

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from beats.api.dependencies import CurrentUserId
from beats.api.email_codes import RESEND_IN_SECONDS, EmailCodesDep, code_refusals
from beats.api.fresh_sign_in import require_fresh_sign_in
from beats.api.notices import NoticesDep
from beats.api.rate_limits import session_key
from beats.api.routers.auth import CodeSentResponse, address_on_account, limiter
from beats.api.routers.sso import SSOAccountsDep, link_to, provider_or_404, sso_error
from beats.api.second_factor import SecondFactorDep, signed_in
from beats.api.sso_sign_ups import (
    SignUpsDep,
    closed_by,
    identity_of,
    refuse_closed,
    ticket_hash,
)
from beats.api.ways_in import RegistryDep, WaysInDep
from beats.auth import signup_networks
from beats.auth.email_codes import CodeFor, EmailCodes
from beats.auth.sso_accounts import SSOAddressTaken, SSOAlreadyMade
from beats.domain.addresses import may_be_an_address, may_be_mailed
from beats.domain.sso_sign_ups import ProviderSignUp
from beats.infrastructure.database import Database
from beats.infrastructure.sso_sign_ups import MongoProviderSignUps

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["sso"])


class SignUpTicket(BaseModel):
    ticket: str = Field(max_length=100)


class SignUpCodeRequest(SignUpTicket):
    address: str = Field(max_length=1000)


class CreateAccountRequest(SignUpTicket):
    # Both, for an address confirmed by a code; neither for the provider's own, and
    # where none is asked for.
    code_ticket: str | None = Field(default=None, max_length=100)
    code: str | None = Field(default=None, max_length=100)


class CreateAccountResponse(BaseModel):
    token: str


def _over() -> HTTPException:
    return sso_error(
        status.HTTP_400_BAD_REQUEST,
        "SIGN_UP_OVER",
        "This was finished already, or took too long. Sign in the same way again.",
    )


async def _asked(sign_ups: MongoProviderSignUps, ticket: str) -> ProviderSignUp:
    asked = await sign_ups.read(ticket_hash(ticket), datetime.now(UTC))
    if asked is None:
        raise _over()
    return asked


def _visitor(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.post("/auth/sso/create/code", response_model=CodeSentResponse)
@limiter.limit("5/minute")
async def send_code(
    request: Request,
    body: SignUpCodeRequest,
    registry: RegistryDep,
    sign_ups: SignUpsDep,
    codes: EmailCodesDep,
) -> CodeSentResponse:
    """Mail a code to the address the account is to have. The same answer for every
    address: whether an account has it is said once the code was right."""
    asked = await _asked(sign_ups, body.ticket)
    visitor = _visitor(request)
    refuse_closed(await closed_by(provider_or_404(registry, asked.provider), visitor))
    if codes is None:
        raise sso_error(
            status.HTTP_409_CONFLICT, "MAIL_OFF", "No mail is sent here, so no code is needed."
        )
    if not (may_be_an_address(body.address) and may_be_mailed(body.address)):
        raise sso_error(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "EMAIL_INVALID",
            "That doesn't look like an email address.",
        )
    # First, so that the code is never good for longer than what it is for.
    until = asked.kept_for_a_code(datetime.now(UTC))
    if until is None:
        raise _over()
    await sign_ups.keep_until(asked.ticket_hash, until)
    with code_refusals():
        code_ticket = await codes.send(
            CodeFor("provider_sign_up", body.address, asked.user_id), visitor
        )
    return CodeSentResponse(ticket=code_ticket, resend_in_seconds=RESEND_IN_SECONDS)


@router.post("/auth/sso/create", response_model=CreateAccountResponse)
@limiter.limit("10/minute")
async def create_account(
    request: Request,
    body: CreateAccountRequest,
    registry: RegistryDep,
    sign_ups: SignUpsDep,
    accounts: SSOAccountsDep,
    codes: EmailCodesDep,
    ways: WaysInDep,
    second_factor: SecondFactorDep,
    notices: NoticesDep,
) -> CreateAccountResponse:
    """Make the account, and sign in to it. Never to one that is there: where this made
    its account already, or the identity got on another, it is over, and the person
    signs in as anybody does."""
    asked = await _asked(sign_ups, body.ticket)
    identity = identity_of(asked)
    # Before the code, so that the second of two requests costs no try.
    if await accounts.known(identity):
        raise _over()
    visitor = _visitor(request)
    refuse_closed(await closed_by(provider_or_404(registry, asked.provider), visitor))
    email = await _address(asked, body, codes)
    try:
        user = await accounts.make(
            identity,
            user_id=asked.user_id,
            email=email,
            proved_at=datetime.now(UTC) if email else None,
        )
    except SSOAddressTaken as e:
        # It waits on: for another address, or to be linked to that account.
        raise address_on_account() from e
    except SSOAlreadyMade as e:
        raise _over() from e
    # Started and finished at once, and counted as both: a network's slow-down reads
    # what was started (docs/backoffice.md § Trust and safety).
    await signup_networks.count_started(Database.get_db(), visitor)
    await signup_networks.count_completed(Database.get_db(), visitor)
    await sign_ups.remove(asked.ticket_hash)
    if notices:
        await notices.tell_its_owner(user, identity)
    token, _ = await signed_in(
        second_factor,
        ways,
        asked.user_id,
        lambda way: way.identity == (asked.issuer, asked.subject),
        can_second_factor=True,
    )
    # Nothing is on an account this new that would ask for more.
    assert token is not None
    logger.info("SSO sign-up completed")
    return CreateAccountResponse(token=token)


async def _address(
    asked: ProviderSignUp, body: CreateAccountRequest, codes: EmailCodes | None
) -> str | None:
    """The address the account gets, shown to be theirs. None where no mail is sent,
    and one is invented."""
    if body.code_ticket and body.code:
        if codes is None:
            # Mail was turned off since.
            raise _over()
        with code_refusals():
            right = await codes.check_provider_sign_up(body.code_ticket, body.code, asked.user_id)
        return right.typed or right.address
    if codes is None:
        return None
    if not asked.keeps_address:
        raise sso_error(
            status.HTTP_409_CONFLICT,
            "EMAIL_CODE_REQUIRED",
            "Confirm an email address first, with a code we send to it.",
        )
    return asked.email


@router.post("/account/sso/claim", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("5/minute", key_func=session_key)
async def claim(
    request: Request,
    body: SignUpTicket,
    user_id: CurrentUserId,
    registry: RegistryDep,
    sign_ups: SignUpsDep,
    accounts: SSOAccountsDep,
    notices: NoticesDep,
) -> None:
    """Link what they came with to the account they have signed in to since, once they
    said so there. Takes a sign-in from the last ten minutes, as linking from Settings
    does. Asked again it links nothing twice, and says the same."""
    asked = await _asked(sign_ups, body.ticket)
    await require_fresh_sign_in(request, user_id, "link an account")
    provider_or_404(registry, asked.provider)
    await link_to(accounts, notices, user_id, identity_of(asked))
