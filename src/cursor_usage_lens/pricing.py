from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TokenRates:
    input_per_million: float
    cache_write_per_million: float | None
    cache_read_per_million: float
    output_per_million: float
    source: str


# Official Cursor prices per million tokens, captured from the documentation on
# 2026-08-06. Keys are the exact model identifiers observed in official exports.
PRICING_SOURCE = "https://cursor.com/pt-BR/docs/models-and-pricing"
PRICING_AS_OF = "2026-08-06"
MODEL_RATES: dict[str, TokenRates] = {
    "auto": TokenRates(1.25, 1.25, 0.25, 6.00, "Cursor Auto Cost"),
    "cursor-grok-4.5-high-fast": TokenRates(4.00, None, 1.00, 18.00, "Grok 4.5 (Fast)"),
    "gpt-5.6-terra-medium": TokenRates(2.00, 2.50, 0.20, 12.00, "GPT-5.6 Terra"),
    "claude-4-sonnet": TokenRates(3.00, 3.75, 0.30, 15.00, "Claude 4 Sonnet"),
}


def estimate_cost_usd(
    model: str,
    *,
    input_cache_write: int,
    input_no_cache_write: int,
    cache_read: int,
    output_tokens: int,
) -> float | None:
    rates = MODEL_RATES.get(model.lower())
    if rates is None:
        return None
    if input_cache_write and rates.cache_write_per_million is None:
        return None
    return (
        input_no_cache_write * rates.input_per_million
        + input_cache_write * (rates.cache_write_per_million or 0)
        + cache_read * rates.cache_read_per_million
        + output_tokens * rates.output_per_million
    ) / 1_000_000
