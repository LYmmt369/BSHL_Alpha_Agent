"""Instrument profiles: adaptive, disclosed, bounded."""

import unittest

from bshl.fractal import Bar
from bshl.instrument import (adapt_thresholds, instrument_profile)
from bshl.patience import QualificationThresholds


def _bars(count, spread_pct):
    bars = []
    price = 100.0
    for i in range(count):
        price *= 1.001
        half = price * spread_pct / 200.0
        bars.append(Bar(str(i), price, price + half, price - half,
                        price))
    return bars


class ProfileTest(unittest.TestCase):
    def test_class_costs_by_liquidity(self):
        crypto = instrument_profile(_bars(800, 2.0), "crypto")
        forex = instrument_profile(_bars(800, 2.0), "forex")
        self.assertEqual(crypto["fee_bps_per_side"], 10.0)
        self.assertLess(forex["fee_bps_per_side"],
                        crypto["fee_bps_per_side"])
        self.assertEqual(forex["liquidity_tier"], "deepest")

    def test_high_vol_raises_threshold_shrinks_window(self):
        profile = instrument_profile(_bars(800, 5.0), "crypto")
        self.assertEqual(profile["volatility_regime"], "high")
        self.assertEqual(profile["conviction_threshold_delta"], 0.03)
        self.assertEqual(profile["timing_window_scale"], 0.75)
        adapted, disclosure = adapt_thresholds(
            QualificationThresholds(), profile)
        self.assertAlmostEqual(adapted.min_support_probability, 0.63)
        self.assertEqual(disclosure["delta"], 0.03)

    def test_low_vol_floor(self):
        profile = instrument_profile(_bars(800, 0.4), "forex")
        self.assertEqual(profile["volatility_regime"], "low")
        adapted, _ = adapt_thresholds(
            QualificationThresholds(min_support_probability=0.56),
            profile)
        self.assertEqual(adapted.min_support_probability, 0.55)

    def test_short_history_flagged(self):
        profile = instrument_profile(_bars(100, 2.0), "crypto")
        self.assertTrue(profile["short_history"])

    def test_unknown_class_rejected(self):
        with self.assertRaises(ValueError):
            instrument_profile(_bars(10, 2.0), "bonds")


if __name__ == "__main__":
    unittest.main()
