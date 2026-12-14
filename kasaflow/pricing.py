"""Token cost calculation from explicitly configured, provider-specific rates."""

from __future__ import annotations

from dataclasses import dataclass

from .config import Settings


@dataclass(frozen=True)
class CostBreakdown:
    input_usd: float
    output_usd: float
    cache_read_usd: float
    reasoning_usd: float

    @property
    def total_usd(self) -> float:
        return round(self.input_usd + self.output_usd, 12)


def compute_cost(
    settings: Settings,
    *,
    input_tokens: int,
    output_tokens: int,
    reasoning_tokens: int = 0,
    cached_tokens: int = 0,
) -> CostBreakdown | None:
    """Return a cost breakdown, or ``None`` when no valid pricing is configured.

    ``input_tokens`` already includes cached tokens and ``output_tokens`` already
    includes reasoning tokens (the convention Sentry documents). The cached and
    reasoning counts are therefore *subsets*: they change the rate applied to part
    of the total and are never added on top of it. ``input_usd`` and ``output_usd``
    include their sub-components, so ``total == input + output`` exactly.
    """
    if not settings.pricing_available:
        return None
    if min(input_tokens, output_tokens, reasoning_tokens, cached_tokens) < 0:
        return None
    in_rate = settings.input_usd_per_million or 0.0
    out_rate = settings.output_usd_per_million or 0.0
    cached_tokens = min(cached_tokens, input_tokens)
    reasoning_tokens = min(reasoning_tokens, output_tokens)
    cached_rate = settings.cached_input_usd_per_million
    cached_rate = in_rate if cached_rate is None else cached_rate

    cache_read = cached_tokens * cached_rate / 1_000_000
    input_cost = (input_tokens - cached_tokens) * in_rate / 1_000_000 + cache_read
    output_cost = output_tokens * out_rate / 1_000_000
    reasoning_cost = reasoning_tokens * out_rate / 1_000_000
    return CostBreakdown(
        input_usd=round(input_cost, 12),
        output_usd=round(output_cost, 12),
        cache_read_usd=round(cache_read, 12),
        reasoning_usd=round(reasoning_cost, 12),
    )
