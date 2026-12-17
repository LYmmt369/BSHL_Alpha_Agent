import math
import unittest
from datetime import date

from bshl.gann import (
    anniversary_dates, cycle_windows_bars, cycle_windows_dates, gann_angle_price,
    gann_fan, price_time_square, reversal_window_score, square_of_nine_angle,
    square_of_nine_levels,
)


class GannAngleTests(unittest.TestCase):
    def test_1x1_line(self):
        # anchor 100, 1 price unit per bar: 10 bars -> 110
        self.assertEqual(gann_angle_price(100, 10, 1.0), 110.0)

    def test_2x1_twice_as_steep(self):
        self.assertEqual(gann_angle_price(100, 10, 1.0, (2, 1)), 120.0)
        self.assertEqual(gann_angle_price(100, 10, 1.0, (1, 2)), 105.0)

    def test_down_fan(self):
        self.assertEqual(
            gann_angle_price(100, 10, 1.0, (1, 1), "down"), 90.0)

    def test_fan_omits_nonpositive(self):
        fan = gann_fan(10, 100, 1.0, "down")
        self.assertTrue(all(price > 0 for price in fan.values()))
        self.assertNotIn("8x1", fan)

    def test_scaling_required(self):
        with self.assertRaises(ValueError):
            gann_angle_price(100, 10, 0)


class SquareOfNineTests(unittest.TestCase):
    def test_known_values(self):
        # sqrt(100)=10; 180deg -> (10+1)^2=121 above, (10-1)^2=81 below
        levels = square_of_nine_levels(100, degrees=(180,))
        self.assertEqual(levels["above"], [(180.0, 121.0)])
        self.assertEqual(levels["below"], [(180.0, 81.0)])

    def test_360_degrees(self):
        levels = square_of_nine_levels(100, degrees=(360,))
        self.assertEqual(levels["above"][0][1], 144.0)  # (10+2)^2

    def test_angle_inverse(self):
        self.assertAlmostEqual(square_of_nine_angle(121, 100), 180.0)
        self.assertAlmostEqual(square_of_nine_angle(100, 100), 0.0)

    def test_below_omitted_when_root_exhausted(self):
        levels = square_of_nine_levels(1, degrees=(360,))
        self.assertEqual(levels["below"], [])


class CycleTests(unittest.TestCase):
    def test_bar_cycle_hit(self):
        hits = cycle_windows_bars(0, 90)
        self.assertIn(90, [h["cycle"] for h in hits])

    def test_bar_cycle_tolerance(self):
        hits = cycle_windows_bars(0, 92, tolerance=2)
        self.assertIn(90, [h["cycle"] for h in hits])
        self.assertEqual(cycle_windows_bars(0, 95, tolerance=2), [])

    def test_date_cycle_hit(self):
        hits = cycle_windows_dates(date(2026, 1, 1), date(2026, 4, 1))
        self.assertIn(90, [h["cycle"] for h in hits])

    def test_anniversary_leap_day(self):
        dates = anniversary_dates(date(2024, 2, 29), years=(1, 4))
        self.assertEqual(dates[0], date(2025, 2, 28))
        self.assertEqual(dates[1], date(2028, 2, 29))


class SquaringAndScoreTests(unittest.TestCase):
    def test_price_time_square(self):
        result = price_time_square(20, 10, 2.0)
        self.assertTrue(result["squared"])
        self.assertAlmostEqual(result["ratio"], 1.0)
        self.assertFalse(price_time_square(30, 10, 2.0)["squared"])

    def test_score_is_confluence_not_probability(self):
        window = reversal_window_score(
            cycle_hits=[{"cycle": 90}, {"cycle": 144}],
            angle_distance_pct=0.3, square9_angle_deg=178,
            fractal_confirmed=True, timeframe_aligned=True)
        self.assertEqual(window.score, 30 + 20 + 15 + 10 + 10)
        self.assertEqual(window.label, "elevated")
        self.assertTrue(window.evidence)

    def test_score_empty(self):
        window = reversal_window_score()
        self.assertEqual(window.score, 0)
        self.assertEqual(window.label, "none")


if __name__ == "__main__":
    unittest.main()


class SquareOf144Tests(unittest.TestCase):
    def test_cell_numbering(self):
        from bshl.gann import square_of_144_cell
        self.assertEqual(square_of_144_cell(1), (1, 1))
        self.assertEqual(square_of_144_cell(12), (1, 12))
        self.assertEqual(square_of_144_cell(13), (2, 1))
        self.assertEqual(square_of_144_cell(144), (12, 12))
        with self.assertRaises(ValueError):
            square_of_144_cell(145)

    def test_levels_from_anchor(self):
        from bshl.gann import square_of_144
        # anchor 50, 0.25/unit: 72 -> 68, 144 -> 86 (worked example)
        result = square_of_144(50, 0.25)
        self.assertEqual(result["price_levels"][72], 68.0)
        self.assertEqual(result["far_side_price"], 86.0)
        down = square_of_144(50, 0.25, direction="down")
        self.assertEqual(down["price_levels"][72], 32.0)

    def test_position_confluence_and_squared(self):
        from bshl.gann import square_of_144_position
        pos = square_of_144_position(100, 1.0, 172, 72)
        self.assertTrue(pos["confluence"])
        self.assertTrue(pos["squared"])
        self.assertEqual(pos["nearest_price_division"], 72)
        off = square_of_144_position(100, 1.0, 130, 10)
        self.assertFalse(off["confluence"])

    def test_scaling_required(self):
        from bshl.gann import square_of_144
        with self.assertRaises(ValueError):
            square_of_144(100, 0)

    def test_score_integration_and_dedup(self):
        from bshl.gann import square_of_144_position
        pos = square_of_144_position(100, 1.0, 172, 72)
        window = reversal_window_score(square144=pos)
        self.assertEqual(window.score, 15)
        # 144 time division repeating a 144 cycle hit is de-duplicated
        pos144 = square_of_144_position(100, 1.0, 244, 144)
        window = reversal_window_score(cycle_hits=[{"cycle": 144}],
                                       square144=pos144)
        self.assertEqual(window.score, 15 + 8)
