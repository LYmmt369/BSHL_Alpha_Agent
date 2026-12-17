import unittest

from bshl.agent import build_trade_plan, load_ohlcv_csv, load_ohlcv_json
from bshl.fractal import Bar, aggregate_bars


def synthetic_wave_bars(repeats=1):
    """Labelled synthetic data: decline, structure-low setup, rise. Mechanics
    fixture only; proves nothing about live markets."""
    rows = []
    base = 0.0
    for _ in range(repeats):
        price = 120 + base
        for _i in range(14):
            rows.append((price, price + 1, price - 3, price - 2))
            price -= 2
        rows.append((92 + base, 93 + base, 88 + base, 90 + base))   # 锚K
        rows.append((90 + base, 97 + base, 89 + base, 96 + base))   # 验K
        rows.append((96 + base, 97 + base, 92.5 + base, 95 + base))  # 回K
        price = 95 + base
        for _i in range(15):
            rows.append((price, price + 6, price - 1, price + 5))
            price += 5
        base += 80.0
    return [Bar(f"t{i:04d}", *row) for i, row in enumerate(rows)]


class LoaderTests(unittest.TestCase):
    def test_csv(self):
        bars = load_ohlcv_csv(
            "timestamp,open,high,low,close,volume\n"
            "2026-01-01,10,11,9,10.5,100\n"
            "2026-01-02,10.5,12,10,11,120\n"
            "2026-01-03,11,12,10.5,11.5,90\n")
        self.assertEqual(len(bars), 3)

    def test_json(self):
        bars = load_ohlcv_json(
            '[{"timestamp":"a","open":10,"high":11,"low":9,"close":10},'
            '{"timestamp":"b","open":10,"high":12,"low":9,"close":11},'
            '{"timestamp":"c","open":11,"high":12,"low":10,"close":11}]')
        self.assertEqual(bars[1].close, 11)

    def test_unsorted_rejected(self):
        with self.assertRaises(ValueError):
            load_ohlcv_csv(
                "timestamp,open,high,low,close\n"
                "2026-01-02,10,11,9,10\n"
                "2026-01-01,10,11,9,10\n"
                "2026-01-03,10,11,9,10\n")

    def test_malformed_rejected(self):
        with self.assertRaises(ValueError):
            load_ohlcv_json('{"not": "a list"}')


class TradePlanTests(unittest.TestCase):
    def setUp(self):
        self.small = synthetic_wave_bars()
        self.large = aggregate_bars(self.small, 5)

    def test_actionable_long_plan(self):
        # Default patience thresholds: conviction is not high enough,
        # so the plan WAITs even with structure + confirmation.
        plan = build_trade_plan(symbol="TEST", market="crypto_contract",
                                large_bars=self.large, small_bars=self.small,
                                equity=100000, leverage=3)
        self.assertEqual(plan.direction, "long")
        self.assertEqual(plan.decision, "WAIT")
        self.assertEqual(plan.status, "watch")
        self.assertEqual(plan.stop_price, 88)
        self.assertLess(plan.entry_zone[0], 93)
        self.assertGreater(plan.entry_zone[1], 93)
        self.assertEqual(len(plan.take_profit_ladder), 3)
        self.assertIn("not a probability", plan.confidence["meaning"])
        self.assertTrue(plan.gann_confluence["evidence"] is not None)

    def test_excess_leverage_blocked(self):
        plan = build_trade_plan(symbol="TEST", market="crypto_contract",
                                large_bars=self.large, small_bars=self.small,
                                equity=100000, leverage=50)
        self.assertEqual(plan.status, "blocked")
        self.assertTrue(plan.blockers)

    def test_no_setup(self):
        flat = [Bar(f"t{i}", 100, 101, 99, 100) for i in range(30)]
        plan = build_trade_plan(symbol="TEST", market="stock",
                                large_bars=aggregate_bars(flat, 5),
                                small_bars=flat, equity=10000)
        self.assertEqual(plan.status, "no_setup")
        self.assertEqual(plan.direction, "none")

    def test_unknown_market_rejected(self):
        with self.assertRaises(ValueError):
            build_trade_plan(symbol="TEST", market="binary_options",
                             large_bars=self.large, small_bars=self.small,
                             equity=10000)


if __name__ == "__main__":
    unittest.main()
