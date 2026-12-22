"""Calling an address somebody else chose: only on the public internet, and only
the address that was checked (docs/webhooks.md, docs/mcp.md § Signing in).

A name is looked up here, and **every** address it has must be public, so a name
that points at this machine, its network or the cloud's metadata server is not
called. The connection then goes to an address that was checked, never to a
second look-up, which could answer otherwise (DNS rebinding); the name is in
`Host`, and over TLS the certificate still has to be for it.
"""

import asyncio
import ipaddress
import socket
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from typing import Any

import httpx

_GLOBAL_UNICAST_V6 = ipaddress.IPv6Network("2000::/3")
_NAT64 = ipaddress.IPv6Network("64:ff9b::/96")


class NotPublic(Exception):
    """A name with no address, or with one off the public internet. The message
    is for the log."""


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


_look_ups = ThreadPoolExecutor(max_workers=8, thread_name_prefix="public-internet")
"""Threads of their own: a look-up cannot be stopped, so a name server that
never answers holds its thread past any timeout. In the event loop's shared
threads it would hold up every other look-up this process makes."""


async def look_up(host: str, port: int) -> list[str]:
    """Every address the name has, as the system's resolver gives them."""
    found = await asyncio.get_running_loop().run_in_executor(
        _look_ups, partial(socket.getaddrinfo, host, port, type=socket.SOCK_STREAM)
    )
    return [str(sockaddr[0]) for *_, sockaddr in found]


def checked(host: str, addresses: list[str]) -> list[str]:
    """The addresses to try, IPv4 first, since a container without IPv6 is still
    given such addresses. Raises `NotPublic` unless there is one and every one
    is public."""
    if not addresses:
        raise NotPublic(f"{host} has no address")
    if not all(is_public(address) for address in addresses):
        raise NotPublic(f"{host} is not on the public internet")
    return sorted(addresses, key=lambda address: ":" in address)


def pinned(
    http: httpx.AsyncClient, method: str, url: str, host: str, address: str, **kwargs: Any
) -> httpx.Request:
    """A request for `url` that connects to this address of its host's. The
    address is in the URL the connection is made by; the name is in `Host` and
    is what a certificate has to be for (`sni_hostname`)."""
    target = httpx.URL(url)
    headers = {**kwargs.pop("headers", {}), "Host": target.netloc.decode("ascii")}
    return http.build_request(
        method,
        target.copy_with(host=address),
        headers=headers,
        extensions={"sni_hostname": host},
        **kwargs,
    )
