import unittest

from bshl.agent_backtest import AgentBacktestConfig, _signals, \
    run_agent_backtest
from bshl.patience import QualificationThresholds
from bshl.validation import (
    bootstrap_expectancy_ci, gated_signals, group_stats,
    random_entry_baseline, run_gated_backtest,
)
from tests.test_agent import synthetic_wave_bars


class ValidationTests(unittest.TestCase):
    def test_gated_signals_are_subset_of_ungated(self):
        bars = synthetic_wave_bars(repeats=6)
        config = AgentBacktestConfig()
        ungated = list(_signals(bars, config))
        gated = list(gated_signals(bars, config))
        for signal in gated:
            self.assertIn(signal, ungated)

    def test_stricter_threshold_never_adds_signals(self):
        bars = synthetic_wave_bars(repeats=6)
        config = AgentBacktestConfig()
        loose = list(gated_signals(
            bars, config,
            QualificationThresholds(min_support_probability=0.55)))
        strict = list(gated_signals(
            bars, config,
            QualificationThresholds(min_support_probability=0.65)))
        self.assertLessEqual(len(strict), len(loose))

    def test_gated_backtest_uses_same_simulator(self):
        bars = synthetic_wave_bars(repeats=6)
        config = AgentBacktestConfig()
        signals = list(gated_signals(bars, config))
        direct = run_agent_backtest(bars, config, signals=signals)
        gated = run_gated_backtest(bars, config)
        self.assertEqual(direct["final_equity"], gated["final_equity"])
        self.assertEqual(len(direct["trades"]), len(gated["trades"]))

    def test_random_baseline_deterministic_and_shaped(self):
        bars = synthetic_wave_bars(repeats=6)
        config = AgentBacktestConfig()
        reference = list(_signals(bars, config))
        self.assertTrue(reference)
        first = random_entry_baseline(bars, config, reference, runs=20)
        second = random_entry_baseline(bars, config, reference, runs=20)
        self.assertEqual(first["expectancies"], second["expectancies"])
        self.assertEqual(first["runs"], 20)
        self.assertLessEqual(first["p5_expectancy"],
                             first["p95_expectancy"])

    def test_bootstrap_ci(self):
        ci = bootstrap_expectancy_ci([10.0] * 50, runs=200)
        self.assertEqual(ci["mean"], 10.0)
        self.assertTrue(ci["excludes_zero"])
        empty = bootstrap_expectancy_ci([])
        self.assertIsNone(empty["mean"])
        self.assertFalse(empty["excludes_zero"])

    def test_group_stats_fields(self):
        bars = synthetic_wave_bars(repeats=6)
        config = AgentBacktestConfig()
        stats = group_stats(run_gated_backtest(bars, config), config)
        for key in ("trades", "win_rate", "expectancy_per_trade",
                    "expectancy_ci95", "profit_factor",
                    "max_drawdown_fraction", "final_equity"):
            self.assertIn(key, stats)


if __name__ == "__main__":
    unittest.main()
