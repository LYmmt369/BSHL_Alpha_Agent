import importlib.util
import os
import unittest

from bshl.agent import build_trade_plan
from bshl.fractal import Bar
from bshl.scenario import assess_structure

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def bars_from_closes(closes, spread=0.5):
    return [Bar(f"t{i:03d}", c, c + spread, c - spread, c)
            for i, c in enumerate(closes)]


PULLBACK = [102, 100, 103, 106, 110, 114, 118, 120, 117, 114, 111, 110,
            111, 112]
CONTINUATION = PULLBACK + [115, 118, 121, 122]


def load_calibration_module():
    path = os.path.join(ROOT, "scripts", "calibration_walkforward.py")
    spec = importlib.util.spec_from_file_location("calibration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestNestedStructure(unittest.TestCase):
    def test_inner_reading_inside_segment2(self):
        state = assess_structure(bars_from_closes(PULLBACK),
                                 large_bias="long")
        self.assertIsNotNone(state.inner)
        self.assertEqual(state.inner["direction"], "short")
        self.assertEqual(state.inner["relation"], "opposing")
        # Inner indices are offset into the outer bar series.
        for seg in state.inner["segments"]:
            self.assertGreaterEqual(seg["start_index"], 6)
            self.assertLess(seg["end_index"], len(PULLBACK))

    def test_inner_failure_on_continuation(self):
        state = assess_structure(bars_from_closes(CONTINUATION))
        self.assertEqual(state.phase, "segment3_continuation")
        self.assertIsNotNone(state.inner)
        self.assertEqual(state.inner["phase"], "segment3_failure")

    def test_no_inner_without_structure(self):
        state = assess_structure(
            bars_from_closes([100, 101, 102, 103, 104]))
        self.assertIsNone(state.inner)

    def test_short_slice_does_not_crash(self):
        # Impulse end near the last bar: inner slice too short to read.
        closes = [102, 100, 103, 106, 110, 114, 118, 120, 110, 111]
        state = assess_structure(bars_from_closes(closes))
        self.assertIn(state.phase,
                      ("segment2_pullback", "segment1_impulse",
                       "segment3_continuation", "segment3_failure",
                       "no_structure"))


class TestDualDisplayLevels(unittest.TestCase):
    def test_plan_levels_carry_english_aliases(self):
        large = bars_from_closes(
            [90, 92, 95, 98, 102, 106, 110, 114, 112, 110, 112, 115,
             118, 120, 119, 121])
        small = bars_from_closes(CONTINUATION + [120, 121])
        plan = build_trade_plan(symbol="DEMO", market="crypto_spot",
                                large_bars=large, small_bars=small,
                                equity=10000)
        self.assertIn("AnchorK", plan.levels["anchor"])
        self.assertIn("guard", plan.levels["guard_label"])
        self.assertIn("ignition", plan.levels["ignition_label"])
        self.assertIn("守位 (guard)", plan.invalidation)
        scenario = plan.scenario
        self.assertIn("inner", scenario["state"])


class TestCalibrationWalkForward(unittest.TestCase):
    def test_label_outcome_first_touch(self):
        module = load_calibration_module()
        state = assess_structure(bars_from_closes(PULLBACK))
        up_first = bars_from_closes([115, 118, 121])
        down_first = bars_from_closes([105, 99])
        flat = bars_from_closes([111, 112, 111])
        self.assertEqual(module.label_outcome(state, up_first),
                         "continuation")
        self.assertEqual(module.label_outcome(state, down_first),
                         "reversal")
        self.assertEqual(module.label_outcome(state, flat), "range")

    def test_walk_forward_scores_records(self):
        module = load_calibration_module()
        closes = [100 + (i % 40) - (20 if i % 80 >= 40 else 0)
                  for i in range(400)]
        records = module.walk_forward(bars_from_closes(closes),
                                      symbol="TEST", window=60,
                                      horizon=20, step=20)
        for record in records:
            self.assertAlmostEqual(
                sum(record.probabilities.values()), 1.0, places=6)
            self.assertIsNotNone(record.outcome)


if __name__ == "__main__":
    unittest.main()
