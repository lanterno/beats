"""Single sign-on through OpenID Connect — any provider that speaks the standard.

The authorization code flow, with PKCE (S256) and a nonce on every request,
whether or not the client also has a secret:

1. `authorization_url` sends the browser to the provider with a fresh state,
   nonce and code challenge (the caller keeps the state, nonce and verifier
   server-side, see `routers/sso.py`).
2. The provider sends the browser back to the web app's `/auth/callback`,
   which posts the code and state to the API, and the `iss` for `check_issuer`.
3. `redeem` trades the code (with the verifier) for an ID token at the token
   endpoint and checks that token: signature against the provider's published
   keys, `iss`, `aud`, `azp`, `exp`, `iat`, and the nonce.

What comes out is an `OIDCIdentity`, keyed on the provider's issuer and its
`sub` — never on an email, which a provider may let people change, or reuse.

Errors come in two kinds, and callers treat them differently: `OIDCRejected`
is a verdict (a used or expired code, a token that fails a check) and says
"start again"; `OIDCUnavailable` means the provider could not be reached or
answered nonsense, or refused this deployment's client, and says "try again
shortly": nothing the person does over again helps.
"""

import base64
import hashlib
import hmac
import logging
import secrets
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt

from beats.settings import OIDCProviderSettings

logger = logging.getLogger(__name__)

# Asymmetric only. `none` would accept an unsigned token, and the HS family
# would verify against the client secret — a value the provider is not the
# only one to hold.
SAFE_ALGORITHMS = frozenset(
    {"RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512", "EdDSA"}
)

# Clock skew allowed on `exp` and `iat`, between this server and the provider.
LEEWAY_SECONDS = 60

GOOGLE = "https://accounts.google.com"


class OIDCError(Exception):
    """Base for sign-in failures."""


class OIDCRejected(OIDCError):
    """A verdict: the code or the token is not good. Start the sign-in again, unless
    `tell` has something else for the person to do first."""

    def __init__(self, message: str, tell: str | None = None) -> None:
        super().__init__(message)
        self.tell = tell


class OIDCUnavailable(OIDCError):
    """No verdict: the provider could not be reached, or answered nonsense."""


@dataclass(frozen=True)
class OIDCIdentity:
    """Someone a provider vouched for."""

    # The configured provider's id, which names it in the UI.
    provider: str
    # Together, the identity. `sub` is only unique within one issuer.
    issuer: str
    subject: str
    # Neither is used to find or match an account. The address becomes a new one's
    # where `keeps_address`.
    name: str | None
    email: str | None
    # Whether the provider says that it checked that address.
    email_verified: bool = False
    # Whether the address is the provider's to give, so that its word makes it theirs
    # without a code (`_keeps_address`).
    keeps_address: bool = False
    # Whether somebody else runs the account there: an employer, a school.
    managed: bool = False


def _text(claims: dict[str, Any], name: str) -> str | None:
    """A claim that is to be text. Some providers can be set to send a list, which an
    account that kept it could not be read with."""
    claim = claims.get(name)
    return claim if isinstance(claim, str) else None


def _keeps_address(issuer: str, claims: dict[str, Any]) -> bool:
    """Google's own mailboxes, and those at a domain it hosts: it names both as the
    addresses its word is enough for. Any other it checked once, and whose it is today
    it can't say. By the issuer, since a provider's id is whatever it was called."""
    email = claims.get("email")
    return (
        issuer == GOOGLE
        and isinstance(email, str)
        and claims.get("email_verified") is True
        and (email.lower().endswith("@gmail.com") or bool(claims.get("hd")))
    )


def new_pkce_pair() -> tuple[str, str]:
    """A PKCE code verifier and its S256 challenge (RFC 7636)."""
    verifier = secrets.token_urlsafe(48)  # 64 characters, within 43–128
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


class OIDCProvider:
    """One configured provider: its discovery document, keys and token exchange.

    One instance per provider is shared process-wide (see `OIDCRegistry`), so
    the discovery document and keys are fetched once and refreshed on a TTL.
    """

    # What the token endpoint says of our client id or secret, rather than of the code
    # (RFC 6749 §5.2).
    our_fault = frozenset({"invalid_client", "unauthorized_client"})

    # Whether it is never sent to the callback that providers share, also for a web app
    # from before there were others.
    own_callback_only = False

    # Whether it is asked to let them choose the account. Else it comes straight back with
    # the one the browser is signed in to, and somebody with two can't say which.
    asks_which_account = False

    def __init__(
        self,
        config: OIDCProviderSettings,
        *,
        timeout_seconds: float = 5.0,
        metadata_ttl_seconds: int = 3600,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.config = config
        self._timeout = timeout_seconds
        self._ttl = metadata_ttl_seconds
        # Only set by tests, which hand in an `httpx.MockTransport` that plays
        # the provider.
        self._transport = transport
        self._metadata: dict[str, Any] | None = None
        self._metadata_at = 0.0
        self._jwks: list[dict[str, Any]] = []
        self._jwks_at = 0.0

    @property
    def id(self) -> str:
        return self.config.id

    @property
    def name(self) -> str:
        return self.config.name

    @property
    def allow_signup(self) -> bool:
        return self.config.allow_signup

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=self._timeout, transport=self._transport)

    async def _get_json(self, url: str) -> dict[str, Any]:
        try:
            async with self._client() as client:
                response = await client.get(url)
            response.raise_for_status()
            body = response.json()
        except (httpx.HTTPError, ValueError) as e:
            raise OIDCUnavailable(f"{self.id}: {url}: {e}") from e
        if not isinstance(body, dict):
            raise OIDCUnavailable(f"{self.id}: {url} did not return a JSON object")
        return body

    # Discovery

    @property
    def discovered_issuer(self) -> str:
        """What its document has to name."""
        return self.config.issuer

    async def metadata(self) -> dict[str, Any]:
        """The provider's discovery document, cached for the TTL."""
        if self._metadata is not None and time.monotonic() - self._metadata_at < self._ttl:
            return self._metadata

        url = f"{self.config.issuer}/.well-known/openid-configuration"
        body = await self._get_json(url)
        # OpenID Connect Discovery §4.3: the document must name the issuer it
        # was fetched for, exactly. A mismatch is a misconfigured issuer URL,
        # and every token would then fail its `iss` check anyway.
        if body.get("issuer") != self.discovered_issuer:
            raise OIDCUnavailable(
                f"{self.id}: discovery names issuer {body.get('issuer')!r}, "
                f"configured as {self.config.issuer!r}"
            )
        for field in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
            if not isinstance(body.get(field), str):
                raise OIDCUnavailable(f"{self.id}: discovery has no {field}")
        self._metadata = body
        self._metadata_at = time.monotonic()
        return body

    async def _keys(self, *, refresh: bool) -> list[dict[str, Any]]:
        if self._jwks and not refresh and time.monotonic() - self._jwks_at < self._ttl:
            return self._jwks
        meta = await self.metadata()
        keys = (await self._get_json(meta["jwks_uri"])).get("keys")
        if not isinstance(keys, list) or not keys:
            raise OIDCUnavailable(f"{self.id}: the JWKS lists no keys")
        self._jwks = [k for k in keys if isinstance(k, dict) and k.get("use", "sig") == "sig"]
        self._jwks_at = time.monotonic()
        return self._jwks

    # 1. Where to send the browser

    async def authorization_url(
        self, *, redirect_uri: str, state: str, nonce: str, code_challenge: str
    ) -> str:
        meta = await self.metadata()
        asked = {
            "response_type": "code",
            "client_id": self.config.client_id,
            "redirect_uri": redirect_uri,
            "scope": self.config.scopes,
            "state": state,
            "nonce": nonce,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        if self.asks_which_account or self.config.issuer == GOOGLE:
            asked["prompt"] = "select_account"
        endpoint = meta["authorization_endpoint"]
        return f"{endpoint}{'&' if '?' in endpoint else '?'}{urlencode(asked)}"

    async def check_issuer(self, iss: str | None) -> None:
        """Whether the browser came back from this provider, by the `iss` beside the
        code (RFC 9207). Without it, one provider could send the browser on to another
        and be handed that one's code. One it says it sends has to be there, and one
        that is there has to be its own, whatever it says."""
        if iss is None:
            meta = await self.metadata()
            if meta.get("authorization_response_iss_parameter_supported") is not True:
                return
        if iss != self.config.issuer:
            raise OIDCRejected(f"{self.id}: the browser came back from {iss!r}")

    # 2. Trading the code for an identity

    async def redeem(
        self, *, code: str, code_verifier: str, redirect_uri: str, nonce: str
    ) -> OIDCIdentity:
        id_token = (await self._exchange(code, code_verifier, redirect_uri)).get("id_token")
        if not isinstance(id_token, str) or not id_token:
            raise OIDCUnavailable(f"{self.id}: token response has no id_token (is openid a scope?)")
        claims = await self._verify_id_token(id_token, nonce)
        return OIDCIdentity(
            provider=self.id,
            issuer=claims["iss"],
            subject=claims["sub"],
            name=_text(claims, "name") or _text(claims, "preferred_username"),
            email=_text(claims, "email"),
            email_verified=claims.get("email_verified") is True,
            keeps_address=_keeps_address(self.config.issuer, claims),
            managed=self._managed(claims),
        )

    def _managed(self, claims: dict[str, Any]) -> bool:
        return self.config.issuer == GOOGLE and bool(claims.get("hd"))

    async def _exchange(self, code: str, code_verifier: str, redirect_uri: str) -> dict[str, Any]:
        meta = await self.metadata()
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": redirect_uri,
            "code_verifier": code_verifier,
            "client_id": self.config.client_id,
        }
        # httpx takes no `auth=None` (it means "the client default"), so it is
        # passed only when there is a secret to send.
        extra: dict[str, Any] = {}
        if self.config.client_secret:
            # Basic is the spec's default when a provider lists nothing.
            methods = meta.get("token_endpoint_auth_methods_supported") or ["client_secret_basic"]
            if "client_secret_basic" in methods:
                extra["auth"] = httpx.BasicAuth(self.config.client_id, self.config.client_secret)
            else:
                form["client_secret"] = self.config.client_secret

        try:
            async with self._client() as client:
                response = await client.post(
                    meta["token_endpoint"],
                    data=form,
                    headers={"Accept": "application/json"},
                    **extra,
                )
        except httpx.HTTPError as e:
            raise OIDCUnavailable(f"{self.id}: token endpoint: {e}") from e

        given = _fields_of(response)
        # GitHub refuses with a 200.
        if response.status_code in (400, 401) or (
            response.status_code == 200 and given.get("error")
        ):
            raise self._refusal(str(given.get("error") or f"HTTP {response.status_code}"))
        if response.status_code != 200:
            raise OIDCUnavailable(f"{self.id}: token endpoint returned {response.status_code}")
        return given

    def _refusal(self, error: str) -> OIDCError:
        """What to make of a code that was refused: invalid_grant (a used, expired or
        foreign one) and friends."""
        if error in self.our_fault:
            # Nobody gets in this way until the configuration is put right.
            logger.error("SSO_CLIENT_REFUSED provider=%s error=%s", self.id, error)
            return OIDCUnavailable(f"{self.id} refused this deployment's client ({error})")
        logger.info("%s refused the code: %s", self.id, error)
        return OIDCRejected(f"{self.id} refused the sign-in code ({error})")

    async def _verify_id_token(self, id_token: str, nonce: str) -> dict[str, Any]:
        try:
            header = jwt.get_unverified_header(id_token)
        except jwt.InvalidTokenError as e:
            raise OIDCRejected(f"{self.id}: the ID token is malformed") from e

        alg = header.get("alg")
        if alg not in SAFE_ALGORITHMS:
            raise OIDCRejected(f"{self.id}: the ID token is signed with {alg!r}, not accepted")

        jwk = await self._signing_key(header.get("kid"))
        try:
            claims = jwt.decode(
                id_token,
                key=_key_for(jwk, alg, self.id),
                algorithms=[alg],
                audience=self.config.client_id,
                leeway=LEEWAY_SECONDS,
                options={"require": ["iss", "sub", "aud", "exp", "iat"]},
            )
        except jwt.InvalidTokenError as e:
            raise OIDCRejected(f"{self.id}: the ID token failed a check: {e}") from e

        if claims["iss"] != self._issuer_for(claims, jwk):
            raise OIDCRejected(f"{self.id}: the ID token is from {claims['iss']!r}")

        # Core §3.1.3.7: with more than one audience, the token must have
        # been issued to us specifically.
        aud = claims["aud"]
        if isinstance(aud, list) and len(aud) > 1 and claims.get("azp") != self.config.client_id:
            raise OIDCRejected(f"{self.id}: the ID token was issued to another party")

        if not hmac.compare_digest(str(claims.get("nonce", "")), nonce):
            raise OIDCRejected(f"{self.id}: the ID token's nonce does not match this sign-in")
        if not isinstance(claims["sub"], str) or not claims["sub"]:
            raise OIDCRejected(f"{self.id}: the ID token has no subject")
        return claims

    def _issuer_for(self, claims: dict[str, Any], jwk: dict[str, Any]) -> str | None:
        """The one issuer a token with these claims, signed with that key, may name."""
        return self.config.issuer

    async def _signing_key(self, kid: str | None) -> dict[str, Any]:
        """The published key that signed the token.

        Looked up by `kid`. A `kid` we have not seen means the provider has
        rotated its keys since we fetched them, so fetch once more before
        giving up. A token without a `kid` is accepted only when the provider
        publishes a single key, since there is then nothing to choose.
        """
        for refresh in (False, True):
            keys = await self._keys(refresh=refresh)
            if kid is None:
                if len(keys) == 1:
                    return keys[0]
                raise OIDCRejected(f"{self.id}: the ID token names no key, and several exist")
            match = next((k for k in keys if k.get("kid") == kid), None)
            if match is not None:
                return match
        raise OIDCRejected(f"{self.id}: the ID token was signed with an unknown key")


def _key_for(jwk: dict[str, Any], alg: str, provider: str) -> Any:
    try:
        return jwt.PyJWK.from_dict(jwk, algorithm=alg).key
    except jwt.PyJWKError as e:
        raise OIDCUnavailable(f"{provider}: a published key cannot be used: {e}") from e


def _fields_of(response: httpx.Response) -> dict[str, Any]:
    """What a JSON answer says. Nothing, where it is something else."""
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


class OIDCRegistry:
    """The configured providers, by id, in the order they were configured."""

    def __init__(self, providers: list[OIDCProvider]):
        self._providers = {p.id: p for p in providers}

    def get(self, provider_id: str) -> OIDCProvider | None:
        return self._providers.get(provider_id)

    def all(self) -> list[OIDCProvider]:
        return list(self._providers.values())

    def name_of(self, provider_id: str) -> str:
        """The provider's display name, or its id once it is no longer configured."""
        provider = self._providers.get(provider_id)
        return provider.name if provider else provider_id
