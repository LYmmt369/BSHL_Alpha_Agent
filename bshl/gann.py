"""Gann time-space （时空） measurements: angles, Square of Nine, time cycles.

Deterministic geometry only. This module computes where Gann reference
levels and time windows fall; it does not claim they predict reversals.
Every score returned here is a *confluence count* (how many independent
Gann references coincide), explicitly not a probability of a trend change
（变盘）. See references/gann_system.md for documented Gann methods vs
modern reinterpretations, sources, and evidence status.

Implemented, computable pieces:
  - Gann angles / fan from an anchor point with explicit price-per-bar
    scaling (the scaling choice is the caller's and must be disclosed;
    an unscaled "1x1" on raw prices is meaningless across instruments).
  - Square of Nine levels: level(theta) = (sqrt(P) +/- theta/180)^2,
    the standard calculator form; cardinal angles are multiples of 90
    degrees, diagonals offset by 45 degrees.
  - Time-cycle windows in bar counts and calendar days, plus anniversary
    dates of a swing extreme.
  - Price-time squaring check: whether a price move equals elapsed time
    in the caller's scaled units （时空平衡）.
  - Reversal-window confluence scoring combining cycle hits, angle
    proximity and Square-of-Nine proximity with swing structure state
    supplied by the caller. Heuristic, labelled as such.
"""

from dataclasses import dataclass
from datetime import date, timedelta
import math

__all__ = [
    "ANGLE_RATIOS",
    "gann_angle_price",
    "gann_fan",
    "square_of_nine_levels",
    "square_of_nine_angle",
    "TIME_CYCLES_BARS",
    "TIME_CYCLES_DAYS",
    "cycle_windows_bars",
    "cycle_windows_dates",
    "anniversary_dates",
    "price_time_square",
    "eighths_levels",
    "SQUARE_144_DIVISIONS",
    "square_of_144",
    "square_of_144_cell",
    "square_of_144_position",
    "reversal_window_score",
    "ReversalWindow",
]

# (price units, time units) pairs of the classic fan. 1x1 is the balance
# line; steeper ratios rise faster per bar. Names follow Gann convention
# "price x time".
ANGLE_RATIOS = ((8, 1), (4, 1), (3, 1), (2, 1), (1, 1),
                (1, 2), (1, 3), (1, 4), (1, 8))


def _finite(value, name, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be a finite number")
    if positive and value <= 0:
        raise ValueError(f"{name} must be positive")
    return float(value)


def gann_angle_price(anchor_price, bars_elapsed, price_per_bar,
                     ratio=(1, 1), direction="up"):
    """Price on a Gann angle line ``bars_elapsed`` bars after the anchor.

    ``price_per_bar`` is the caller's scaling: how much price one 1x1 step
    covers per bar (common choices: ATR, a fixed fraction of price, or a
    chart-derived unit). The repo does not choose it silently because the
    angle is undefined without it. ``direction`` is "up" (rising support
    fan from a low) or "down" (falling resistance fan from a high).
    """
    anchor_price = _finite(anchor_price, "anchor_price", positive=True)
    price_per_bar = _finite(price_per_bar, "price_per_bar", positive=True)
    if isinstance(bars_elapsed, bool) or not isinstance(bars_elapsed, (int, float)) \
            or not math.isfinite(bars_elapsed) or bars_elapsed < 0:
        raise ValueError("bars_elapsed must be a finite nonnegative number")
    if direction not in ("up", "down"):
        raise ValueError("direction must be 'up' or 'down'")
    try:
        price_units, time_units = ratio
    except (TypeError, ValueError) as exc:
        raise ValueError("ratio must be a (price_units, time_units) pair") from exc
    price_units = _finite(price_units, "ratio price_units", positive=True)
    time_units = _finite(time_units, "ratio time_units", positive=True)
    slope = price_per_bar * price_units / time_units
    move = slope * bars_elapsed
    return anchor_price + move if direction == "up" else anchor_price - move


def gann_fan(anchor_price, bars_elapsed, price_per_bar, direction="up"):
    """All classic fan lines at ``bars_elapsed``: {ratio_label: price}.

    Lines that would be at or below zero are omitted (a fan line through
    negative prices carries no information for positive-price markets).
    """
    out = {}
    for price_units, time_units in ANGLE_RATIOS:
        price = gann_angle_price(anchor_price, bars_elapsed, price_per_bar,
                                 (price_units, time_units), direction)
        if price > 0:
            out[f"{price_units}x{time_units}"] = price
    return out


def square_of_nine_levels(price, degrees=(45, 90, 135, 180, 225, 270, 315, 360),
                          scale=1.0):
    """Square-of-Nine support/resistance levels around ``price``.

    Calculator form: level = (sqrt(scale*P) +/- theta/180)^2 / scale.
    ``scale`` is a free parameter that matters enormously for small
    prices (e.g. FX): the caller must choose, disclose and sensitivity-
    test it; a deterministic convention is scale=10^k putting scale*P
    in [100, 1000). Multiples of 90 degrees are the cardinal cross;
    45-degree offsets are the diagonal cross. Returns
    {"above": [(deg, level), ...], "below": [(deg, level), ...]}.
    Levels at or below zero are omitted.
    """
    price = _finite(price, "price", positive=True)
    scale = _finite(scale, "scale", positive=True)
    root = math.sqrt(scale * price)
    above, below = [], []
    for deg in degrees:
        deg = _finite(deg, "degrees", positive=True)
        step = deg / 180.0
        above.append((deg, (root + step) ** 2 / scale))
        if root - step > 0:
            below.append((deg, (root - step) ** 2 / scale))
    return {"above": above, "below": below}


def eighths_levels(low, high):
    """Gann eighths/thirds of a range: level = low + f*(high-low).

    Documented Gann division of a swing range; the 50% level is the one
    Gann emphasised most. Returns {fraction_label: price}.
    """
    low = _finite(low, "low", positive=True)
    high = _finite(high, "high", positive=True)
    if high <= low:
        raise ValueError("high must be above low")
    fractions = (("1/8", 1/8), ("1/4", 1/4), ("1/3", 1/3), ("3/8", 3/8),
                 ("1/2", 1/2), ("5/8", 5/8), ("2/3", 2/3), ("3/4", 3/4),
                 ("7/8", 7/8))
    return {label: low + f * (high - low) for label, f in fractions}


def square_of_nine_angle(price, reference_price, scale=1.0):
    """Angular distance in degrees between two prices on the Square of Nine.

    Inverse of :func:`square_of_nine_levels`: theta = 180*|sqrt(P)-sqrt(R)|.
    A result near a multiple of 90 (cardinal) or 45 (diagonal) is what
    practitioners call a squared relationship; the measurement itself is
    exact, any reversal meaning is heuristic.
    """
    price = _finite(price, "price", positive=True)
    reference_price = _finite(reference_price, "reference_price", positive=True)
    scale = _finite(scale, "scale", positive=True)
    return 180.0 * abs(math.sqrt(scale * price)
                       - math.sqrt(scale * reference_price))


# Cycle lengths practitioners watch. Bar counts apply to any timeframe;
# calendar cycles are Gann's day-count tradition (90/120/144/180/270/360).
TIME_CYCLES_BARS = (7, 14, 21, 30, 45, 60, 90, 120, 144, 180, 270, 360)
TIME_CYCLES_DAYS = (30, 45, 60, 90, 120, 144, 180, 270, 360, 540, 720)


def cycle_windows_bars(anchor_index, current_index, cycles=TIME_CYCLES_BARS,
                       tolerance=2):
    """Which bar-count cycles from ``anchor_index`` land near ``current_index``.

    Returns a list of dicts {cycle, target_index, distance} for cycles
    whose target is within ``tolerance`` bars of the current bar, nearest
    first. A hit means "a watched cycle completes here", nothing more.
    """
    for name, value in (("anchor_index", anchor_index),
                        ("current_index", current_index),
                        ("tolerance", tolerance)):
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} must be a nonnegative integer")
    hits = []
    for cycle in cycles:
        if isinstance(cycle, bool) or not isinstance(cycle, int) or cycle <= 0:
            raise ValueError("cycles must be positive integers")
        target = anchor_index + cycle
        distance = abs(target - current_index)
        if distance <= tolerance:
            hits.append({"cycle": cycle, "target_index": target,
                         "distance": distance})
    return sorted(hits, key=lambda h: (h["distance"], h["cycle"]))


def cycle_windows_dates(anchor_date, current_date, cycles=TIME_CYCLES_DAYS,
                        tolerance_days=3):
    """Calendar-day cycle hits between two dates. See cycle_windows_bars."""
    if not isinstance(anchor_date, date) or not isinstance(current_date, date):
        raise ValueError("anchor_date and current_date must be dates")
    if isinstance(tolerance_days, bool) or not isinstance(tolerance_days, int) \
            or tolerance_days < 0:
        raise ValueError("tolerance_days must be a nonnegative integer")
    elapsed = (current_date - anchor_date).days
    hits = []
    for cycle in cycles:
        if isinstance(cycle, bool) or not isinstance(cycle, int) or cycle <= 0:
            raise ValueError("cycles must be positive integers")
        distance = abs(elapsed - cycle)
        if distance <= tolerance_days:
            hits.append({"cycle": cycle,
                         "target_date": anchor_date + timedelta(days=cycle),
                         "distance_days": distance})
    return sorted(hits, key=lambda h: (h["distance_days"], h["cycle"]))


def anniversary_dates(anchor_date, years=(1, 2, 3, 5, 7, 10)):
    """Same calendar date in later years (Gann anniversary tradition).

    Feb 29 anchors map to Feb 28 in non-leap years, disclosed here rather
    than silently dropped.
    """
    if not isinstance(anchor_date, date):
        raise ValueError("anchor_date must be a date")
    out = []
    for year_count in years:
        if isinstance(year_count, bool) or not isinstance(year_count, int) \
                or year_count <= 0:
            raise ValueError("years must be positive integers")
        try:
            out.append(anchor_date.replace(year=anchor_date.year + year_count))
        except ValueError:  # Feb 29 -> Feb 28
            out.append(anchor_date.replace(year=anchor_date.year + year_count,
                                           day=28))
    return out


def price_time_square(price_move, bars_elapsed, price_per_bar, tolerance=0.05):
    """Price-time squaring （时空平衡） check in caller-scaled units.

    Squared when |price_move| equals bars_elapsed * price_per_bar within
    ``tolerance`` (relative). Returns the ratio and the boolean; the
    scaling choice is the caller's and must be disclosed with any use.
    """
    price_move = _finite(price_move, "price_move")
    price_per_bar = _finite(price_per_bar, "price_per_bar", positive=True)
    tolerance = _finite(tolerance, "tolerance")
    if tolerance < 0:
        raise ValueError("tolerance must be nonnegative")
    if isinstance(bars_elapsed, bool) or not isinstance(bars_elapsed, (int, float)) \
            or not math.isfinite(bars_elapsed) or bars_elapsed <= 0:
        raise ValueError("bars_elapsed must be positive")
    expected = bars_elapsed * price_per_bar
    ratio = abs(price_move) / expected
    return {"ratio": ratio, "squared": abs(ratio - 1.0) <= tolerance,
            "expected_move": expected}


# Square of 144 (Master Chart): 12x12 grid, 144 units per side. The
# watched divisions combine twelfths (12-unit grid lines: 36/48/72/96/
# 108/144 = quarter/third/half/two-thirds/three-quarters/full) with odd
# eighths (18/54/90/126). Same counts apply on price and time sides.
SQUARE_144_DIVISIONS = (18, 36, 48, 54, 72, 90, 96, 108, 126, 144)
SQUARE_144_GRID_STEP = 12


def square_of_144_cell(number):
    """(column, row) of a numbered cell in the 12x12 Master Chart.

    Documented numbering: columns of 12 counted from the bottom, left
    to right (bottom row 1,13,...,133; top row 12,24,...,144). The two
    diagonals are 1,14,...,144 (+13) and 12,23,...,133 (+11).
    Columns/rows are 1-based.
    """
    if isinstance(number, bool) or not isinstance(number, int) \
            or not 1 <= number <= 144:
        raise ValueError("number must be an integer in 1..144")
    column = (number - 1) // 12 + 1
    row = (number - 1) % 12 + 1
    return column, row


def square_of_144(anchor_price, price_per_unit, direction="up",
                  divisions=SQUARE_144_DIVISIONS):
    """Price levels of the Square of 144 from a swing anchor.

    Variant implemented (the most documented construction): anchor at
    count 0, far side at 144 units, level(division) = anchor +/-
    division * price_per_unit, identical division counts on the time
    side. ``price_per_unit`` is the caller's explicit scaling (e.g.
    swing range / 144, ATR-derived, or a round point value); without
    it the square is undefined, so it is never chosen silently.
    ``direction`` "up" squares upward from a low, "down" from a high.
    Levels at or below zero are omitted. Returns
    {"price_levels": {division: price}, "time_divisions": tuple,
     "far_side_price": price or None}.
    """
    anchor_price = _finite(anchor_price, "anchor_price", positive=True)
    price_per_unit = _finite(price_per_unit, "price_per_unit", positive=True)
    if direction not in ("up", "down"):
        raise ValueError("direction must be 'up' or 'down'")
    sign = 1.0 if direction == "up" else -1.0
    levels = {}
    for division in divisions:
        if isinstance(division, bool) or not isinstance(division, int) \
                or division <= 0:
            raise ValueError("divisions must be positive integers")
        level = anchor_price + sign * division * price_per_unit
        if level > 0:
            levels[division] = level
    far = anchor_price + sign * 144 * price_per_unit
    return {"price_levels": levels,
            "time_divisions": tuple(divisions),
            "far_side_price": far if far > 0 else None}


def square_of_144_position(anchor_price, price_per_unit, current_price,
                           bars_elapsed, direction="up", bars_per_unit=1,
                           tolerance_units=2.0):
    """Where price/time currently sit inside the Square of 144.

    Returns price_units and time_units elapsed from the anchor, the
    nearest watched division on each side with distances, whether both
    sides sit on a division within ``tolerance_units`` (price-time
    confluence), whether price_units ~= time_units (squared, the 1x1
    diagonal of the square), and the current 12-unit section on each
    side. Heuristic attention measurement only; see
    references/gann_system.md for variant choice and evidence status.
    """
    anchor_price = _finite(anchor_price, "anchor_price", positive=True)
    price_per_unit = _finite(price_per_unit, "price_per_unit", positive=True)
    current_price = _finite(current_price, "current_price", positive=True)
    tolerance_units = _finite(tolerance_units, "tolerance_units")
    if tolerance_units < 0:
        raise ValueError("tolerance_units must be nonnegative")
    if direction not in ("up", "down"):
        raise ValueError("direction must be 'up' or 'down'")
    if isinstance(bars_elapsed, bool) \
            or not isinstance(bars_elapsed, (int, float)) \
            or not math.isfinite(bars_elapsed) or bars_elapsed < 0:
        raise ValueError("bars_elapsed must be a finite nonnegative number")
    if isinstance(bars_per_unit, bool) \
            or not isinstance(bars_per_unit, (int, float)) \
            or not math.isfinite(bars_per_unit) or bars_per_unit <= 0:
        raise ValueError("bars_per_unit must be positive")
    move = (current_price - anchor_price) if direction == "up" \
        else (anchor_price - current_price)
    price_units = move / price_per_unit
    time_units = bars_elapsed / bars_per_unit

    def nearest(units):
        division = min(SQUARE_144_DIVISIONS, key=lambda d: abs(d - units))
        return division, abs(division - units)

    price_division, price_distance = nearest(price_units)
    time_division, time_distance = nearest(time_units)
    return {
        "price_units": price_units,
        "time_units": time_units,
        "nearest_price_division": price_division,
        "price_distance_units": price_distance,
        "nearest_time_division": time_division,
        "time_distance_units": time_distance,
        "price_on_division": price_distance <= tolerance_units,
        "time_on_division": time_distance <= tolerance_units,
        "confluence": price_distance <= tolerance_units
        and time_distance <= tolerance_units,
        "squared": abs(price_units - time_units) <= tolerance_units,
        "price_section": int(price_units // SQUARE_144_GRID_STEP) + 1
        if price_units >= 0 else 0,
        "time_section": int(time_units // SQUARE_144_GRID_STEP) + 1,
        "beyond_square": price_units > 144 or time_units > 144,
        "meaning": "Square-of-144 position; heuristic attention "
                   "measurement, not a reversal probability",
    }


@dataclass(frozen=True)
class ReversalWindow:
    """Confluence summary for one bar. ``score`` is 0-100 heuristic weight,
    NOT a probability of reversal. ``evidence`` lists every contributor so
    a human or agent can audit why the window was flagged."""
    score: float
    evidence: tuple
    label: str  # "none" | "watch" | "elevated" (heuristic bands)


def reversal_window_score(*, cycle_hits=(), angle_distance_pct=None,
                          square9_angle_deg=None, fractal_confirmed=False,
                          timeframe_aligned=False, square144=None):
    """Combine Gann references into one auditable confluence score.

    Weights are disclosed constants, chosen for transparency, not fitted
    to data: each distinct cycle hit 15 (cap 45), price within 0.5% of a
    fan line 20 (within 1.5%: 10), Square-of-Nine angle within 5 degrees
    of a cardinal/diagonal 15 (within 12: 8), Square-of-144 price-time
    division confluence 15 (one side only: 8; a 144 time division that
    merely repeats a 144 cycle hit earns the one-side rate, de-duplicated
    by family), confirmed swing structure 10, larger-timeframe
    alignment 10. The label bands are heuristic.
    Nothing here has been validated as a reversal predictor by this repo.
    """
    score = 0.0
    evidence = []
    distinct_cycles = sorted({hit["cycle"] for hit in cycle_hits})
    if distinct_cycles:
        points = min(45.0, 15.0 * len(distinct_cycles))
        score += points
        evidence.append(f"time cycles completing: {distinct_cycles} (+{points:g})")
    if angle_distance_pct is not None:
        distance = _finite(angle_distance_pct, "angle_distance_pct")
        if distance < 0:
            raise ValueError("angle_distance_pct must be nonnegative")
        if distance <= 0.5:
            score += 20.0
            evidence.append(f"price within {distance:.2f}% of a Gann fan line (+20)")
        elif distance <= 1.5:
            score += 10.0
            evidence.append(f"price within {distance:.2f}% of a Gann fan line (+10)")
    if square9_angle_deg is not None:
        angle = _finite(square9_angle_deg, "square9_angle_deg")
        remainder = angle % 45.0
        offset = min(remainder, 45.0 - remainder)
        if offset <= 5.0:
            score += 15.0
            evidence.append(
                f"Square-of-Nine angle {angle:.1f}deg near cardinal/diagonal (+15)")
        elif offset <= 12.0:
            score += 8.0
            evidence.append(
                f"Square-of-Nine angle {angle:.1f}deg near cardinal/diagonal (+8)")
    if square144 is not None:
        if not isinstance(square144, dict) \
                or "confluence" not in square144:
            raise ValueError("square144 must be a square_of_144_position dict")
        if square144["confluence"]:
            repeated = square144.get("nearest_time_division") == 144 \
                and 144 in distinct_cycles
            points = 8.0 if repeated else 15.0
            score += points
            evidence.append(
                "Square-of-144 price/time divisions coincide "
                f"(price {square144['nearest_price_division']}, "
                f"time {square144['nearest_time_division']})"
                + ("; 144 time fact already counted as cycle, "
                   "de-duplicated" if repeated else "")
                + f" (+{points:g})")
        elif square144.get("price_on_division") \
                or square144.get("time_on_division"):
            score += 8.0
            side = "price" if square144.get("price_on_division") else "time"
            evidence.append(
                f"Square-of-144 {side} side on a division (+8)")
    if fractal_confirmed:
        score += 10.0
        evidence.append("swing structure confirmed 验K (VerifyK) (+10)")
    if timeframe_aligned:
        score += 10.0
        evidence.append("larger-timeframe alignment (+10)")
    score = min(100.0, score)
    label = "elevated" if score >= 55 else "watch" if score >= 30 else "none"
    return ReversalWindow(score=score, evidence=tuple(evidence), label=label)
