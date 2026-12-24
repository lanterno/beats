"""Starting, stopping and switching the timer, with everything the app does
besides: the one path for the routes, for a timer an organisation's leave
stops, and for an outside assistant's tools (docs/mcp.md).
"""

import logging
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import Depends

from beats.api.dependencies import CurrentUserId, TimerServiceDep, WebhookRepoDep
from beats.api.routers.webhooks import dispatch_webhook_event
from beats.domain.models import Beat, ExpectedBeat
from beats.domain.services import TimerService, TimerSwitch
from beats.infrastructure.repositories import WebhookRepository

logger = logging.getLogger(__name__)


class TimerActions:
    """One person's timer: `TimerService`'s change, then the webhooks that
    hear of it."""

    def __init__(self, service: TimerService, webhooks: WebhookRepository, user_id: str) -> None:
        self._service = service
        self._webhooks = webhooks
        self._user_id = user_id

    async def start(self, project_id: str, at: datetime | None = None) -> Beat:
        beat = await self._service.start_timer(project_id, at)
        await self._announce("timer.start", beat)
        return beat

    async def stop(self, at: datetime | None = None, expected: ExpectedBeat | None = None) -> Beat:
        beat = await self._service.stop_timer(at, expected=expected)
        await self._announce("timer.stop", beat)
        return beat

    async def switch(self, project_id: str, at: datetime | None = None) -> TimerSwitch:
        """A switch is heard as the stop and the start it is, or as the stop
        alone when the start failed after it."""
        switch = await self._service.switch_timer(project_id, at)
        if switch.stopped is not None:
            await self._announce("timer.stop", switch.stopped)
        if switch.changed and switch.running is not None:
            await self._announce("timer.start", switch.running)
        return switch

    async def _announce(self, event: Literal["timer.start", "timer.stop"], beat: Beat) -> None:
        """Tell the person's webhooks. The timer has changed by now, so what
        goes wrong here is logged: an error would say that it had not."""
        payload: dict[str, Any] = {"project_id": beat.project_id, "beat_id": beat.id}
        try:
            if event == "timer.start":
                project = await self._service.project_repo.get_by_id(beat.project_id)
                payload["project_name"] = project.name
            else:
                payload["duration_minutes"] = int(beat.duration.total_seconds() / 60)
            await dispatch_webhook_event(event, payload, self._webhooks, self._user_id)
        except Exception:
            logger.exception("webhooks were not told of %s", event)


def get_timer_actions(
    user_id: CurrentUserId, service: TimerServiceDep, webhooks: WebhookRepoDep
) -> TimerActions:
    return TimerActions(service, webhooks, user_id)


TimerActionsDep = Annotated[TimerActions, Depends(get_timer_actions)]
