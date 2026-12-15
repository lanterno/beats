"""WebAuthn registration and authentication logic."""

import logging
import secrets
from collections.abc import Collection
from typing import Any, Protocol

from pymongo.errors import DuplicateKeyError
from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)
from webauthn.registration.verify_registration_response import VerifiedRegistration

from beats.auth.challenges import (
    CeremonyKind,
    ChallengeStore,
    PasskeyChallenge,
    challenge_in,
)
from beats.auth.session import SessionManager
from beats.auth.storage import StoredCredential
from beats.domain.models import User

logger = logging.getLogger(__name__)

MAX_CREDENTIALS_PER_USER = 10

_REGISTERED = "That passkey is already registered."


class CredentialStore(Protocol):
    """Credential persistence, declared where it is consumed.

    `MongoCredentialStorage` satisfies this structurally; so does the test
    suite's in-memory fake, which is the point — depending on the concrete
    Mongo class meant the fake had to claim a type it was not.
    """

    async def is_registered(self, user_id: str | None = None) -> bool: ...
    async def get_credentials(self, user_id: str | None = None) -> list[StoredCredential]: ...
    async def get_credential_ids(self, user_id: str | None = None) -> list[str]: ...
    async def get_credential_by_id(self, credential_id: str) -> StoredCredential | None: ...
    async def save_credential(
        self,
        user_id: str,
        credential_id: str,
        public_key: str,
        sign_count: int,
        device_name: str | None = None,
    ) -> StoredCredential: ...
    async def update_sign_count(
        self, credential_id: str, user_id: str, new_sign_count: int
    ) -> bool: ...
    async def delete_credential(self, credential_id: str, user_id: str) -> bool: ...
    async def mark_leaving(self, credential_id: str, user_id: str, removal: str) -> bool: ...
    async def unmark_leaving(self, credential_id: str, user_id: str, removal: str) -> None: ...
    async def delete_marked(self, credential_id: str, user_id: str, removal: str) -> bool: ...
    async def count_staying(self, user_id: str) -> int: ...
    async def count_credentials(self, user_id: str) -> int: ...


class UserReader(Protocol):
    """What WebAuthn asks of users: the account a ceremony belongs to, and
    whether an identity would still sign in once a passkey is gone."""

    async def get_by_id(self, user_id: str) -> User | None: ...
    async def keeps_identity(self, user_id: str, providers: Collection[str]) -> bool: ...


class WebAuthnManager:
    """Handles WebAuthn registration and authentication operations."""

    def __init__(
        self,
        rp_id: str,
        rp_name: str,
        origin: str,
        credential_storage: CredentialStore,
        session_manager: SessionManager,
        user_repo: UserReader,
        challenges: ChallengeStore,
    ):
        self.rp_id = rp_id
        self.rp_name = rp_name
        self.origin = origin
        self.storage = credential_storage
        self.session = session_manager
        self.user_repo = user_repo
        self.challenges = challenges

    async def _take(
        self,
        credential: dict[str, Any],
        kind: CeremonyKind,
        *,
        user_id: str | None = None,
        session_id: str | None = None,
    ) -> PasskeyChallenge | None:
        """The ceremony this answer finishes, which is then used up."""
        challenge = challenge_in(credential)
        if challenge is None:
            return None
        return await self.challenges.take(challenge, kind, user_id=user_id, session_id=session_id)

    async def get_registration_options(
        self, user: User, *, session_id: str | None = None
    ) -> dict[str, Any]:
        """Generate registration options for a new passkey.

        With a `session_id`, for the signed-in account that asks for another
        passkey: only that sign-in can finish it (`add_passkey`). Without one,
        for a sign-up (`routers/auth.py`): `user` is not stored yet, and its id,
        address and name wait with the challenge for `take_registration`.

        Returns a dict that can be JSON-serialized for the frontend.
        """
        user_id = (user.id or "").encode()
        user_name = user.email
        user_display_name = user.display_name or user.email

        # Get existing credential IDs for this user to exclude
        existing_cred_ids = await self.storage.get_credential_ids(user_id=user.id)
        existing_credentials = [
            PublicKeyCredentialDescriptor(id=base64url_to_bytes(cred_id))
            for cred_id in existing_cred_ids
        ]

        options = generate_registration_options(
            rp_id=self.rp_id,
            rp_name=self.rp_name,
            user_id=user_id,
            user_name=user_name,
            user_display_name=user_display_name,
            exclude_credentials=existing_credentials,
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.REQUIRED,
                user_verification=UserVerificationRequirement.PREFERRED,
            ),
        )

        challenge = bytes_to_base64url(options.challenge)
        await self.challenges.add(
            PasskeyChallenge(
                challenge=challenge,
                kind="registration",
                user_id=user.id,
                email=user.email,
                display_name=user.display_name,
            )
            if session_id is None
            else PasskeyChallenge(
                challenge=challenge,
                kind="add-credential",
                user_id=user.id,
                session_id=session_id,
            )
        )

        # Walk authenticator_selection defensively: the call site above
        # populates both fields, but AuthenticatorSelectionCriteria's
        # pydantic model allows either to be None. Without this, a
        # future refactor that passes a partial criteria would crash
        # at `.value` access — not at the intended fallback. Same
        # guard shape as `attestation` below.
        auth_sel = options.authenticator_selection
        resident_key = auth_sel.resident_key if auth_sel else None
        user_verification = auth_sel.user_verification if auth_sel else None

        return {
            "rp": {"id": options.rp.id, "name": options.rp.name},
            "user": {
                "id": bytes_to_base64url(options.user.id),
                "name": options.user.name,
                "displayName": options.user.display_name,
            },
            "challenge": challenge,
            "pubKeyCredParams": [
                {"type": p.type, "alg": p.alg} for p in options.pub_key_cred_params
            ],
            "timeout": options.timeout,
            "excludeCredentials": [
                {
                    "type": c.type,
                    "id": bytes_to_base64url(c.id),
                }
                for c in (options.exclude_credentials or [])
            ],
            "authenticatorSelection": {
                "residentKey": resident_key.value if resident_key else "preferred",
                "userVerification": user_verification.value if user_verification else "preferred",
            },
            "attestation": options.attestation.value if options.attestation else "none",
        }

    async def take_registration(self, credential: dict[str, Any]) -> PasskeyChallenge:
        """The sign-up this answer finishes: whose, and with what address."""
        started = await self._take(credential, "registration")
        if started is None:
            raise ValueError("No pending registration found")
        return started

    async def add_passkey(
        self,
        credential: dict[str, Any],
        user: User,
        session_id: str,
        device_name: str | None = None,
    ) -> None:
        """Store another passkey on the account, in the sign-in that asked for
        it. No token: the caller holds a session, and a second one would have
        to be revoked on logout like the first."""
        count = await self.storage.count_credentials(user.id or "")
        if count >= MAX_CREDENTIALS_PER_USER:
            raise ValueError(
                f"Maximum of {MAX_CREDENTIALS_PER_USER} passkeys reached. "
                "Remove an existing one before registering a new one."
            )
        started = await self._take(
            credential, "add-credential", user_id=user.id or "", session_id=session_id
        )
        if started is None:
            raise ValueError("No pending registration found")
        passkey = await self.check_new_passkey(credential, started)
        await self.save_passkey(user.id or "", passkey, device_name)

    async def check_new_passkey(
        self, credential: dict[str, Any], started: PasskeyChallenge
    ) -> VerifiedRegistration:
        """Whether the browser made this passkey for this site, now, and nobody
        has registered it. Stores nothing."""
        try:
            passkey = verify_registration_response(
                credential=credential,
                expected_challenge=started.raw,
                expected_rp_id=self.rp_id,
                expected_origin=self.origin,
            )
        except Exception as e:
            logger.warning("Registration verification failed: %s", e)
            raise ValueError(f"Registration verification failed: {e}") from e
        credential_id = bytes_to_base64url(passkey.credential_id)
        if await self.storage.get_credential_by_id(credential_id) is not None:
            raise ValueError(_REGISTERED)
        return passkey

    async def save_passkey(
        self, user_id: str, passkey: VerifiedRegistration, device_name: str | None = None
    ) -> str:
        """Keep a checked passkey on the account. Returns its id."""
        credential_id = bytes_to_base64url(passkey.credential_id)
        try:
            await self.storage.save_credential(
                user_id=user_id,
                credential_id=credential_id,
                public_key=bytes_to_base64url(passkey.credential_public_key),
                sign_count=passkey.sign_count,
                device_name=device_name,
            )
        except DuplicateKeyError as e:
            raise ValueError(_REGISTERED) from e
        # Names nobody: an address in a log line is kept for 30 days in
        # Cloud Logging, and DATA.md promises the logs hold no person.
        logger.info("Registered a new passkey")
        return credential_id

    async def get_authentication_options(self) -> dict[str, Any]:
        """Generate authentication options for login.

        Uses an empty allowCredentials list so the browser triggers its native
        credential picker for discoverable (resident) credentials. This avoids
        leaking registered credential IDs to unauthenticated callers.

        Returns a dict that can be JSON-serialized for the frontend.
        """
        options = generate_authentication_options(
            rp_id=self.rp_id,
            user_verification=UserVerificationRequirement.PREFERRED,
        )

        challenge = bytes_to_base64url(options.challenge)
        await self.challenges.add(PasskeyChallenge(challenge=challenge, kind="authentication"))

        return {
            "challenge": challenge,
            "timeout": options.timeout,
            "rpId": options.rp_id,
            "allowCredentials": [],
            "userVerification": options.user_verification.value
            if options.user_verification
            else "preferred",
        }

    async def verify_authentication(self, credential: dict[str, Any]) -> dict[str, Any]:
        """Verify an authentication response.

        Args:
            credential: The credential response from the browser

        Returns:
            Dict with success status, session token, and user_id
        """
        started = await self._take(credential, "authentication")
        if started is None:
            raise ValueError("No pending authentication challenge found")

        credential_id = credential.get("id")
        if not isinstance(credential_id, str):
            raise ValueError("Credential not found")
        stored_credential = await self.storage.get_credential_by_id(credential_id)

        if stored_credential is None:
            raise ValueError("Credential not found")

        user_id = stored_credential.user_id
        user = await self.user_repo.get_by_id(user_id)
        if user is None:
            raise ValueError("No user found for this credential")

        try:
            verification = verify_authentication_response(
                credential=credential,
                expected_challenge=started.raw,
                expected_rp_id=self.rp_id,
                expected_origin=self.origin,
                credential_public_key=base64url_to_bytes(stored_credential.public_key),
                credential_current_sign_count=stored_credential.sign_count,
            )

            await self.storage.update_sign_count(
                credential_id, user_id, verification.new_sign_count
            )

            token = self.session.create_session_token(user_id=user_id, email=user.email)

            # Names nobody, as the single sign-on door's line does
            # (`routers/sso.py`): PRIVACY.md promises that nothing downstream
            # records which door a person used.
            logger.info("Passkey sign-in completed")
            return {
                "verified": True,
                "token": token,
                "user_id": user_id,
            }

        except Exception as e:
            logger.error("Authentication verification failed: %s", e)
            raise ValueError(f"Authentication verification failed: {e}") from e

    # A signed-in account proving its sign-in afresh, without signing out:
    # what making an assistant token asks for (docs/mcp.md). Finished by the
    # sign-in that asked, and used once whatever the outcome.

    async def get_reauthentication_options(self, user_id: str, session_id: str) -> dict[str, Any]:
        """Options for an assertion by one of this account's passkeys.

        Unlike the sign-in's, these list the account's credentials: the
        caller is signed in as their owner, so nothing leaks, and the browser
        offers only the passkeys that can pass.
        """
        credential_ids = await self.storage.get_credential_ids(user_id=user_id)
        if not credential_ids:
            raise ValueError("This account has no passkey")
        options = generate_authentication_options(
            rp_id=self.rp_id,
            allow_credentials=[
                PublicKeyCredentialDescriptor(id=base64url_to_bytes(c)) for c in credential_ids
            ],
            user_verification=UserVerificationRequirement.PREFERRED,
        )
        challenge = bytes_to_base64url(options.challenge)
        await self.challenges.add(
            PasskeyChallenge(
                challenge=challenge,
                kind="reauthentication",
                user_id=user_id,
                session_id=session_id,
            )
        )
        return {
            "challenge": challenge,
            "timeout": options.timeout,
            "rpId": options.rp_id,
            "allowCredentials": [{"type": "public-key", "id": c} for c in credential_ids],
            "userVerification": options.user_verification.value
            if options.user_verification
            else "preferred",
        }

    async def verify_reauthentication(
        self, credential: dict[str, Any], user_id: str, email: str, session_id: str
    ) -> str:
        """Check an assertion by one of `user_id`'s own passkeys and return a
        session token for the same account and the same sign-in (`sid`),
        whose `auth_time` is now. A passkey of any other account is refused,
        however valid its signature."""
        started = await self._take(
            credential, "reauthentication", user_id=user_id, session_id=session_id
        )
        if started is None:
            raise ValueError("No pending sign-in check found")

        credential_id = credential.get("id")
        if not isinstance(credential_id, str):
            raise ValueError("Credential not found")
        stored_credential = await self.storage.get_credential_by_id(credential_id)
        if stored_credential is None or stored_credential.user_id != user_id:
            raise ValueError("That passkey is not one of this account's")

        try:
            verification = verify_authentication_response(
                credential=credential,
                expected_challenge=started.raw,
                expected_rp_id=self.rp_id,
                expected_origin=self.origin,
                credential_public_key=base64url_to_bytes(stored_credential.public_key),
                credential_current_sign_count=stored_credential.sign_count,
            )
        except Exception as e:
            logger.warning("A sign-in check failed: %s", e)
            raise ValueError(f"Authentication verification failed: {e}") from e

        await self.storage.update_sign_count(credential_id, user_id, verification.new_sign_count)
        return self.session.create_session_token(
            user_id=user_id, email=email, session_id=session_id
        )

    async def is_registered(self) -> bool:
        """Check if any passkeys are registered."""
        return await self.storage.is_registered()

    async def get_credentials_info(self, user_id: str) -> list[dict[str, Any]]:
        """Get info about registered credentials for a user."""
        credentials = await self.storage.get_credentials(user_id=user_id)
        return [
            {
                "id": cred.credential_id,
                "device_name": cred.device_name,
                "created_at": cred.created_at,
            }
            for cred in credentials
        ]

    async def delete_credential(
        self, credential_id: str, user_id: str, *, configured: Collection[str] = ()
    ) -> bool:
        """Delete a credential, ensuring the user is left a way to sign in.

        The last one goes only when an identity is linked through a provider in
        `configured`, the ones that still sign anybody in, as
        `SSOAccountService.unlink` lets the last identity go when there is a
        passkey. Without that, an account a provider created could not be rid
        of the one passkey somebody else added to it.

        Kept against two removals at once (`infrastructure/leaving.py`).
        """
        removal = secrets.token_hex(8)
        if not await self.storage.mark_leaving(credential_id, user_id, removal):
            return False
        if not await self.storage.count_staying(
            user_id
        ) and not await self.user_repo.keeps_identity(user_id, configured):
            await self.storage.unmark_leaving(credential_id, user_id, removal)
            raise ValueError("Cannot delete your only passkey. Register another one first.")
        return await self.storage.delete_marked(credential_id, user_id, removal)

    async def take_back(self, credential_id: str, user_id: str) -> None:
        """Remove a passkey whose sign-up made no account."""
        await self.storage.delete_credential(credential_id, user_id)
