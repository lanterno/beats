"""Signing in with GitHub, which speaks OAuth and no OpenID Connect: it gives no ID token
(https://docs.github.com/en/apps/github-authentication-discovery-endpoints).

So the code buys a token, the token says whose it is, and it is thrown away. Nothing is
signed. What stands in for the signature and the nonce is that this server buys the token
itself, over TLS, with the client's secret and the verifier of the sign-in it belongs to.

Its client is a GitHub App that may read *Email addresses* and nothing else: not the one
that reads commits (`domain/github.py`), whose access to repositories would come along.
It is configured as any provider is, and known by its issuer.
"""

import logging
from typing import Any
from urllib.parse import urlencode

import httpx

from beats.auth.oidc import (
    OIDCError,
    OIDCIdentity,
    OIDCProvider,
    OIDCRejected,
    OIDCUnavailable,
)
from beats.settings import OIDCProviderSettings

logger = logging.getLogger(__name__)

# As it names itself in the `iss` beside a code.
GITHUB = "https://github.com/login/oauth"
_API = "https://api.github.com"


class GitHubSignIn(OIDCProvider):
    our_fault = OIDCProvider.our_fault | {"incorrect_client_credentials", "redirect_uri_mismatch"}
    # Its own is what keeps another provider from passing for it: that it sends `iss` is in
    # a document it calls a preview, so one left out is let by.
    own_callback_only = True

    def __init__(
        self,
        config: OIDCProviderSettings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        if not (config.client_secret and config.redirect_uri):
            raise ValueError("GitHub needs a client_secret and a redirect_uri of its own")
        super().__init__(config, transport=transport)

    async def metadata(self) -> dict[str, Any]:
        """Written here: what it publishes is for others, and may change."""
        return {
            "token_endpoint": f"{GITHUB}/access_token",
            "token_endpoint_auth_methods_supported": ["client_secret_post"],
        }

    async def authorization_url(
        self, *, redirect_uri: str, state: str, nonce: str, code_challenge: str
    ) -> str:
        asked = {
            "client_id": self.config.client_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            # As at Google: somebody with two says which.
            "prompt": "select_account",
        }
        return f"{GITHUB}/authorize?{urlencode(asked)}"

    async def redeem(
        self, *, code: str, code_verifier: str, redirect_uri: str, nonce: str
    ) -> OIDCIdentity:
        bought = await self._exchange(code, code_verifier, redirect_uri)
        token = bought.get("access_token")
        if not isinstance(token, str) or not token:
            raise OIDCUnavailable(f"{self.id}: token response has no access_token")
        async with self._client() as client:
            user = await self._read(client, "/user", token)
            emails = await self._read(client, "/user/emails", token)
        if not isinstance(user, dict) or type(user.get("id")) is not int:
            raise OIDCUnavailable(f"{self.id}: /user names nobody")
        login = str(user.get("login") or "")
        email, verified = _main_address(emails)
        return OIDCIdentity(
            provider=self.id,
            issuer=self.config.issuer,
            # Never the username, which can be changed and is then anybody's to take.
            subject=str(user["id"]),
            name=_text(user.get("name")) or login or None,
            email=email,
            email_verified=verified,
            # An employer's, which ends in its short code. Nobody else can have a `_`.
            managed="_" in login,
        )

    def _refusal(self, error: str) -> OIDCError:
        if error == "unverified_user_email":
            return OIDCRejected(
                f"{self.id}: {error}",
                tell=f"{self.name} signs you in here only once you have confirmed your email "
                "address there. Do that, then start again.",
            )
        return super()._refusal(error)

    async def _read(self, client: httpx.AsyncClient, path: str, token: str) -> Any:
        """None where the app may not."""
        headers = {
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        try:
            response = await client.get(f"{_API}{path}", headers=headers)
            if response.status_code in (403, 404):
                logger.warning("%s: %s answered %s", self.id, path, response.status_code)
                return None
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as e:
            raise OIDCUnavailable(f"{self.id}: {path}: {e}") from e


def _text(value: Any) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def _main_address(emails: Any) -> tuple[str | None, bool]:
    """The one they have GitHub write to, and whether it checked that. It is filled in for
    them and no more: a code shows whose it is today."""
    for one in emails if isinstance(emails, list) else []:
        if isinstance(one, dict) and one.get("primary") is True:
            return _text(one.get("email")), one.get("verified") is True
    return None, False
