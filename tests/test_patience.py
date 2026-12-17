import unittest

from bshl.agent import build_trade_plan
from bshl.fractal import Bar, aggregate_bars
from bshl.patience import (
    QualificationThresholds, evaluate_patience, opportunity_stats)
from tests.test_agent import synthetic_wave_bars

STRONG = {"continuation": 0.55,
          "deep_pullback_then_continuation": 0.20,
          "reversal": 0.10, "range": 0.15}
WEAK = {"continuation": 0.20,
        "deep_pullback_then_continuation": 0.15,
        "reversal": 0.25, "range": 0.40}
RIGHT_OK = {"verify_close_beyond_ignition": True,
            "retest_printed": True, "retest_holding": True,
            "guard_intact": True, "actionable_right_side": True}
RIGHT_NO = {"verify_close_beyond_ignition": True,
            "retest_printed": False, "retest_holding": False,
            "guard_intact": True, "actionable_right_side": False}


def gate(**kw):
    base = dict(scenario=STRONG, right_side=RIGHT_OK, aligned=True,
                blockers=(), has_structure=True, direction="long",
                ignition_level=93.0, guard_level=88.0)
    base.update(kw)
    return evaluate_patience(**base)


class PatienceGateTests(unittest.TestCase):
    def test_qualified_when_all_gates_pass(self):
        result = gate()
        self.assertTrue(result["qualified"])
        self.assertEqual(result["decision"], "QUALIFIED")
        self.assertEqual(result["watch_conditions"], [])

    def test_wait_is_default_without_structure(self):
        result = evaluate_patience()
        self.assertEqual(result["decision"], "WAIT")
        self.assertTrue(result["watch_conditions"])
        self.assertIn("no position", result["watch_conditions"][-1])

    def test_weak_scenario_conviction_waits(self):
        result = gate(scenario=WEAK)
        self.assertEqual(result["decision"], "WAIT")
        failed = [c["gate"] for c in result["checks"] if not c["passed"]]
        self.assertIn("scenario_support", failed)
        self.assertTrue(any("conviction" in w
                            for w in result["watch_conditions"]))

    def test_unconfirmed_right_side_waits_with_level(self):
        result = gate(right_side=RIGHT_NO)
        self.assertEqual(result["decision"], "WAIT")
        self.assertTrue(any("93" in w and "回K" in w
                            for w in result["watch_conditions"]))

    def test_counter_bias_waits(self):
        self.assertEqual(gate(aligned=False)["decision"], "WAIT")

    def test_risk_blockers_wait(self):
        result = gate(blockers=("leverage above cap",))
        self.assertEqual(result["decision"], "WAIT")
        self.assertTrue(any("leverage" in w
                            for w in result["watch_conditions"]))

    def test_thresholds_validated(self):
        with self.assertRaises(ValueError):
            QualificationThresholds(min_support_probability=1.5)

    def test_plan_defaults_to_wait(self):
        small = synthetic_wave_bars()
        plan = build_trade_plan(
            symbol="TEST", market="crypto_contract",
            large_bars=aggregate_bars(small, 5), small_bars=small,
            equity=100000, leverage=3)
        # Structure + right-side confirmation exist, but scenario
        # conviction is below the strict threshold: WAIT, with reasons.
        self.assertEqual(plan.decision, "WAIT")
        self.assertEqual(plan.status, "watch")
        self.assertTrue(plan.patience["watch_conditions"])

    def test_plan_qualifies_with_explicit_thresholds(self):
        small = synthetic_wave_bars()
        plan = build_trade_plan(
            symbol="TEST", market="crypto_contract",
            large_bars=aggregate_bars(small, 5), small_bars=small,
            equity=100000, leverage=3,
            thresholds=QualificationThresholds(
                min_support_probability=0.30,
                min_margin_over_opposing=0.10))
        self.assertEqual(plan.decision, "QUALIFIED")
        self.assertEqual(plan.status, "actionable_plan")

    def test_no_setup_plan_waits(self):
        flat = [Bar(f"t{i}", 100, 101, 99, 100) for i in range(30)]
        plan = build_trade_plan(
            symbol="TEST", market="stock",
            large_bars=aggregate_bars(flat, 5), small_bars=flat,
            equity=10000)
        self.assertEqual(plan.decision, "WAIT")
        self.assertTrue(plan.patience["watch_conditions"])


class OpportunityStatsTests(unittest.TestCase):
    def test_selectivity_quantified(self):
        stats = opportunity_stats(1000, [100, 300, 650])
        self.assertEqual(stats["qualified_setups"], 3)
        self.assertAlmostEqual(stats["qualified_per_100_bars"], 0.3)
        self.assertEqual(stats["median_wait_bars_between_setups"], 275)
        self.assertEqual(stats["longest_wait_bars"], 350)

    def test_no_setups(self):
        stats = opportunity_stats(500, [])
        self.assertEqual(stats["qualified_setups"], 0)
        self.assertIsNone(stats["median_wait_bars_between_setups"])

    def test_invalid_index_rejected(self):
        with self.assertRaises(ValueError):
            opportunity_stats(100, [100])


if __name__ == "__main__":
    unittest.main()
