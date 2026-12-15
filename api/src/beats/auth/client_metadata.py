"""Who an assistant that wants to sign in is: the document at its `client_id`
(OAuth Client ID Metadata Documents; docs/mcp.md).

A `client_id` is an https address of the client's own, where it says what it is
called and where answers may be sent. The address is whatever a stranger wrote
in a link, so it is fetched the way that gives a stranger the least:

- the host is looked up here, and **every** address it has must be on the
  public internet, so a name that points at this machine, its network or the
  cloud's metadata server is not called;
- the connection goes to the address that was checked, never to a second
  look-up, which could answer otherwise (DNS rebinding). TLS still proves the
  host's name;
- one GET, with no redirect followed, nothing of the person's sent, 5 seconds
  and 10 KB in all.

Why a document was refused is in the log and nowhere else. The person is told
one sentence for everything, so that nobody learns from it what answers at an
address they cannot reach themselves.
"""

import asyncio
import ipaddress
import logging
import re
import socket
import time
from collections.abc import Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from urllib.parse import unquote, urlsplit

import httpx
from pydantic import BaseModel, Field, field_validator

from beats.brand import APP_NAME
from beats.domain.utils import plain_text

logger = logging.getLogger(__name__)

FETCH_SECONDS = 5.0
DOCUMENT_BYTES = 10 * 1024
CLIENT_ID_LENGTH = 1000
NAME_LENGTH = 60
"""As long as a name the person gives a token."""

KEPT_SECONDS = 5 * 60
KEPT_DOCUMENTS = 100
"""A good answer is kept this long whatever its headers say: long enough that
approving does not fetch again what the page was shown, short enough that a
client that changes its document is read anew."""

_CLIENT_ID = re.compile(
    # A name with a dot and a last label that is no number, so never an address.
    r"https://(?P<host>(?:[A-Za-z0-9-]+\.)+[A-Za-z][A-Za-z0-9-]*)(?::443)?"
    r"(?P<path>/(?:[A-Za-z0-9._~!$&'()*+,;=:@/-]|%[0-9A-Fa-f]{2})+)"
    r"(?:\?(?:[A-Za-z0-9._~!$&'()*+,;=:@/?-]|%[0-9A-Fa-f]{2})*)?"
)
_GLOBAL_UNICAST_V6 = ipaddress.IPv6Network("2000::/3")
_NAT64 = ipaddress.IPv6Network("64:ff9b::/96")


class ClientUnreadable(Exception):
    """The message is for the log."""


class ClientDocument(BaseModel):
    """What is read of a client's document. A logo it names is neither fetched
    nor shown: it would say whatever the client wants to look like."""

    client_id: str
    client_name: str
    redirect_uris: list[str] = Field(min_length=1)
    token_endpoint_auth_method: str = "none"
    grant_types: list[str] = ["authorization_code"]
    response_types: list[str] = ["code"]

    @field_validator("client_name")
    @classmethod
    def _one_short_line(cls, name: str) -> str:
        line = " ".join(plain_text(name).split())[:NAME_LENGTH].rstrip()
        if not line:
            raise ValueError("the name is empty")
        return line

    @property
    def domain(self) -> str:
        """The site that vouches for the name, in the ASCII DNS has it in: a
        lookalike in another alphabet shows as one."""
        return urlsplit(self.client_id).hostname or ""


def is_client_id(url: str) -> bool:
    """Whether this is an address a client may describe itself at: https, a
    host by name, a path with no dot segment, and no user, port or fragment.
    ASCII, as an address is."""
    match = _CLIENT_ID.fullmatch(url) if len(url) <= CLIENT_ID_LENGTH else None
    return match is not None and not {".", ".."}.intersection(unquote(match["path"]).split("/"))


def is_public(address: str) -> bool:
    """Whether an address is on the public internet, as itself and as any IPv4
    address it carries: a NAT64 gateway would unwrap one."""
    ip = ipaddress.ip_address(address)
    if isinstance(ip, ipaddress.IPv6Address):
        carried = ip.ipv4_mapped
        if ip in _NAT64:
            carried = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        if carried is not None:
            return is_public(str(carried))
        if ip not in _GLOBAL_UNICAST_V6 or ip.sixtofour or ip.teredo:
            return False
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


_look_ups = ThreadPoolExecutor(max_workers=8, thread_name_prefix="client-metadata")
"""Threads of their own: a look-up cannot be stopped, so a name server that
never answers holds its thread past `FETCH_SECONDS`. In the event loop's shared
threads it would hold up every other look-up this process makes."""


async def _look_up(host: str) -> list[str]:
    found = await asyncio.get_running_loop().run_in_executor(
        _look_ups, partial(socket.getaddrinfo, host, 443, type=socket.SOCK_STREAM)
    )
    return [str(sockaddr[0]) for *_, sockaddr in found]


async def fetch_document(
    client_id: str,
    *,
    look_up: Callable[[str], Awaitable[list[str]]] = _look_up,
    transport: httpx.AsyncBaseTransport | None = None,
) -> bytes:
    """The document at `client_id`, as the module's docstring says. Raises
    `ClientUnreadable`, and nothing else, whatever the other side does."""
    if not is_client_id(client_id):
        raise ClientUnreadable("not an address a client may have")
    host = urlsplit(client_id).hostname or ""
    try:
        async with (
            asyncio.timeout(FETCH_SECONDS),
            # No proxy, netrc or certificate taken from the environment.
            httpx.AsyncClient(transport=transport, trust_env=False, timeout=FETCH_SECONDS) as http,
        ):
            addresses = await look_up(host)
            if not addresses or not all(is_public(a) for a in addresses):
                raise ClientUnreadable("its host is not on the public internet")
            # IPv4 first: a container without IPv6 is still given such addresses.
            addresses.sort(key=lambda address: ":" in address)
            for address in addresses[:-1]:
                try:
                    return await _get(http, client_id, host, address)
                except httpx.ConnectError:
                    continue
            return await _get(http, client_id, host, addresses[-1])
    except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError) as exc:
        raise ClientUnreadable(f"{type(exc).__name__}: {exc}") from None


async def _get(http: httpx.AsyncClient, url: str, host: str, address: str) -> bytes:
    """Fetch `url` from this address of its host's. The address is in the URL
    the connection is made by; the name is in `Host` and is what the
    certificate has to be for (`sni_hostname`)."""
    request = http.build_request(
        "GET",
        httpx.URL(url).copy_with(host=address),
        headers={
            "Host": host,
            "User-Agent": APP_NAME,
            "Accept": "application/json",
            # As it is read: compressed, 10 KB could be any length.
            "Accept-Encoding": "identity",
        },
        extensions={"sni_hostname": host},
    )
    response = await http.send(request, stream=True, follow_redirects=False)
    try:
        if response.status_code != 200:
            raise ClientUnreadable(f"answered {response.status_code}")
        kind = response.headers.get("content-type", "").partition(";")[0].strip().lower()
        if kind != "application/json" and not kind.endswith("+json"):
            raise ClientUnreadable("not JSON")
        body = b""
        async for chunk in response.aiter_raw():
            body += chunk
            if len(body) > DOCUMENT_BYTES:
                raise ClientUnreadable("too long")
        return body
    finally:
        await response.aclose()


def read_document(client_id: str, body: bytes) -> ClientDocument:
    """The document, if it is this client's own and of one that signs in as
    this API has it: with a code, and no secret."""
    try:
        client = ClientDocument.model_validate_json(body)
    except ValueError:
        raise ClientUnreadable("not a client's document") from None
    if client.client_id != client_id:
        raise ClientUnreadable("it describes another client")
    if (
        client.token_endpoint_auth_method != "none"
        or "authorization_code" not in client.grant_types
        or "code" not in client.response_types
    ):
        raise ClientUnreadable("it signs in another way")
    return client


class ClientReader:
    """Reads clients' documents, and keeps the good ones for some minutes, in
    this process."""

    def __init__(self, fetch: Callable[[str], Awaitable[bytes]] = fetch_document):
        self._fetch = fetch
        self._kept: dict[str, tuple[float, ClientDocument]] = {}

    async def read(self, client_id: str) -> ClientDocument | None:
        """None when it cannot be read or is not to be trusted."""
        now = time.monotonic()
        until, client = self._kept.get(client_id, (0.0, None))
        if client is not None and now < until:
            return client
        try:
            client = read_document(client_id, await self._fetch(client_id))
        except ClientUnreadable as exc:
            logger.info("client metadata refused: %.200r: %.200s", client_id, exc)
            return None
        self._kept.pop(client_id, None)
        if len(self._kept) >= KEPT_DOCUMENTS:
            self._kept.pop(next(iter(self._kept)))
        self._kept[client_id] = (now + KEPT_SECONDS, client)
        return client
