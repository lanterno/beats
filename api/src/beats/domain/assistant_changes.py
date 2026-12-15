"""The person's record of what their assistants changed (docs/mcp.md)."""

import logging

from beats.domain.models import AssistantChange
from beats.domain.ports import ChangeRecorder

logger = logging.getLogger(__name__)


async def write_down(record: ChangeRecorder, change: AssistantChange) -> None:
    """Keep the record of a change. It has been made by now, so a record that
    could not be kept is logged and neither undoes nor fails it."""
    try:
        await record.create(change)
    except Exception:
        logger.exception("a change by an assistant was not recorded: %s", change.action)
