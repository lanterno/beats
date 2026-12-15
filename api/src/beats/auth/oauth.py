"""Signing in an assistant: what is asked, and whether it may be (docs/mcp.md).

This API is the authorization server of one resource, its own MCP server:
OAuth 2.1's authorization code with PKCE (S256), for public clients that
describe themselves in a document at their `client_id`
(`auth/client_metadata.py`). No client is registered and none has a secret.

Here is what can be decided without the database: the addresses, the documents
a client finds them in, and the checks on an authorization request. The codes
and the tokens are in `auth/oauth_grants.py`, the routes in
`api/routers/oauth.py`. The `mcp` SDK's own handlers are not used: they answer
the authorization request with a redirect to a page that will know who is
asking, where this API is asked by the signed-in page itself, and they look
clients up among registered ones.
"""

import base64
import hashlib
import re
import secrets
from dataclasses import dataclass, replace
from urllib.parse import parse_qsl, urlencode, urlsplit

from beats.auth.client_metadata import ClientDocument, ClientReader
from beats.auth.mcp_tokens import MCP_PATH
from beats.brand import APP_NAME
from beats.domain.models import READ, SCOPES, Scope
from beats.settings import is_private_in_transit, settings

RESOURCE_METADATA_PATH = "/.well-known/oauth-protected-resource"
SERVER_METADATA_PATH = "/.well-known/oauth-authorization-server"
TOKEN_PATH = "/api/oauth/token"
REVOKE_PATH = "/api/oauth/revoke"

CONSENT_PAGE = "/connect-assistant"
"""The web app's page a client sends the person to."""

PUBLIC_PATHS = frozenset(
    {
        RESOURCE_METADATA_PATH,
        RESOURCE_METADATA_PATH + MCP_PATH,
        SERVER_METADATA_PATH,
        TOKEN_PATH,
        REVOKE_PATH,
    }
)
"""What a client reaches with no session. Whole paths, never prefixes: what the
person decides is under `/api/oauth` too, and takes theirs."""

STATE_LENGTH = 2048
"""A client's own note to itself, sent back as it came. Longer than any known
client's, and short enough for the address it is sent back in."""


def issuer() -> str:
    return settings.api_origin or settings.webauthn_origin.rstrip("/")


def resource() -> str:
    return issuer() + MCP_PATH


def is_served() -> bool:
    """Whether assistants can sign in here at all. A client refuses to send a
    code or a token in the clear, so on an address that would, nothing is
    offered; a token from Settings still works."""
    return is_private_in_transit(issuer())


def resource_metadata() -> dict[str, object]:
    """RFC 9728: what the MCP server is, and who signs assistants in to it."""
    return {
        "resource": resource(),
        "authorization_servers": [issuer()],
        "scopes_supported": list(SCOPES),
        "bearer_methods_supported": ["header"],
        "resource_name": APP_NAME,
    }


def server_metadata() -> dict[str, object]:
    """RFC 8414. No registration endpoint, and no `offline_access`: every
    assistant that signs in gets a refresh token."""
    return {
        "issuer": issuer(),
        "authorization_endpoint": settings.webauthn_origin.rstrip("/") + CONSENT_PAGE,
        "token_endpoint": issuer() + TOKEN_PATH,
        "revocation_endpoint": issuer() + REVOKE_PATH,
        "scopes_supported": list(SCOPES),
        "response_types_supported": ["code"],
        "response_modes_supported": ["query"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "revocation_endpoint_auth_methods_supported": ["none"],
        "client_id_metadata_document_supported": True,
        "authorization_response_iss_parameter_supported": True,
    }


def challenge(*, token_sent: bool) -> str:
    """The `WWW-Authenticate` of a 401 from the MCP server, which is how a
    client learns that it can sign in. It names every scope: a client asks for
    the ones named and no others, and the person can only grant what was asked."""
    parts = [
        f'resource_metadata="{issuer()}{RESOURCE_METADATA_PATH}{MCP_PATH}"',
        f'scope="{" ".join(SCOPES)}"',
    ]
    if token_sent:
        parts.insert(0, 'error="invalid_token"')
    return "Bearer " + ", ".join(parts)


def is_our_resource(url: str) -> bool:
    """Whether a `resource` (RFC 8707) is this MCP server. Compared without the
    `?tz=` in the addresses Settings gives out, and without a last slash, which
    the server answers with or without."""
    try:
        parts = urlsplit(url)
        query = parse_qsl(parts.query, strict_parsing=True) if parts.query else []
    except ValueError:
        return False
    return (
        f"{parts.scheme.lower()}://{parts.netloc.lower()}" == issuer()
        and parts.path.removesuffix("/") == MCP_PATH
        and all(name == "tz" for name, _ in query)
        and not parts.fragment
    )


_HOST = r"(?P<host>[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\])"
_REDIRECT = re.compile(
    rf"(?P<scheme>https?)://{_HOST}(?P<port>:[0-9]{{1,5}})?(?P<rest>(?:[/?][!-~]*)?)"
)
LOOPBACK = frozenset({"localhost", "127.0.0.1", "[::1]"})


@dataclass(frozen=True)
class Redirect:
    """Where the browser goes with the answer."""

    scheme: str
    host: str
    port: str
    rest: str

    @property
    def is_local(self) -> bool:
        """An app on the person's own computer."""
        return self.host in LOOPBACK

    @classmethod
    def read(cls, uri: str) -> Redirect | None:
        """None for an address no answer is sent to: only https, or plain http
        that stays on this computer, spelled so that a browser and this code
        cannot disagree on the host."""
        match = _REDIRECT.fullmatch(uri)
        if match is None or "#" in uri or "\\" in uri:
            return None
        found = cls(match["scheme"], match["host"].lower(), match["port"] or "", match["rest"])
        return found if found.scheme == "https" or found.is_local else None


def redirect_matches(asked: str, described: list[str]) -> Redirect | None:
    """`asked` if the client's document lists it: the same string, or on
    loopback http the same but for the port, which an app picks as it starts
    (RFC 8252 § 7.3)."""
    redirect = Redirect.read(asked)
    if redirect is None:
        return None
    if asked in described:
        return redirect
    if redirect.scheme != "http":
        return None
    for uri in described:
        listed = Redirect.read(uri)
        if listed and replace(listed, port=redirect.port) == redirect:
            return redirect
    return None


def challenge_of(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


_VERIFIER = re.compile(r"[A-Za-z0-9._~-]{43,128}")
_CHALLENGE = re.compile(r"[A-Za-z0-9_-]{43}")


def proves(verifier: str, code_challenge: str) -> bool:
    """PKCE (RFC 7636): whoever exchanges a code is who asked for it."""
    return _VERIFIER.fullmatch(verifier) is not None and secrets.compare_digest(
        challenge_of(verifier), code_challenge
    )


def read_parameters(encoded: str) -> dict[str, str]:
    """A query string or a form, each name once: ValueError for one given
    twice, which two readers could take two ways. One with no value is one left
    out (RFC 6749 § 3.1)."""
    pairs = parse_qsl(encoded, keep_blank_values=True, errors="strict", max_num_fields=50)
    if len({name for name, _ in pairs}) != len(pairs):
        raise ValueError("a parameter is given twice")
    return {name: value for name, value in pairs if value}


class RequestRefused(Exception):
    """Told to the person, and never sent on: the client or the address to send
    it to is what is wrong."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class SentBack(Exception):
    """Wrong in a way the client has to hear, at its own address."""

    def __init__(self, error: str, description: str):
        super().__init__(description)
        self.error = error
        self.description = description


@dataclass(frozen=True)
class AuthorizationRequest:
    """A client's request, once who asks and where the answer goes are known."""

    client: ClientDocument
    redirect_uri: str
    redirect: Redirect
    parameters: dict[str, str]

    def answer(self, **parameters: str) -> str:
        """The address to send the browser to: the client's, with what came of
        its request, its `state` and who answers (RFC 9207)."""
        if state := self.parameters.get("state"):
            parameters["state"] = state
        separator = "&" if "?" in self.redirect_uri else "?"
        return f"{self.redirect_uri}{separator}{urlencode({**parameters, 'iss': issuer()})}"

    def asked(self) -> list[Scope]:
        """What it asks to be allowed, reading always. A client that names
        nothing asks for everything, and the person is shown every permission,
        each of them off. A name this API does not know is passed over: the
        answer says what was granted."""
        named = self.parameters.get("scope")
        return [s for s in SCOPES if s == READ or named is None or s in named.split()]

    @property
    def code_challenge(self) -> str:
        return self.parameters["code_challenge"]

    def check(self) -> None:
        """Raises `SentBack` for what RFC 6749 § 4.1.2.1 has the client told."""
        sent = self.parameters
        if "response_type" not in sent:
            raise SentBack("invalid_request", "response_type is required")
        if sent["response_type"] != "code":
            raise SentBack("unsupported_response_type", "Only response_type=code is answered")
        if sent.get("code_challenge_method") != "S256":
            raise SentBack("invalid_request", "PKCE with code_challenge_method=S256 is required")
        if not _CHALLENGE.fullmatch(sent.get("code_challenge", "")):
            raise SentBack("invalid_request", "code_challenge must be an S256 challenge")
        if not is_our_resource(sent.get("resource", resource())):
            raise SentBack("invalid_target", f"The only resource here is {resource()}")


async def read_request(query: str, clients: ClientReader) -> AuthorizationRequest:
    """The request in a consent page's address. Raises `RequestRefused` when
    there is nobody to send an answer to; what else is wrong with it is
    `AuthorizationRequest.check`'s to say."""
    try:
        sent = read_parameters(query.removeprefix("?"))
    except ValueError:
        sent = {}
    if "client_id" not in sent or len(sent.get("state", "")) > STATE_LENGTH:
        raise RequestRefused(
            "OAUTH_REQUEST_INVALID",
            "This link is not a whole request to connect an assistant. "
            "Go back to the assistant and start again.",
        )
    client = await clients.read(sent["client_id"])
    if client is None:
        raise RequestRefused(
            "OAUTH_CLIENT_REFUSED",
            f"{APP_NAME} could not check which assistant is asking, so it cannot be connected. "
            "Try again, or use a token from Settings.",
        )
    uri = sent.get("redirect_uri", "")
    redirect = redirect_matches(uri, client.redirect_uris)
    if redirect is None:
        raise RequestRefused(
            "OAUTH_REDIRECT_REFUSED",
            "The request asks for the answer to be sent to an address that is not the "
            "assistant's, so it was stopped here.",
        )
    return AuthorizationRequest(client, uri, redirect, sent)
