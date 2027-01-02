"""Delivering a webhook: which addresses are called, and how (docs/webhooks.md).
Registering one is `TestWebhooksAPI`'s, over HTTP."""

import json

import httpx
import pytest

from beats.api.routers.webhooks import deliver
from beats.infrastructure.public_internet import NotPublic

URL = "https://hooks.example:8443/in?key=abc"
BODY = {"event": "timer.start", "data": {"project_id": "p1"}}


def _answering(*addresses: str):
    asked: list[str] = []

    async def look_up(host: str, _port: int) -> list[str]:
        asked.append(host)
        return list(addresses)

    return look_up, asked


def _recording(seen: list[httpx.Request], answer: httpx.Response | None = None):
    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return answer or httpx.Response(204)

    return httpx.MockTransport(handle)


class TestDelivery:
    async def test_it_posts_to_the_address_it_checked_by_the_hosts_name(self):
        seen: list[httpx.Request] = []
        look_up, asked = _answering("2606:4700::1", "93.184.215.14")
        await deliver(URL, BODY, to_private=False, look_up=look_up, transport=_recording(seen))
        assert asked == ["hooks.example"], "looked up once, and never again"
        (request,) = seen
        # Where the connection goes, IPv4 first, and the name TLS has to prove.
        assert str(request.url) == "https://93.184.215.14:8443/in?key=abc"
        assert request.headers["host"] == "hooks.example:8443"
        assert request.extensions["sni_hostname"] == "hooks.example"
        assert json.loads(request.content) == BODY

    @pytest.mark.parametrize(
        "addresses",
        [["127.0.0.1"], ["169.254.169.254"], ["::1"], ["93.184.215.14", "10.0.0.5"], []],
    )
    async def test_a_name_pointed_inward_since_it_was_registered_is_not_called(self, addresses):
        """The check at registration holds for that moment only: DNS can say
        otherwise at the delivery."""
        seen: list[httpx.Request] = []
        look_up, _ = _answering(*addresses)
        with pytest.raises(NotPublic):
            await deliver(URL, BODY, to_private=False, look_up=look_up, transport=_recording(seen))
        assert seen == []

    async def test_a_redirect_is_not_followed(self):
        seen: list[httpx.Request] = []
        inward = httpx.Response(307, headers={"location": "http://169.254.169.254/"})
        look_up, _ = _answering("93.184.215.14")
        response = await deliver(
            URL, BODY, to_private=False, look_up=look_up, transport=_recording(seen, inward)
        )
        assert response is not None
        assert response.status_code == 307
        assert len(seen) == 1

    @pytest.mark.parametrize("to_private", [False, True])
    async def test_the_answers_body_is_not_read(self, to_private):
        """It can be of any length: one of 290 KB unpacked to 300 MB in memory."""
        closed: list[bool] = []

        class Endless(httpx.AsyncByteStream):
            async def __aiter__(self):
                raise AssertionError("the body was read")
                yield b""

            async def aclose(self) -> None:
                closed.append(True)

        look_up, _ = _answering("93.184.215.14")
        answer = httpx.Response(200, headers={"content-encoding": "gzip"}, stream=Endless())
        response = await deliver(
            URL, BODY, to_private=to_private, look_up=look_up, transport=_recording([], answer)
        )
        assert response is not None
        assert response.status_code == 200
        assert closed

    async def test_with_private_addresses_allowed_it_is_sent_as_written(self):
        seen: list[httpx.Request] = []

        async def look_up(_host: str, _port: int) -> list[str]:
            raise AssertionError("nothing to check")

        url = "http://192.168.1.20:8123/api/webhook/lights"
        await deliver(url, BODY, to_private=True, look_up=look_up, transport=_recording(seen))
        (request,) = seen
        assert str(request.url) == url
