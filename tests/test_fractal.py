"""Tests for bshl.fractal — 锚K/验K/回K definitions from the author's practical system."""

import unittest

from bshl.fractal import (
    Bar,
    find_bottom_fractals,
    find_top_fractals,
    rsi_zone,
    staged_plan,
    wilder_rsi,
)


def bar(i, o, h, l, c):
    return Bar(str(i), o, h, l, c)


class BottomFractalTest(unittest.TestCase):
    def test_confirmed_and_triggered(self):
        bars = [
            bar(0, 10, 11, 9, 10),
            bar(1, 9, 10, 8, 9),      # 锚K: lowest low 8 (守位), high 10 (启位)
            bar(2, 9, 10.5, 8.5, 10.2),  # 验K: close 10.2 > 启位=10
            bar(3, 10.2, 11, 9.9, 10.8),  # 回K: low retraces to <= 启位
        ]
        setups = find_bottom_fractals(bars)
        self.assertEqual(len(setups), 1)
        s = setups[0]
        self.assertEqual((s.anchor_index, s.guard_level, s.ignition_level), (1, 8, 10))
        self.assertEqual((s.verify_index, s.retest_index), (2, 3))
        self.assertTrue(s.confirmed and s.triggered)
        self.assertEqual(s.risk_distance, 2)

    def test_unconfirmed_when_close_never_above_ignition(self):
        bars = [bar(0, 10, 11, 9, 10), bar(1, 9, 10, 8, 9), bar(2, 9, 9.8, 8.5, 9.5)]
        s = find_bottom_fractals(bars)[0]
        self.assertFalse(s.confirmed)
        self.assertIsNone(s.retest_index)

    def test_new_low_after_confirmation_blocks_trigger(self):
        bars = [
            bar(0, 10, 11, 9, 10),
            bar(1, 9, 10, 8, 9),
            bar(2, 9, 10.5, 8.5, 10.2),  # 验K confirms
            bar(3, 10, 10.2, 7.5, 8),    # breaks 守位: setup invalidated
            bar(4, 8, 9, 7.8, 8.5),
        ]
        s = [s for s in find_bottom_fractals(bars) if s.anchor_index == 1][0]
        self.assertTrue(s.confirmed)
        self.assertFalse(s.triggered)


class TopFractalTest(unittest.TestCase):
    def test_mirror_image(self):
        bars = [
            bar(0, 10, 11, 9, 10),
            bar(1, 11, 12, 10, 11),     # 锚K: highest high 12 (守位), low 10 (启位)
            bar(2, 11, 11.5, 9.5, 9.8),  # 验K: close 9.8 < 启位=10
            bar(3, 9.8, 10.1, 9, 9.5),   # 回K: high retraces to >= 启位
        ]
        s = find_top_fractals(bars)[0]
        self.assertEqual((s.anchor_index, s.guard_level, s.ignition_level), (1, 12, 10))
        self.assertEqual((s.verify_index, s.retest_index), (2, 3))


class RsiTest(unittest.TestCase):
    def test_all_gains_is_100(self):
        closes = list(range(1, 30))
        self.assertEqual(wilder_rsi(closes)[-1], 100.0)

    def test_zones(self):
        self.assertEqual(rsi_zone(85, "stock"), "overbought")
        self.assertEqual(rsi_zone(85, "crypto"), "neutral")
        self.assertEqual(rsi_zone(15, "stock"), "oversold")
        self.assertEqual(rsi_zone(None), "unknown")


class StagedPlanTest(unittest.TestCase):
    def test_weights_sum_to_budget(self):
        for plan in ("aggressive_entry", "aggressive_exit",
                     "conservative_entry_a", "conservative_entry_b"):
            self.assertAlmostEqual(sum(staged_plan(100_000, plan)), 100_000)

    def test_conservative_tranches(self):
        self.assertEqual(staged_plan(100, "conservative_entry_a"),
                         [10.0, 10.0, 20.0, 20.0, 40.0])


if __name__ == "__main__":
    unittest.main()


from bshl.fractal import (aggregate_bars, hammer_shadow, kelly_fraction,
                          large_timeframe_bias, multi_timeframe_setups,
                          prior_fractal_levels, retracement_levels,
                          rsi_divergences)


def bar(i, o, h, l, c):
    return Bar(str(i), o, h, l, c)


class LifecycleTest(unittest.TestCase):
    def test_invalidated_before_confirmation(self):
        bars = [bar(0, 10, 11, 9, 10), bar(1, 9, 10, 8, 9),
                bar(2, 9, 10, 8.5, 9), bar(3, 8, 9, 7, 8)]
        s = find_bottom_fractals(bars)[0]
        self.assertEqual(s.status, "invalidated")
        self.assertEqual(s.invalidated_index, 3)

    def test_stopped_after_trigger(self):
        bars = [bar(0, 10, 11, 9, 10), bar(1, 9, 10, 8, 9.5),
                bar(2, 10, 12, 9.5, 11), bar(3, 10.5, 11, 10, 10.5),
                bar(4, 8, 9, 7, 8)]
        s = find_bottom_fractals(bars)[0]
        self.assertEqual((s.retest_index, s.stopped_index, s.status), (3, 4, "stopped"))

    def test_gap_through_retest_flagged(self):
        bars = [bar(0, 10, 11, 9, 10), bar(1, 9, 10, 8, 9.5),
                bar(2, 10, 12, 9.5, 11), bar(3, 9, 9.5, 8.5, 9)]
        s = find_bottom_fractals(bars)[0]
        self.assertTrue(s.retest_gap_through)

    def test_equal_extremes_not_anchor(self):
        bars = [bar(0, 10, 11, 8, 10), bar(1, 9, 10, 8, 9),
                bar(2, 10, 11, 9, 10)]
        self.assertEqual(find_bottom_fractals(bars), [])


class RsiEdgeTest(unittest.TestCase):
    def test_flat_series_is_neutral_50(self):
        self.assertEqual(wilder_rsi([10.0] * 20)[-1], 50.0)
        self.assertEqual(rsi_zone(50.0), "neutral")

    def test_zone_rejects_out_of_range(self):
        with self.assertRaises(ValueError):
            rsi_zone(101)
        with self.assertRaises(ValueError):
            rsi_zone(float("nan"))

    def test_known_value(self):
        closes = [44, 44.34, 44.09, 43.61, 44.33, 44.83, 45.10, 45.42,
                  45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28]
        self.assertAlmostEqual(wilder_rsi(closes)[14], 72.98, places=1)


class MultiTimeframeTest(unittest.TestCase):
    def test_aggregate_drops_partial(self):
        bars = [bar(i, 10 + i, 11 + i, 9 + i, 10.5 + i) for i in range(7)]
        agg = aggregate_bars(bars, 3)
        self.assertEqual(len(agg), 2)
        self.assertEqual((agg[0].open, agg[0].high, agg[0].low, agg[0].close),
                         (10, 13, 9, 12.5))

    def test_large_bias_filters_small(self):
        large = [bar(0, 10, 11, 9, 10), bar(1, 9, 10, 8, 9.5),
                 bar(2, 10, 12, 9.5, 11), bar(3, 11, 12, 10.5, 11.5)]
        self.assertEqual(large_timeframe_bias(large), "long")
        small = [bar(0, 10, 11, 9, 10), bar(1, 11, 12, 10, 11),
                 bar(2, 10, 11, 9.5, 10)]
        setups = multi_timeframe_setups(large, small)
        tops = [m for m in setups if m.setup.kind == "top"]
        self.assertTrue(tops and not tops[0].aligned)


class MeasurementTest(unittest.TestCase):
    def test_hammer_shadow(self):
        self.assertTrue(hammer_shadow(bar(0, 10, 10.2, 8, 10.1))["lower_hammer"])
        self.assertFalse(hammer_shadow(bar(0, 10, 11, 9.5, 10.5))["lower_hammer"])

    def test_retracement_scheme2(self):
        levels = retracement_levels(100, 0, "scheme2_major")
        self.assertEqual([round(p) for _, _, p in levels], [60, 40, 20])

    def test_kelly_no_edge_no_bet(self):
        self.assertEqual(kelly_fraction(0.5, 1.0), 0.0)

    def test_prior_levels_and_divergence_smoke(self):
        bars = [bar(i, 10, 11, 9, 10) for i in range(5)]
        self.assertIn("top_guard_below", prior_fractal_levels(bars, 10))
        self.assertEqual(rsi_divergences(bars), [])
