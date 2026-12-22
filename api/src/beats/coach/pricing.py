"""The coach's price table: USD per million tokens, by model.

Its own module, apart from the gateway, because two deployments read it: the
public API bills every call with it (`coach/gateway.py`), and the operator's
Capacity page says what the prompt cache saved with it — and the operator
root never imports `beats.settings`, which the gateway does
(docs/backoffice.md § Architecture).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModelPricing:
    """USD per million tokens for one model.

    ``input`` and ``output`` are published list prices, and so are the cache
    rates: a write costs 1.25x input, and a read a tenth of it or less, by
    model (platform.claude.com/docs/en/about-claude/pricing, read 2026-12-22).
    """

    input: float
    output: float
    cache_write: float
    cache_read: float

    @classmethod
    def standard(
        cls, input_rate: float, output_rate: float, *, read_share: float = 0.10
    ) -> ModelPricing:
        return cls(input_rate, output_rate, input_rate * 1.25, input_rate * read_share)


MODEL_PRICING: dict[str, ModelPricing] = {
    "claude-fable-5-2": ModelPricing.standard(8.0, 40.0, read_share=0.025),
    "claude-fable-5-1": ModelPricing.standard(10.0, 50.0, read_share=0.025),
    "claude-opus-5-6": ModelPricing.standard(4.0, 20.0, read_share=0.05),
    "claude-opus-5-5": ModelPricing.standard(4.0, 20.0, read_share=0.05),
    "claude-opus-5": ModelPricing.standard(5.0, 25.0),
    "claude-opus-4-8": ModelPricing.standard(5.0, 25.0),
    "claude-opus-4-7": ModelPricing.standard(5.0, 25.0),
    "claude-sonnet-5-6": ModelPricing.standard(2.0, 10.0, read_share=0.05),
    "claude-sonnet-5-5": ModelPricing.standard(2.0, 10.0, read_share=0.05),
    "claude-sonnet-5": ModelPricing.standard(2.0, 10.0),
    "claude-sonnet-4-6": ModelPricing.standard(3.0, 15.0),
    # Its price past 100,000 tokens of prompt, five times the one below: a row
    # holds one, and the dearer one stops the coach early rather than late.
    "claude-haiku-5-5": ModelPricing.standard(0.5, 2.5),
    "claude-haiku-4-5": ModelPricing.standard(1.0, 5.0),
}

# An unrecognised model bills at the most expensive rate in the table. The
# budget ceiling is the reason: over-estimating a new model stops the coach
# early and visibly, where under-estimating would let it spend past the cap
# with nothing to show it had happened.
UNKNOWN_MODEL_PRICING = ModelPricing.standard(
    max(p.input for p in MODEL_PRICING.values()),
    max(p.output for p in MODEL_PRICING.values()),
)


# A snapshot's day, which an id may end in: `claude-opus-5-5-20261001`.
_DATED = re.compile(r"-\d{8}$")


def pricing_for(model: str) -> ModelPricing:
    """Resolve a model id to its rates, with or without the day it is dated by.

    Nothing else may follow a known id: what would is another model, with a
    price of its own, and its id is no longer than a dated one's.
    """
    known = MODEL_PRICING.get(model) or MODEL_PRICING.get(_DATED.sub("", model))
    if known is not None:
        return known
    logger.warning("No pricing for model %s; billing at the highest known rate", model)
    return UNKNOWN_MODEL_PRICING


def cache_saving_usd(model: str, cache_read: int, cache_write: int) -> float:
    """What the prompt cache saved on one model's tokens, against sending the
    same tokens uncached: each read billed at the read rate instead of input,
    less the premium each write paid over input. Negative when the writes
    cost more than the reads saved."""
    rates = pricing_for(model)
    saved = cache_read * (rates.input - rates.cache_read)
    premium = cache_write * (rates.cache_write - rates.input)
    return (saved - premium) / 1_000_000
