"""Nested timeframe stack （大小套娃） and timing windows."""

import math
import unittest

from bshl.fractal import Bar
from bshl.nested import nested_timeframe_stack, timing_window


def _bars(count, drift=0.001):
    bars = []
    price = 100.0
    for i in range(count):
        price *= (1 + drift + 0.01 * math.sin(i / 9.0))
        bars.append(Bar(str(i), price, price * 1.01, price * 0.99,
                        price * 1.002))
    return bars


class NestedStackTest(unittest.TestCase):
    def test_full_stack_order_and_roles(self):
        stack = nested_timeframe_stack(_bars(3000))
        names = [l["level"] for l in stack["levels"]]
        self.assertEqual(names, ["yearly", "quarterly", "monthly",
                                 "weekly", "daily"])
        roles = {l["level"]: l["role"] for l in stack["levels"]}
        self.assertEqual(roles["yearly"], "top_context")
        self.assertEqual(roles["quarterly"], "top_context")
        self.assertEqual(roles["daily"], "decision")

    def test_short_history_honest(self):
        stack = nested_timeframe_stack(_bars(400))
        yearly = stack["levels"][0]
        self.assertEqual(yearly["status"], "insufficient_history")
        self.assertIsNone(yearly["momentum"])
        self.assertIn("no structure read is fabricated",
                      yearly["note"])

    def test_alignment_fields(self):
        stack = nested_timeframe_stack(_bars(3000))
        self.assertIn(stack["next_larger_level"],
                      ("weekly", "monthly", "quarterly", "yearly"))
        if stack["alignment_share"] is not None:
            self.assertGreaterEqual(stack["alignment_share"], 0.0)
            self.assertLessEqual(stack["alignment_share"], 1.0)
        self.assertIn("套娃", stack["meaning"])

    def test_refinement_only_label(self):
        stack = nested_timeframe_stack(
            _bars(1000), refinement_bars=_bars(200))
        last = stack["levels"][-1]
        self.assertEqual(last["role"], "refinement_only")
        self.assertIn("never", last["note"])


class TimingWindowTest(unittest.TestCase):
    def test_scales_with_structure(self):
        short = timing_window(structure_bars=6)
        long = timing_window(structure_bars=80)
        self.assertLess(short["validity_bars"], long["validity_bars"])
        self.assertEqual(long["validity_bars"], 30)
        self.assertIn("short window", short["character"])
        self.assertIn("long window", long["character"])
        self.assertLessEqual(short["confirmation_within_bars"],
                             short["validity_bars"])

    def test_invalid_rejected(self):
        for bad in (0, -3, "x", None):
            with self.assertRaises(ValueError):
                timing_window(structure_bars=bad)


if __name__ == "__main__":
    unittest.main()
