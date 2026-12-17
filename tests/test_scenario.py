import json
import os
import tempfile
import unittest

from bshl.fractal import Bar, find_bottom_fractals
from bshl.scenario import (
    PredictionRecord, assess_structure, brier_score, calibration_summary,
    log_prediction, right_side_triggers, scenario_probabilities,
)


def bars_from_closes(closes, spread=0.5):
    return [Bar(f"t{i:03d}", c, c + spread, c - spread, c)
            for i, c in enumerate(closes)]


# Impulse 100 -> 120, pullback to ~110 (50% retracement), still holding.
PULLBACK = [102, 100, 103, 106, 110, 114, 118, 120, 117, 114, 111, 110,
            111, 112]
# Same impulse, pullback, then close beyond 120: segment 3 continuation.
CONTINUATION = PULLBACK + [115, 118, 121, 122]
# Impulse then collapse through origin 100: segment 3 failure.
FAILURE = [102, 100, 103, 106, 110, 114, 118, 120, 115, 108, 101, 99, 98]


class TestStructureState(unittest.TestCase):
    def test_segment2_pullback(self):
        state = assess_structure(bars_from_closes(PULLBACK),
                                 large_bias="long")
        self.assertEqual(state.phase, "segment2_pullback")
        self.assertEqual(state.direction, "long")
        self.assertEqual(len(state.segments), 2)
        self.assertAlmostEqual(state.retracement, 0.5, delta=0.06)
        self.assertTrue(state.transitions)

    def test_segment3_continuation(self):
        state = assess_structure(bars_from_closes(CONTINUATION))
        self.assertEqual(state.phase, "segment3_continuation")
        self.assertEqual(len(state.segments), 3)

    def test_segment3_failure(self):
        state = assess_structure(bars_from_closes(FAILURE))
        self.assertEqual(state.phase, "segment3_failure")

    def test_no_structure(self):
        state = assess_structure(bars_from_closes([100, 101, 102, 103, 104]))
        self.assertEqual(state.phase, "no_structure")

    def test_short_mirror(self):
        closes = [200 - c for c in PULLBACK]
        state = assess_structure(bars_from_closes(closes),
                                 large_bias="short")
        self.assertEqual(state.direction, "short")
        self.assertEqual(state.phase, "segment2_pullback")


class TestScenarioProbabilities(unittest.TestCase):
    def _assessment(self, closes=PULLBACK, **kw):
        bias = kw.pop("large_bias", "long")
        state = assess_structure(bars_from_closes(closes), large_bias=bias)
        return scenario_probabilities(state, large_bias=bias, **kw)

    def test_probabilities_sum_to_one(self):
        a = self._assessment(large_bias="long", rsi=55, gann_score=40,
                             volume_ratio=0.7)
        self.assertAlmostEqual(
            sum(s.probability for s in a.scenarios), 1.0, places=9)
        self.assertEqual(a.leading, a.scenarios[0].name)
        for s in a.scenarios:
            self.assertTrue(s.evidence)
            self.assertTrue(s.confirm_trigger)
            self.assertTrue(s.invalidation)

    def test_aligned_pullback_favours_continuation_family(self):
        a = self._assessment(large_bias="long")
        probs = {s.name: s.probability for s in a.scenarios}
        self.assertGreater(
            probs["continuation"]
            + probs["deep_pullback_then_continuation"],
            probs["reversal"])

    def test_failure_favours_reversal(self):
        a = self._assessment(FAILURE, large_bias="none")
        self.assertEqual(a.leading, "reversal")

    def test_opposing_bias_shifts_to_reversal(self):
        aligned = {s.name: s.probability
                   for s in self._assessment(large_bias="long").scenarios}
        opposing = {s.name: s.probability
                    for s in self._assessment(large_bias="short").scenarios}
        self.assertGreater(opposing["reversal"], aligned["reversal"])

    def test_broken_guard_shifts_to_reversal(self):
        intact = {s.name: s.probability
                  for s in self._assessment().scenarios}
        broken = {s.name: s.probability
                  for s in self._assessment(guard_intact=False).scenarios}
        self.assertGreater(broken["reversal"], intact["reversal"])

    def test_invalid_inputs(self):
        state = assess_structure(bars_from_closes(PULLBACK))
        with self.assertRaises(ValueError):
            scenario_probabilities(state, gann_score=101)
        with self.assertRaises(ValueError):
            scenario_probabilities(state, volume_ratio=-1)


class TestRightSideTriggers(unittest.TestCase):
    def test_actionable_only_after_verify_and_retest_hold(self):
        # Bottom 锚K at index1 (low 99.5, 启位 100.5), 验K closes above,
        # 回K retraces to 启位 and closes holding above it.
        closes = [102, 100, 103, 105, 101, 104, 106]
        bars = bars_from_closes(closes)
        setups = [s for s in find_bottom_fractals(bars)
                  if s.anchor_index == 1]
        self.assertTrue(setups)
        trig = right_side_triggers(setups[0], bars)
        self.assertTrue(trig["verify_close_beyond_ignition"])
        self.assertTrue(trig["retest_printed"])
        self.assertTrue(trig["actionable_right_side"])

    def test_pending_is_watch_only(self):
        closes = [105, 103, 100, 101, 102]
        bars = bars_from_closes(closes)
        setups = find_bottom_fractals(bars)
        if setups:
            trig = right_side_triggers(setups[0], bars)
            if not trig["verify_close_beyond_ignition"]:
                self.assertFalse(trig["actionable_right_side"])
                self.assertIn("watch only", trig["meaning"])


class TestCalibration(unittest.TestCase):
    def _record(self, outcome="continuation"):
        return PredictionRecord(
            timestamp="2026-12-17", symbol="TEST",
            phase="segment2_pullback",
            probabilities={"continuation": 0.5,
                           "deep_pullback_then_continuation": 0.25,
                           "reversal": 0.15, "range": 0.1},
            outcome=outcome)

    def test_brier_and_summary(self):
        records = [self._record(), self._record("reversal")]
        score = brier_score(records)
        self.assertGreater(score, 0)
        self.assertLess(score, 0.75 + 0.5)
        summary = calibration_summary(records)
        self.assertEqual(summary["n"], 2)
        self.assertEqual(sum(b["count"] for b in summary["bins"]), 8)

    def test_log_prediction_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "preds.jsonl")
            log_prediction(path, self._record())
            rows = [json.loads(line) for line in open(path, encoding="utf-8")]
            self.assertEqual(rows[0]["outcome"], "continuation")

    def test_record_validation(self):
        with self.assertRaises(ValueError):
            PredictionRecord("t", "S", "p",
                             {"continuation": 0.5,
                              "deep_pullback_then_continuation": 0.2,
                              "reversal": 0.2, "range": 0.2})


if __name__ == "__main__":
    unittest.main()
