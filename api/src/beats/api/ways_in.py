"""The ways into an account, as the routes have them: which providers sign
people in here, and what is done about one way in once the person has signed for
it (`beats/domain/ways_in.py` has the rules)."""

from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated

from fastapi import Depends, HTTPException, status
from pydantic import BaseModel

from beats.api.mail import EmailDoorDep, MailDep
from beats.api.notices import Notices
from beats.auth.github import GITHUB, GitHubSignIn
from beats.auth.microsoft import MICROSOFT, MicrosoftSignIn
from beats.auth.oidc import OIDCProvider, OIDCRegistry
from beats.domain.models import WayInAct
from beats.domain.ways_in import (
    AccountWays,
    CannotBeKept,
    NoSuchWayIn,
    NotForThisOne,
    NotTold,
    OnlyWayIn,
    WayIn,
)
from beats.infrastructure.database import Database
from beats.infrastructure.ways_in import MongoWaysIn
from beats.settings import OIDCProviderSettings, settings


def provider_for(config: OIDCProviderSettings) -> OIDCProvider:
    """By its issuer, since its id and its name are whatever the deployment chose."""
    if config.issuer == GITHUB:
        return GitHubSignIn(config)
    if config.issuer.startswith(MICROSOFT):
        return MicrosoftSignIn(config)
    return OIDCProvider(config)


# Shared process-wide, so each provider's discovery document and keys are
# fetched once. Makes no network call until a sign-in starts.
_registry = OIDCRegistry([provider_for(config) for config in settings.oidc_providers])


def get_oidc_registry() -> OIDCRegistry:
    """The configured providers (tests override this dependency)."""
    return _registry


RegistryDep = Annotated[OIDCRegistry, Depends(get_oidc_registry)]


def get_ways_in(registry: RegistryDep, mail: MailDep, email_door: EmailDoorDep) -> AccountWays:
    configured = {provider.id for provider in registry.all()}
    sends_mail = mail is not None
    return AccountWays(
        MongoWaysIn(Database.get_db(), configured, email_signs_in=email_door, sends_mail=sends_mail)
    )


WaysInDep = Annotated[AccountWays, Depends(get_ways_in)]


class WayInActResponse(BaseModel):
    """What came of it."""

    act: WayInAct
    # When it goes, for a removal that waits. None for one that is done, and for
    # one kept.
    goes_at: datetime | None


def _refusal(status_code: int, code: str, message: str) -> HTTPException:
    return HTTPException(status_code=status_code, detail={"code": code, "message": message})


@contextmanager
def removal_refusals() -> Generator[None]:
    """Why it isn't removed, or kept, as the person is told it."""
    try:
        yield
    except NoSuchWayIn as e:
        raise _refusal(
            status.HTTP_404_NOT_FOUND, "WAY_IN_NOT_FOUND", "It isn't on your account any more."
        ) from e
    except OnlyWayIn as e:
        raise _refusal(
            status.HTTP_409_CONFLICT,
            "ONLY_WAY_IN",
            "Nothing else would be left to sign in with. Add another way in first.",
        ) from e
    except NotForThisOne as e:
        raise _refusal(
            status.HTTP_403_FORBIDDEN,
            "NEWER_WAY_IN",
            "Confirm with the one that is going, or with one you added before it.",
        ) from e
    except CannotBeKept as e:
        raise _refusal(
            status.HTTP_409_CONFLICT,
            "EMAIL_SIGN_IN_OFF",
            "It would go in seven days, and signing in by email is off for now, so nobody "
            "could sign in with it to keep it. Confirm with something you added before it.",
        ) from e
    except NotTold as e:
        raise _refusal(
            status.HTTP_409_CONFLICT,
            "MAIL_FAILED",
            "It would go in seven days, and we couldn't write to you about it, so it stays, "
            "whatever a mail that still comes says. Try again later, and first take off "
            "your account any email address you no longer read. One of those that signs you "
            "in can go once what you confirm with is 90 days old.",
        ) from e


async def carry_out(
    ways: AccountWays, notices: Notices | None, user_id: str, act: WayInAct, by: WayIn
) -> WayInActResponse:
    """Do it, signed for with `by`, and tell the person by mail. The authenticator
    app's are `second_factor.py`'s."""
    assert act.kind != "second_factor"

    async def warn(at: datetime) -> bool:
        return notices is None or await notices.warn_of_removal(user_id, at)

    goes_at = None
    kept = False
    with removal_refusals():
        if act.act == "remove":
            goes_at = await ways.remove(user_id, act.kind, act.id, by, warn)
        else:
            kept = await ways.keep(user_id, act.kind, act.id, by)
    if notices and kept:
        await notices.tell(user_id, "way_in_kept")
    elif notices and act.act == "remove" and goes_at is None:
        await notices.tell(user_id, "way_in_removed")
    return WayInActResponse(act=act, goes_at=goes_at)
