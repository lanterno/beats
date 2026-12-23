"""LLM Gateway — single entry point for all Anthropic calls.

Responsibilities:
  - Prompt-caching via cache_control breakpoints
  - Streaming and non-streaming completions
  - Usage tracking (input/output tokens, cache reads/writes, cost)
  - Per-user monthly cost ceiling enforcement
  - Retries with jitter on transient errors
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
from collections import Counter
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import anthropic
from anthropic.lib.streaming import ParsedMessageStreamEvent
from anthropic.types import ContentBlock, Message

from beats.coach.pricing import pricing_for
from beats.coach.usage import UsageTracker
from beats.domain.exceptions import CoachBusy, CoachNotConfigured, CoachTooMuchToRead
from beats.settings import settings

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
BASE_DELAY_S = 1.0

# The most one call may carry, in bytes of UTF-8. Its price grows with them, and
# whatever a person has a lot of ends up in them. The heaviest honest account tried
# sent 546,000: eight weeks looked up at once, with long notes in Arabic.
MAX_REQUEST_BYTES = 600_000

# How many calls one account may have under way in this process: a chat, a brief
# and a memory rewrite. A month that is nearly spent can be passed by as many.
MAX_AT_ONCE = 3
_under_way: Counter[str] = Counter()


@dataclass
class GatewayResponse:
    content: list[ContentBlock]
    model: str
    input_tokens: int
    output_tokens: int
    cache_creation_input_tokens: int
    cache_read_input_tokens: int
    cost_usd: float
    stop_reason: str | None = None


@dataclass
class CacheSpec:
    """Mark which message indices get cache_control breakpoints."""

    system_cached: bool = True
    cached_turn_indices: list[int] = field(default_factory=list)


def _estimate_cost(
    model: str,
    input_tokens: int,
    output_tokens: int,
    cache_creation: int,
    cache_read: int,
) -> float:
    """Bill one call at the rates for the model that actually served it.

    Always pass the model from the API response rather than the configured
    one: they diverge whenever an alias resolves elsewhere, and the response
    is what was charged. The four counts are apart in it: `input_tokens` is
    the input that was neither read from the cache nor written to it, and
    all of it is billed as input.
    """
    rates = pricing_for(model)
    return (
        input_tokens * rates.input / 1_000_000
        + output_tokens * rates.output / 1_000_000
        + cache_creation * rates.cache_write / 1_000_000
        + cache_read * rates.cache_read / 1_000_000
    )


def configured() -> bool:
    """Whether the coach can run at all: an API key is set."""
    return bool(settings.anthropic_api_key)


def _get_client() -> anthropic.AsyncAnthropic:
    if not configured():
        raise CoachNotConfigured()
    return anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key)


def _apply_cache_control(
    system: str | list[dict[str, Any]],
    messages: list[dict[str, Any]],
    spec: CacheSpec,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Inject cache_control breakpoints per the spec.

    Returns (system_blocks, messages) ready for the API call.
    """
    if isinstance(system, str):
        system_blocks: list[dict[str, Any]] = [{"type": "text", "text": system}]
    else:
        system_blocks = list(system)

    if spec.system_cached and system_blocks:
        system_blocks[-1] = {**system_blocks[-1], "cache_control": {"type": "ephemeral"}}

    msgs = [dict(m) for m in messages]
    for idx in spec.cached_turn_indices:
        if 0 <= idx < len(msgs):
            content = msgs[idx].get("content")
            if isinstance(content, str):
                msgs[idx]["content"] = [
                    {"type": "text", "text": content, "cache_control": {"type": "ephemeral"}}
                ]
            elif isinstance(content, list) and content:
                last = {**content[-1], "cache_control": {"type": "ephemeral"}}
                msgs[idx]["content"] = [*content[:-1], last]

    return system_blocks, msgs


def _request(
    system: str | list[dict[str, Any]],
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None,
    spec: CacheSpec | None,
    max_tokens: int,
) -> dict[str, Any]:
    """What one call sends, refused if it is more than a call may carry."""
    system_blocks, cached_messages = _apply_cache_control(system, messages, spec or CacheSpec())
    kwargs: dict[str, Any] = {
        "model": settings.coach_model,
        "system": system_blocks,
        "messages": cached_messages,
        "max_tokens": max_tokens,
    }
    if tools:
        kwargs["tools"] = tools
    if _size(kwargs) > MAX_REQUEST_BYTES:
        raise CoachTooMuchToRead()
    return kwargs


def _size(kwargs: dict[str, Any]) -> int:
    carried = json.dumps([kwargs["system"], kwargs["messages"]], ensure_ascii=False)
    return len(carried.encode("utf-8", "replace"))


def _tokens(kwargs: dict[str, Any]) -> int:
    """About as many as the model will count, rather more than less."""
    return _size(kwargs) // 3


async def complete(
    *,
    user_id: str,
    system: str | list[dict[str, Any]],
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    cache_spec: CacheSpec | None = None,
    max_tokens: int = 4096,
    purpose: str = "coach",
) -> GatewayResponse:
    """Non-streaming completion with caching, usage tracking, and cost enforcement."""
    # Nothing is awaited between this look and the place being taken.
    if _under_way[user_id] >= MAX_AT_ONCE:
        raise CoachBusy()
    _under_way[user_id] += 1
    try:
        tracker = UsageTracker(user_id)
        await tracker.enforce_budget()
        kwargs = _request(system, messages, tools, cache_spec, max_tokens)
        client = _get_client()

        # Written down before it is made, at the most it should cost: a caller who goes
        # away ends it here, and the model bills it all the same.
        model, tokens = kwargs["model"], _tokens(kwargs)
        row = await tracker.record(
            model=model,
            input_tokens=tokens,
            output_tokens=max_tokens,
            cache_creation=0,
            cache_read=0,
            cost_usd=_estimate_cost(model, tokens, max_tokens, 0, 0),
            purpose=purpose,
        )
        try:
            result = await _ask(client, kwargs)
        except Exception:
            await tracker.drop(row)
            raise
        await tracker.correct(row, result)
        return result
    finally:
        _under_way[user_id] -= 1
        if not _under_way[user_id]:
            del _under_way[user_id]


async def _ask(client: anthropic.AsyncAnthropic, kwargs: dict[str, Any]) -> GatewayResponse:
    """Ask the model, again if it is only out of breath."""
    response: Message | None = None
    for attempt in range(MAX_RETRIES):
        try:
            response = await client.messages.create(**kwargs)
            break
        except anthropic.APIStatusError as exc:
            if exc.status_code in (429, 500, 502, 503, 529) and attempt < MAX_RETRIES - 1:
                delay = BASE_DELAY_S * (2**attempt) + random.uniform(0, 1)
                logger.warning("Anthropic %s, retrying in %.1fs", exc.status_code, delay)
                await asyncio.sleep(delay)
                continue
            raise

    if response is None:
        raise RuntimeError("Anthropic call failed after retries")

    usage = response.usage
    cache_creation = getattr(usage, "cache_creation_input_tokens", 0) or 0
    cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
    cost = _estimate_cost(
        response.model, usage.input_tokens, usage.output_tokens, cache_creation, cache_read
    )

    return GatewayResponse(
        content=list(response.content),
        model=response.model,
        input_tokens=usage.input_tokens,
        output_tokens=usage.output_tokens,
        cache_creation_input_tokens=cache_creation,
        cache_read_input_tokens=cache_read,
        cost_usd=cost,
        stop_reason=response.stop_reason,
    )


async def stream(
    *,
    user_id: str,
    system: str | list[dict[str, Any]],
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    cache_spec: CacheSpec | None = None,
    max_tokens: int = 4096,
    purpose: str = "chat",
) -> AsyncIterator[ParsedMessageStreamEvent[Any]]:
    """Streaming completion. Yields the SDK's high-level stream events
    (TextEvent / CitationEvent / ThinkingEvent / etc.) from
    ``client.messages.stream`` — the parsed wrapper events the stream
    manager iterates, not the raw SSE protocol events; consumers read
    `.text` / `.delta` off them.

    Usage is tracked at the end via the `message_stop` event which carries
    the final usage stats. Nothing uses this yet: before something does, it has
    to write its row first and keep to `MAX_AT_ONCE`, as `complete` does.
    """
    tracker = UsageTracker(user_id)
    await tracker.enforce_budget()
    kwargs = _request(system, messages, tools, cache_spec, max_tokens)
    client = _get_client()

    async with client.messages.stream(**kwargs) as stream_mgr:
        async for event in stream_mgr:
            yield event

        final = await stream_mgr.get_final_message()
        usage = final.usage
        cache_creation = getattr(usage, "cache_creation_input_tokens", 0) or 0
        cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
        cost = _estimate_cost(
            final.model, usage.input_tokens, usage.output_tokens, cache_creation, cache_read
        )
        await tracker.record(
            model=final.model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            cache_creation=cache_creation,
            cache_read=cache_read,
            cost_usd=cost,
            purpose=purpose,
        )
