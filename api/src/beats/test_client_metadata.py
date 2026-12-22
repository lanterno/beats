"""Reading a stranger's address: which are called, and how (docs/mcp.md)."""

import asyncio
import json
import socket
import threading
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from beats.auth import client_metadata
from beats.auth.client_metadata import (
    DOCUMENT_BYTES,
    ClientReader,
    ClientUnreadable,
    fetch_document,
    is_client_id,
    read_document,
)
from beats.infrastructure.public_internet import is_public

CLIENT_ID = "https://assistant.example/oauth/client.json"
DOCUMENT = {"client_id": CLIENT_ID, "client_name": "Desk", "redirect_uris": ["https://a.example/"]}


class TestTheAddressRule:
    @pytest.mark.parametrize("address", ["93.184.215.14", "2606:4700::6810:84e5", "::ffff:8.8.8.8"])
    def test_the_public_internet_is_called(self, address):
        assert is_public(address)

    @pytest.mark.parametrize(
        "address",
        [
            "127.0.0.1",
            "0.0.0.0",
            "10.1.2.3",
            "172.16.0.1",
            "192.168.1.1",
            "169.254.169.254",
            "100.64.0.1",
            "198.18.0.1",
            "224.0.0.1",
            "240.0.0.1",
            "255.255.255.255",
            "::",
            "::1",
            "fe80::1%eth0",
            "fd00:ec2::254",
            "fec0::1",
            "ff0e::1",
            "2001:db8::1",
            # The same IPv4 addresses, carried in IPv6.
            "::ffff:127.0.0.1",
            "::ffff:169.254.169.254",
            "::7f00:1",
            "64:ff9b::a9fe:a9fe",
            "64:ff9b::a00:1",
            "64:ff9b:1::a00:1",
            "2002:7f00:1::",
            "2001:0:7f00:1::",
        ],
    )
    def test_nothing_else_is(self, address):
        assert not is_public(address)

    @pytest.mark.parametrize(
        "url",
        [
            "http://assistant.example/client.json",
            "https://assistant.example",
            "https://assistant.example/",
            "https://assistant.example:8443/client.json",
            "https://me@assistant.example/client.json",
            "https://assistant.example/client.json#me",
            "https://assistant.example/a/../client.json",
            "https://assistant.example/a/%2e%2E/client.json",
            "https://assistant.example\\@evil.example/client.json",
            "https://assistant.example/client.json\n",
            "https://assistänt.example/client.json",
            "https://localhost/client.json",
            "https://127.0.0.1/client.json",
            "https://2130706433/client.json",
            "https://[::1]/client.json",
            "https://assistant.example/" + "a" * 1000,
        ],
    )
    def test_an_address_no_client_may_have(self, url):
        assert not is_client_id(url)

    def test_one_a_client_may_have(self):
        assert is_client_id(CLIENT_ID)
        assert is_client_id("https://assistant.example:443/client?v=2")


def _answer(status: int = 200, kind: str = "application/json", **fields) -> httpx.Response:
    """As it comes off a network: not read yet."""
    body = httpx.ByteStream(json.dumps({**DOCUMENT, **fields}).encode())
    return httpx.Response(status, headers={"Content-Type": kind}, stream=body)


def _fetching(*addresses: str, answer=None, seen: list[httpx.Request] | None = None):
    """`fetch_document` with a name that has these addresses, and a network
    that answers `answer`."""
    looked_up = []

    async def look_up(host: str) -> list[str]:
        looked_up.append(host)
        return list(addresses)

    def network(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        result = answer(request) if callable(answer) else answer
        return result or _answer()

    async def fetch(client_id: str = CLIENT_ID) -> bytes:
        body = await fetch_document(
            client_id, look_up=look_up, transport=httpx.MockTransport(network)
        )
        assert looked_up == ["assistant.example"], "looked up once, and never again"
        return body

    return fetch


class TestTheFetch:
    async def test_a_name_server_that_never_answers_holds_up_no_other_look_up(self, monkeypatch):
        let_go = threading.Event()
        monkeypatch.setattr(socket, "getaddrinfo", lambda *_a, **_k: let_go.wait(10) and [])
        monkeypatch.setattr(client_metadata, "FETCH_SECONDS", 0.05)
        # The threads everything else in the process looks names up in.
        asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(max_workers=1))
        try:
            with pytest.raises(ClientUnreadable):
                await fetch_document(CLIENT_ID)
            assert await asyncio.wait_for(asyncio.to_thread(lambda: "free"), timeout=2) == "free"
        finally:
            let_go.set()

    async def test_it_calls_the_address_it_checked_by_the_hosts_name(self):
        seen: list[httpx.Request] = []
        await _fetching("2606:4700::1", "93.184.215.14", seen=seen)()
        (request,) = seen
        # Where the connection goes, and the name TLS has to prove.
        assert str(request.url) == "https://93.184.215.14/oauth/client.json"
        assert request.extensions["sni_hostname"] == "assistant.example"
        assert request.headers["host"] == "assistant.example"
        assert not {"cookie", "authorization"} & set(request.headers)

    async def test_one_address_inside_is_enough_to_call_none(self):
        seen: list[httpx.Request] = []
        with pytest.raises(ClientUnreadable):
            await _fetching("93.184.215.14", "169.254.169.254", seen=seen)()
        assert seen == []

    async def test_an_address_that_does_not_answer_gives_way_to_the_next(self):
        def network(request: httpx.Request) -> httpx.Response | None:
            if request.url.host == "93.184.215.14":
                raise httpx.ConnectError("no route")
            return None

        assert await _fetching("2606:4700::1", "93.184.215.14", answer=network)()

    @pytest.mark.parametrize(
        "answer",
        [
            httpx.Response(302, headers={"Location": "https://assistant.example/other"}),
            _answer(404),
            _answer(kind="text/html"),
            _answer(more="a" * DOCUMENT_BYTES),
        ],
        ids=["redirect", "not found", "not JSON", "too long"],
    )
    async def test_an_answer_it_does_not_take(self, answer):
        seen: list[httpx.Request] = []
        with pytest.raises(ClientUnreadable):
            await _fetching("93.184.215.14", answer=answer, seen=seen)()
        assert len(seen) == 1

    async def test_a_name_with_no_address_is_unreadable(self):
        with pytest.raises(ClientUnreadable):
            await _fetching()()


class TestTheDocument:
    @pytest.mark.parametrize(
        "fields",
        [
            {"client_id": CLIENT_ID + "?other"},
            {"client_name": None},
            {"client_name": " ​\n"},
            {"redirect_uris": []},
            {"token_endpoint_auth_method": "private_key_jwt"},
            {"grant_types": ["client_credentials"]},
        ],
    )
    def test_one_that_is_not_taken(self, fields):
        with pytest.raises(ClientUnreadable):
            read_document(CLIENT_ID, json.dumps({**DOCUMENT, **fields}).encode())

    def test_one_that_is_no_json_or_too_deep(self):
        for body in (b"", b"\xff", b"[]", b"[" * 9000):
            with pytest.raises(ClientUnreadable):
                read_document(CLIENT_ID, body)

    def test_the_name_is_one_plain_short_line(self):
        name = "Claude‮\n\U000e0041 Code " + "x" * 100
        read = read_document(CLIENT_ID, json.dumps({**DOCUMENT, "client_name": name}).encode())
        assert read.client_name.startswith("Claude Code xxx")
        assert len(read.client_name) == 60


async def test_a_good_answer_is_kept_and_a_bad_one_is_not():
    answers = [b"{}", json.dumps(DOCUMENT).encode()]
    fetched = []

    async def fetch(client_id: str) -> bytes:
        fetched.append(client_id)
        return answers.pop(0)

    reader = ClientReader(fetch)
    assert await reader.read(CLIENT_ID) is None
    first, second = await reader.read(CLIENT_ID), await reader.read(CLIENT_ID)
    assert first is second is not None
    assert len(fetched) == 2
