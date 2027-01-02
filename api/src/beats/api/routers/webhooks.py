"""Webhooks API router — CRUD and dispatch for timer event webhooks.

Where a webhook may be sent is docs/webhooks.md: on the public internet alone
unless `WEBHOOKS_TO_PRIVATE_ADDRESSES` says otherwise, checked when it is
registered and again at each delivery, which goes to the address checked.
"""

import asyncio
import http
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from beats import platform_controls
from beats.api.dependencies import (
    CurrentUserId,
    WebhookRepoDep,
)
from beats.auth import account_access
from beats.domain.ceilings import MAX_WEBHOOKS, WebhookLimit
from beats.domain.models import Webhook
from beats.infrastructure import public_internet
from beats.infrastructure.database import Database
from beats.settings import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])

DELIVERY_SECONDS = 10.0
LOOK_UP_SECONDS = 5.0

LookUp = Callable[[str, int], Awaitable[list[str]]]


class CreateWebhookRequest(BaseModel):
    url: str
    events: list[str] = ["timer.start", "timer.stop"]


class WebhookResponse(BaseModel):
    id: str
    url: str
    events: list[str]
    active: bool
    created_at: datetime


async def _webhooks_disabled(user_id: str) -> bool:
    """The operator's per-account switch (`account_limits`): outbound HTTP
    from our servers to arbitrary URLs is ours to answer for. On the account,
    not the webhook, so deleting and re-creating one gets around nothing;
    `Webhook.active` stays what it is, the owner's own flag."""
    access = await account_access.resolve(Database.get_db(), user_id)
    return access.webhooks_disabled


@router.get("/", response_model=list[WebhookResponse])
async def list_webhooks(repo: WebhookRepoDep):
    """List all registered webhooks."""
    webhooks = await repo.list_all()
    return [w.model_dump(mode="json") for w in webhooks]


@router.post("/", status_code=http.HTTPStatus.CREATED, response_model=WebhookResponse)
async def create_webhook(
    request: CreateWebhookRequest, user_id: CurrentUserId, repo: WebhookRepoDep
):
    """Register a new webhook URL."""
    if await _webhooks_disabled(user_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "WEBHOOKS_DISABLED",
                "message": "Webhooks are disabled on this account.",
            },
        )
    if len(await repo.list_all()) >= MAX_WEBHOOKS:
        raise WebhookLimit()
    await _check_address(request.url)
    webhook = Webhook(url=request.url, events=request.events)
    created = await repo.create(webhook)
    return created.model_dump(mode="json")


def _refused(code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail={"code": code, "message": message},
    )


def _host_and_port(url: str) -> tuple[str, int] | None:
    """The host a webhook's URL names and the port it would be called on, or
    None for one that is not an http(s) address of a host."""
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    return parts.hostname, port or (443 if parts.scheme == "https" else 80)


async def _check_address(url: str) -> None:
    """Refuse, in words the person can act on, a URL no delivery would be sent
    to. What the name's addresses are is no secret: anybody can look it up."""
    target = _host_and_port(url)
    if target is None:
        raise _refused("WEBHOOK_URL_INVALID", "A webhook's URL starts with https:// or http://.")
    if settings.webhooks_to_private_addresses:
        return
    host, port = target
    try:
        async with asyncio.timeout(LOOK_UP_SECONDS):
            addresses = await public_internet.look_up(host, port)
        public_internet.checked(host, addresses)
    except OSError, TimeoutError:
        raise _refused("WEBHOOK_HOST_UNKNOWN", f"No address could be found for {host}.") from None
    except public_internet.NotPublic:
        raise _refused(
            "WEBHOOK_ADDRESS_NOT_PUBLIC",
            f"{host} is not on the public internet. Webhooks are sent to public addresses only.",
        ) from None


async def deliver(
    url: str,
    body: dict,
    *,
    to_private: bool,
    look_up: LookUp | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> httpx.Response | None:
    """POST the body to a webhook's URL, and None where it was not sent. Unless
    private addresses are allowed, the host is looked up again, since it may
    have been pointed elsewhere since it was registered, and the connection goes
    to an address that was checked. No redirect is followed.

    The answer's body is never read: it is a stranger's, of any length, and a few
    hundred KB of gzip unpack to more than an instance has memory for."""
    target = _host_and_port(url)
    if target is None:
        return None
    host, port = target
    async with asyncio.timeout(DELIVERY_SECONDS):
        if to_private:
            async with httpx.AsyncClient(transport=transport, timeout=DELIVERY_SECONDS) as http:
                return await _post(http, http.build_request("POST", url, json=body))
        # No proxy taken from the environment: it would look the name up again.
        async with httpx.AsyncClient(
            transport=transport, trust_env=False, timeout=DELIVERY_SECONDS
        ) as http:
            found = await (look_up or public_internet.look_up)(host, port)
            addresses = public_internet.checked(host, found)
            for address in addresses[:-1]:
                try:
                    return await _post(
                        http, public_internet.pinned(http, "POST", url, host, address, json=body)
                    )
                except httpx.ConnectError:
                    continue
            return await _post(
                http, public_internet.pinned(http, "POST", url, host, addresses[-1], json=body)
            )


async def _post(http: httpx.AsyncClient, request: httpx.Request) -> httpx.Response:
    """The status and the headers of the answer, and the connection closed on the rest."""
    response = await http.send(request, stream=True)
    await response.aclose()
    return response


@router.delete("/{webhook_id}")
async def delete_webhook(webhook_id: str, repo: WebhookRepoDep):
    """Delete a webhook by ID."""
    deleted = await repo.delete(webhook_id)
    return {"deleted": deleted}


# Module-level set holding strong references to in-flight webhook
# dispatch tasks. asyncio.create_task only stores a weak reference
# internally — without keeping a strong ref somewhere, Python's GC
# can reap the task mid-execution and the webhook silently never
# fires. The standard pattern (per the asyncio.create_task docs)
# is to track tasks in a set and discard on completion.
_pending_dispatches: set[asyncio.Task] = set()


async def dispatch_webhook_event(
    event: str,
    payload: dict,
    repo: WebhookRepoDep,
    user_id: str,
) -> None:
    """Fire-and-forget webhook dispatch for a timer event.

    The docstring used to claim "fire-and-forget" but the function
    awaited the actual HTTP delivery — so a single slow webhook URL
    could block timer start/stop for up to 10s × N webhooks. Now
    truly fire-and-forget: the repo lookup is awaited (we need the
    webhook list before scheduling), but the HTTP POSTs run in
    detached background tasks. Callers return immediately to the
    user; webhook delivery happens out-of-band.
    """
    # The operator's switch is checked at dispatch too, not only at create:
    # a webhook registered before the switch was thrown must also fall
    # silent. Suspension can be undone; so can this.
    if await _webhooks_disabled(user_id):
        return
    webhooks = await repo.list_by_event(event)
    if not webhooks:
        return
    # The operator's platform-wide pause drops too — there is no outbox to
    # hold a delivery — with one line per event that had somewhere to go,
    # and how many deliveries it lost, so the loss can be counted
    # (docs/backoffice.md § Controls). An event with no webhook lost nothing.
    if await platform_controls.webhooks_paused(Database.get_db()):
        logger.warning(
            "WEBHOOKS_PAUSED_DROPPED event=%s account=%s deliveries=%d",
            event,
            user_id,
            len(webhooks),
        )
        return

    body = {
        "event": event,
        "timestamp": datetime.now(UTC).isoformat(),
        "data": payload,
    }

    async def _send(url: str) -> None:
        try:
            await deliver(url, body, to_private=settings.webhooks_to_private_addresses)
        except public_internet.NotPublic as exc:
            logger.warning("Webhook delivery refused for %s: %s", event, exc)
        except Exception:  # noqa: BLE001
            # The host alone: what follows it is often the key to somebody's channel.
            host, _ = _host_and_port(url) or ("an address with no host", 0)
            logger.warning("Webhook delivery failed for %s to %s", event, host)

    # Detach delivery so the request that triggered the dispatch
    # returns to the user without waiting on each webhook URL's
    # response. Pin task references in _pending_dispatches so the
    # GC doesn't reap them mid-flight — discard on done so the set
    # doesn't grow unboundedly.
    for w in webhooks:
        task = asyncio.create_task(_send(w.url))
        _pending_dispatches.add(task)
        task.add_done_callback(_pending_dispatches.discard)
