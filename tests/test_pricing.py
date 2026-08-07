import unittest

from cursor_usage_lens.pricing import estimate_cost_usd


class PricingTests(unittest.TestCase):
    def test_estimates_auto_at_published_rates(self) -> None:
        cost = estimate_cost_usd(
            "auto",
            input_cache_write=1_000_000,
            input_no_cache_write=1_000_000,
            cache_read=1_000_000,
            output_tokens=1_000_000,
        )
        self.assertEqual(cost, 8.75)

    def test_unknown_model_has_no_estimate(self) -> None:
        self.assertIsNone(
            estimate_cost_usd(
                "unknown-model",
                input_cache_write=0,
                input_no_cache_write=1,
                cache_read=0,
                output_tokens=1,
            )
        )

    def test_maps_models_observed_in_cursor_export(self) -> None:
        cases = {
            "cursor-grok-4.5-high-fast": (0, 23.0),
            "gpt-5.6-terra-medium": (1_000_000, 16.7),
            "claude-4-sonnet": (1_000_000, 22.05),
        }
        for model, (cache_write, expected) in cases.items():
            with self.subTest(model=model):
                self.assertAlmostEqual(
                    estimate_cost_usd(
                        model,
                        input_cache_write=cache_write,
                        input_no_cache_write=1_000_000,
                        cache_read=1_000_000,
                        output_tokens=1_000_000,
                    ) or 0,
                    expected,
                )

    def test_refuses_unknown_cache_write_price(self) -> None:
        self.assertIsNone(
            estimate_cost_usd(
                "cursor-grok-4.5-high-fast",
                input_cache_write=1,
                input_no_cache_write=0,
                cache_read=0,
                output_tokens=0,
            )
        )
