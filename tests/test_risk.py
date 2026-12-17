import unittest

from bshl.risk import (
    RiskLimits, leverage_cap_by_volatility, liquidation_price, plan_position,
    portfolio_heat, round_trip_cost, tp_sl_ladder,
)


class LiquidationTests(unittest.TestCase):
    def test_long_10x(self):
        # 100 * (1 - 0.1 + 0.005) = 90.5
        self.assertAlmostEqual(liquidation_price(100, 10, "long"), 90.5)

    def test_short_10x(self):
        self.assertAlmostEqual(liquidation_price(100, 10, "short"), 109.5)

    def test_spot_long_no_liquidation(self):
        self.assertLessEqual(liquidation_price(100, 1, "long"), 0.5)


class SizingTests(unittest.TestCase):
    def test_risk_budget_sizing(self):
        # equity 100k, 1% risk = 1000, stop distance 5 -> 200 units,
        # but spot cap 25% of equity / 100 = 250, so 200 stands.
        plan = plan_position(equity=100000, entry_price=100, stop_price=95)
        self.assertAlmostEqual(plan.quantity, 200)
        self.assertAlmostEqual(plan.risk_amount, 1000)
        self.assertEqual(plan.blockers, ())
        self.assertIsNone(plan.liquidation_price)

    def test_spot_position_cap(self):
        # tight stop would size huge; spot cap binds at 250 units
        plan = plan_position(equity=100000, entry_price=100, stop_price=99.9)
        self.assertAlmostEqual(plan.quantity, 250)

    def test_leverage_cap_blocker(self):
        plan = plan_position(equity=100000, entry_price=100, stop_price=95,
                             leverage=20)
        self.assertTrue(any("leverage" in b for b in plan.blockers))

    def test_volatility_cap(self):
        self.assertAlmostEqual(leverage_cap_by_volatility(0.05), 2.0)
        self.assertAlmostEqual(leverage_cap_by_volatility(0.001), 5.0)
        self.assertAlmostEqual(leverage_cap_by_volatility(0.5), 1.0)

    def test_liquidation_before_stop_blocked(self):
        # 5x long from 100: liq = 100*(1-0.2+0.005)=80.5; stop 75 is below
        plan = plan_position(equity=100000, entry_price=100, stop_price=75,
                             leverage=5)
        self.assertTrue(any("liquidat" in b for b in plan.blockers))

    def test_wrong_side_stop_rejected(self):
        with self.assertRaises(ValueError):
            plan_position(equity=1000, entry_price=100, stop_price=105)


class LadderAndHeatTests(unittest.TestCase):
    def test_ladder_levels(self):
        ladder = tp_sl_ladder(100, 95, "long")
        self.assertEqual([r["price"] for r in ladder], [105, 110, 115])
        self.assertAlmostEqual(sum(r["exit_fraction"] for r in ladder), 1.0)

    def test_ladder_short(self):
        ladder = tp_sl_ladder(100, 105, "short")
        self.assertEqual([r["price"] for r in ladder], [95, 90, 85])

    def test_ladder_fraction_sum_enforced(self):
        with self.assertRaises(ValueError):
            tp_sl_ladder(100, 95, exit_fractions=(0.5, 0.4, 0.4))

    def test_portfolio_heat(self):
        result = portfolio_heat([1000, 2000], 100000)
        self.assertAlmostEqual(result["heat"], 0.03)
        self.assertTrue(result["within_cap"])
        self.assertFalse(portfolio_heat([10000], 100000)["within_cap"])

    def test_round_trip_cost(self):
        cost = round_trip_cost(10000, fee_bps=5, slippage_bps=5,
                               funding_rate_per_day=0.001, holding_days=10,
                               leverage=5)
        self.assertAlmostEqual(cost["trade_cost"], 20.0)
        self.assertAlmostEqual(cost["funding_cost"], 100.0)
        self.assertAlmostEqual(cost["total_cost"], 120.0)


if __name__ == "__main__":
    unittest.main()
