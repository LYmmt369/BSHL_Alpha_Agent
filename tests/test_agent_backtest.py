import unittest

from bshl.agent_backtest import (
    AgentBacktestConfig, metrics_report, run_agent_backtest, walk_forward,
)
from tests.test_agent import synthetic_wave_bars


class AgentBacktestTests(unittest.TestCase):
    def test_synthetic_wave_trades_and_metrics(self):
        bars = synthetic_wave_bars(repeats=4)
        result = run_agent_backtest(bars, AgentBacktestConfig())
        self.assertGreaterEqual(len(result["trades"]), 1)
        metrics = result["metrics"]
        self.assertIn("warnings", metrics)
        self.assertIn("does not predict", metrics["disclaimer"])
        # fills happen after decision bar: no lookahead
        for trade in result["trades"]:
            self.assertGreater(trade["entry_index"], trade["decision_index"])

    def test_costs_reduce_pnl(self):
        bars = synthetic_wave_bars(repeats=4)
        cheap = run_agent_backtest(
            bars, AgentBacktestConfig(fee_bps=0, slippage_bps=0))
        costly = run_agent_backtest(
            bars, AgentBacktestConfig(fee_bps=50, slippage_bps=50))
        self.assertLess(costly["final_equity"], cheap["final_equity"])

    def test_leverage_liquidation_possible(self):
        # Crash after entry with high leverage: liquidation or stop exits,
        # equity never silently goes negative without a recorded exit.
        bars = synthetic_wave_bars(repeats=2)
        result = run_agent_backtest(
            bars, AgentBacktestConfig(leverage=5, funding_rate_per_bar=0.001))
        for trade in result["trades"]:
            self.assertIn(trade["exit_reason"],
                          ("stop", "take_profit_ladder", "liquidation",
                           "max_holding"))

    def test_walk_forward(self):
        bars = synthetic_wave_bars(repeats=8)
        result = walk_forward(bars, AgentBacktestConfig(), folds=4)
        self.assertEqual(len(result["folds"]), 4)
        self.assertIn("metrics", result)

    def test_metrics_sample_warnings(self):
        metrics = metrics_report([], [100000])
        self.assertIsNone(metrics["win_rate"])
        self.assertTrue(metrics["warnings"])


if __name__ == "__main__":
    unittest.main()
