"""Timeframe policy: daily-and-above is the primary battlefield."""

import unittest

from bshl.patience import evaluate_patience
from bshl.timeframe_policy import (evaluate_timeframe_policy,
                                   parse_timeframe_minutes)

STRONG = {"continuation": 0.55,
          "deep_pullback_then_continuation": 0.15,
          "reversal": 0.10, "range": 0.20}
RIGHT_SIDE = {"actionable_right_side": True,
              "verify_close_beyond_ignition": True,
              "retest_holding": True, "guard_intact": True}


def _qualified_kwargs(**overrides):
    kwargs = dict(scenario=STRONG, right_side=RIGHT_SIDE, aligned=True,
                  blockers=(), has_structure=True, direction="long",
                  ignition_level=100.0, guard_level=95.0)
    kwargs.update(overrides)
    return kwargs


class ParseTest(unittest.TestCase):
    def test_units(self):
        self.assertEqual(parse_timeframe_minutes("15m"), 15)
        self.assertEqual(parse_timeframe_minutes("4h"), 240)
        self.assertEqual(parse_timeframe_minutes("1d"), 1440)
        self.assertEqual(parse_timeframe_minutes("1w"), 10080)

    def test_unknown_rejected(self):
        for bad in ("daily", "0d", "", "1y", None, 1440):
            with self.assertRaises(ValueError):
                parse_timeframe_minutes(bad)


class PolicyTest(unittest.TestCase):
    def test_daily_and_above_primary(self):
        for tf in ("1d", "3d", "1w", "1M"):
            policy = evaluate_timeframe_policy(tf)
            self.assertTrue(policy["primary"], tf)
            self.assertTrue(policy["allowed"], tf)
            self.assertFalse(policy["refinement_only"], tf)

    def test_intraday_refinement_only(self):
        for tf in ("1m", "15m", "1h", "4h", "12h"):
            policy = evaluate_timeframe_policy(tf)
            self.assertFalse(policy["primary"], tf)
            self.assertFalse(policy["allowed"], tf)
            self.assertTrue(policy["refinement_only"], tf)
            self.assertIn("refinement only", policy["reason"])

    def test_override_recorded(self):
        policy = evaluate_timeframe_policy(
            "4h", allow_intraday_override=True)
        self.assertTrue(policy["allowed"])
        self.assertTrue(policy["override_applied"])
        self.assertFalse(policy["primary"])


class PatienceGateTest(unittest.TestCase):
    def test_daily_can_qualify(self):
        result = evaluate_patience(**_qualified_kwargs())
        self.assertEqual(result["decision"], "QUALIFIED")

    def test_intraday_forced_wait(self):
        result = evaluate_patience(
            **_qualified_kwargs(decision_timeframe="4h"))
        self.assertEqual(result["decision"], "WAIT")
        gate = [c for c in result["checks"]
                if c["gate"] == "timeframe_policy"][0]
        self.assertFalse(gate["passed"])
        self.assertTrue(any("below the primary timeframe" in w
                            for w in result["watch_conditions"]))

    def test_intraday_override_qualifies_and_is_recorded(self):
        result = evaluate_patience(**_qualified_kwargs(
            decision_timeframe="4h", allow_intraday_override=True))
        self.assertEqual(result["decision"], "QUALIFIED")
        self.assertTrue(
            result["timeframe_policy"]["override_applied"])


if __name__ == "__main__":
    unittest.main()
