"""WebAuthn registration and authentication logic."""

import logging
from typing import Any, Protocol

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

from beats.auth.session import SessionManager
from beats.auth.storage import StoredCredential
from beats.domain.models import User

logger = logging.getLogger(__name__)

MAX_CREDENTIALS_PER_USER = 10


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
    async def get_user_id_for_credential(self, credential_id: str) -> str | None: ...
    async def save_credential(
        self,
        user_id: str,
        credential_id: str,
        public_key: str,
        sign_count: int,
        device_name: str | None = None,
    ) -> StoredCredential: ...
    async def update_sign_count(self, credential_id: str, new_sign_count: int) -> bool: ...
    async def delete_credential(self, credential_id: str, user_id: str) -> bool: ...
    async def count_credentials(self, user_id: str) -> int: ...


class UserReader(Protocol):
    """The one user lookup WebAuthn does — resolving the account a
    ceremony belongs to."""

    async def get_by_id(self, user_id: str) -> User | None: ...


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
    ):
        self.rp_id = rp_id
        self.rp_name = rp_name
        self.origin = origin
        self.storage = credential_storage
        self.session = session_manager
        self.user_repo = user_repo

    async def get_registration_options(
        self, user: User, challenge_type: str = "registration"
    ) -> dict[str, Any]:
        """Generate registration options for a new passkey.

        Args:
            user: The user registering a passkey.
            challenge_type: Which ceremony this challenge belongs to.
                "registration" is signing up, where the account is known only
                by the pending-registration map this writes. "add-credential"
                is a signed-in account putting a passkey on another device:
                the account comes from the session, so the two ceremonies are
                kept in separate challenge slots and one cannot be finished
                with the other's challenge.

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

        # Store the challenge and pending registration user_id
        self.session.store_challenge(options.challenge, challenge_type)
        self.session.store_pending_registration(options.challenge, user.id or "")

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
            "challenge": bytes_to_base64url(options.challenge),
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

    async def verify_registration(
        self,
        credential: dict[str, Any],
        user: User,
        device_name: str | None = None,
        challenge_type: str = "registration",
        issue_token: bool = True,
    ) -> dict[str, Any]:
        """Verify a registration response and store the credential.

        Args:
            credential: The credential response from the browser
            user: The user who is registering
            device_name: Optional friendly name for the device
            challenge_type: The slot `get_registration_options` put this
                ceremony's challenge in. See it for the two.
            issue_token: Whether to mint a session for the account. Signing
                up does, since the ceremony is how the account proves itself.
                Adding a passkey to a signed-in account does not: the caller
                already holds a session, and a second one would have to be
                revoked on logout like the first.

        Returns:
            Dict with success status, and a session token when one was issued
        """
        count = await self.storage.count_credentials(user.id or "")
        if count >= MAX_CREDENTIALS_PER_USER:
            raise ValueError(
                f"Maximum of {MAX_CREDENTIALS_PER_USER} passkeys reached. "
                "Remove an existing one before registering a new one."
            )

        expected_challenge = self.session.get_stored_challenge(challenge_type)
        if expected_challenge is None:
            raise ValueError("No pending registration challenge found")

        try:
            verification = verify_registration_response(
                credential=credential,
                expected_challenge=expected_challenge,
                expected_rp_id=self.rp_id,
                expected_origin=self.origin,
            )

            await self.storage.save_credential(
                user_id=user.id or "",
                credential_id=bytes_to_base64url(verification.credential_id),
                public_key=bytes_to_base64url(verification.credential_public_key),
                sign_count=verification.sign_count,
                device_name=device_name,
            )

            result: dict[str, Any] = {"verified": True}
            if issue_token:
                result["token"] = self.session.create_session_token(
                    user_id=user.id or "",
                    email=user.email,
                )

            # Names nobody: an address in a log line is kept for 30 days in
            # Cloud Logging, and DATA.md promises the logs hold no person.
            logger.info("Registered a new passkey")
            return result

        except Exception as e:
            logger.error("Registration verification failed: %s", e)
            raise ValueError(f"Registration verification failed: {e}") from e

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

        self.session.store_challenge(options.challenge, "authentication")

        return {
            "challenge": bytes_to_base64url(options.challenge),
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
        expected_challenge = self.session.get_stored_challenge("authentication")
        if expected_challenge is None:
            raise ValueError("No pending authentication challenge found")

        credential_id = credential["id"]
        stored_credential = await self.storage.get_credential_by_id(credential_id)

        if stored_credential is None:
            raise ValueError("Credential not found")

        # Look up which user owns this credential
        user_id = await self.storage.get_user_id_for_credential(credential_id)
        if not user_id:
            raise ValueError("No user found for this credential")

        try:
            verification = verify_authentication_response(
                credential=credential,
                expected_challenge=expected_challenge,
                expected_rp_id=self.rp_id,
                expected_origin=self.origin,
                credential_public_key=base64url_to_bytes(stored_credential.public_key),
                credential_current_sign_count=stored_credential.sign_count,
            )

            await self.storage.update_sign_count(credential_id, verification.new_sign_count)

            user = await self.user_repo.get_by_id(user_id)
            token = self.session.create_session_token(
                user_id=user_id,
                email=user.email if user else "",
            )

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
    # what making an assistant token asks for (docs/mcp.md). The challenge
    # sits in a slot of the account's own, so two people checking at once
    # cannot take each other's, and is used once whatever the outcome.

    @staticmethod
    def _reauth_slot(user_id: str) -> str:
        return f"reauthentication:{user_id}"

    async def get_reauthentication_options(self, user_id: str) -> dict[str, Any]:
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
        self.session.store_challenge(options.challenge, self._reauth_slot(user_id))
        return {
            "challenge": bytes_to_base64url(options.challenge),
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
        slot = self._reauth_slot(user_id)
        expected_challenge = self.session.get_stored_challenge(slot)
        if expected_challenge is None:
            raise ValueError("No pending sign-in check found")
        self.session.validate_challenge(bytes_to_base64url(expected_challenge), slot)

        credential_id = credential.get("id")
        if not isinstance(credential_id, str):
            raise ValueError("Credential not found")
        if await self.storage.get_user_id_for_credential(credential_id) != user_id:
            raise ValueError("That passkey is not one of this account's")
        stored_credential = await self.storage.get_credential_by_id(credential_id)
        if stored_credential is None:
            raise ValueError("Credential not found")

        try:
            verification = verify_authentication_response(
                credential=credential,
                expected_challenge=expected_challenge,
                expected_rp_id=self.rp_id,
                expected_origin=self.origin,
                credential_public_key=base64url_to_bytes(stored_credential.public_key),
                credential_current_sign_count=stored_credential.sign_count,
            )
        except Exception as e:
            logger.warning("A sign-in check failed: %s", e)
            raise ValueError(f"Authentication verification failed: {e}") from e

        await self.storage.update_sign_count(credential_id, verification.new_sign_count)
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
        self, credential_id: str, user_id: str, *, has_identity: bool = False
    ) -> bool:
        """Delete a credential, ensuring the user is left a way to sign in.

        The last one goes only when `has_identity` says that a linked identity
        still signs in, as `SSOAccountService.unlink` lets the last identity go
        when there is a passkey. Without that, an account a provider created
        could not be rid of the one passkey somebody else added to it.
        """
        count = await self.storage.count_credentials(user_id)
        if count <= 1 and not has_identity:
            raise ValueError("Cannot delete your only passkey. Register another one first.")
        return await self.storage.delete_credential(credential_id, user_id)
