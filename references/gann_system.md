# Gann System / 江恩时空体系

> **Not financial advice. No profit is promised.** Gann references in
> BSHL are a heuristic attention layer: they mark *when and where to
> look*, never direction by themselves and never a probability of
> reversal （变盘）. Direction comes from multi-timeframe naked-K
> structure; any score here is a confluence tally until calibrated
> out-of-sample against random-window base rates.

Research date: 2026-12-17. Full research notes with worked examples
were compiled for this release; sources are listed at the end.

## What is implemented (`bshl/gann.py`)

| Primitive | Function | Status |
|---|---|---|
| Gann angles / fan from an anchor | `gann_angle_price`, `gann_fan` | Documented Gann (courses); slope scaling is caller's |
| Square of Nine levels | `square_of_nine_levels`, `square_of_nine_angle` | Later formalisation (sqrt formula credited to Daniel Ferrera); spiral arithmetic exact, formula approximate off the odd-square diagonal |
| Eighths / thirds / 50% of a range | `eighths_levels` | Documented Gann |
| Time cycles (bar counts + calendar days) | `cycle_windows_bars`, `cycle_windows_dates` | Documented counts; tolerance windows are modern heuristic |
| Anniversary dates | `anniversary_dates` | Documented Gann tradition |
| Price–time squaring （时空平衡） | `price_time_square` | Documented variants; scaling is caller's |
| Square of 144 (Master Chart) | `square_of_144`, `square_of_144_cell`, `square_of_144_position` | Documented Gann grid; division set and scaling are explicit parameters (see below) |
| Reversal-window confluence | `reversal_window_score` | Modern heuristic, weights disclosed in code |

Not implemented, deliberately: astrology / "law of vibration" /
master time factor (unverified folklore), and any exact-day reversal
claim.

## Square of 144: variant choice

Modern Square-of-144 tools disagree: (a) price-time overlay squares
anchored at a swing extreme with 144 units per side, (b) range-squaring
(the swing range itself divided into eighths, 144 kept for time only),
(c) numbered-cell Master Chart readings where cell numbers themselves
are treated as price/time counts. These produce different levels and
cannot all be right.

BSHL implements (a), the most documented construction, because it is
the one Gann's course text describes (12×12 Master Chart, columns of
12 counted from the bottom, second/third/fourth squares ending at
288/432/576) and the one modern chart tools converge on: anchor at
count 0, far side at 144 units, watched divisions
18/36/48/54/72/90/96/108/126/144 (twelfths plus odd eighths) on both
the price and time sides, level = anchor ± division × price_per_unit.
`square_of_144_cell` reproduces the documented numbering (diagonals
1,14,…,144 and 12,23,…,133) for reference. `price_per_unit` and
`bars_per_unit` are explicit caller parameters — swing range/144,
ATR-derived and round-point scalings are all in use and give different
squares; freeze and disclose the choice before evaluation.
`square_of_144_position` reports price/time units elapsed, nearest
divisions, division confluence and price-time squaring （时空平衡）;
`reversal_window_score` tallies it as one auditable evidence item,
de-duplicated against a coincident 144-bar cycle hit. Heuristic and
unverified: disclosed modern tests found Square-of-144 bounce rates
≈50.8% vs ≈50.7% for random levels (see Evidence status).

## The two free parameters that dominate everything

1. **`u` — price units per bar** defining the 1×1 angle. Gann set it
   from chart scale; automation must choose explicitly (ATR-based,
   fraction-of-price, swing-derived). Changing `u` moves every line.
   BSHL never chooses it silently: `gann_price_per_bar` is an input.
2. **`s` — Square-of-Nine decimal scale.** For small prices (FX) the
   level set changes completely with `s`. Deterministic convention:
   `s = 10^k` putting `s·P` in [100, 1000); log it with every signal
   and sensitivity-test it.

Both must be frozen before evaluation, never fitted after the fact.

## Notation trap

Gann/Colby write angles as *time × price* (their 1×2 is steep); most
modern software writes *price × time* (2×1 is steep). BSHL stores the
numeric ratio `(price_units, time_units)`; labels in output follow the
modern price×time convention. Quoted chart degrees (e.g. 63.75°) are
not `atan(ratio)`; compute with the ratio, never degrees.

## Time-space reversal matrix （时空变盘矩阵）

The matrix is the Cartesian product {anchors} × {primitives}: from each
confirmed swing anchor （锚K), project cycle counts, fan lines, Square-
of-Nine levels and squaring dates; cluster hits in time; de-duplicate
correlated hits by family (a 144-bar cycle, a Square-of-144 time line
and a 144 squaring are one fact, not three). Output is direction-
neutral. A window becomes interesting only when naked-K structure
（验K confirmation, timeframe alignment) independently agrees — that
combination is what `reversal_window_score` tallies, with every
contributor listed as evidence.

Anti-lookahead discipline: an anchor is usable only from its
confirmation bar （验K) onward; record that availability with the
signal. Log misses as well as hits, with parameters frozen.

## Evidence status: weak

No peer-reviewed validation of Gann-specific rules was found. General
technical-analysis surveys (Park & Irwin 2007) are mixed and warn about
data snooping. The best disclosed modern tests (PatternsWizard, 2026,
non-peer-reviewed) found Square-of-Nine bounce rates ≈46.9% vs ≈46.5%
for random levels in the same zone, Square-of-144 ≈50.8% vs ≈50.7%
random, and time lines ≈18.3% vs ≈18.1% for random dates — consistent
with many-lines/multiple-comparisons rather than a geometric edge.
Gann's legendary track record is unverified promotional folklore; his
estate was about US$100,000 at death and no audited forecast record
survives. Treat every Gann output accordingly.

## Sources

- Investopedia, Gann indicator overview:
  https://www.investopedia.com/articles/trading/08/gann-indicator.asp
- Colby, Gann summary: https://www.robertwcolby.com/gann.html
- PatternsWizard, Square of Nine test (2026):
  https://patternswizard.com/gann-square-of-nine/
- PatternsWizard, Square of 144 test (2026):
  https://patternswizard.com/gann-square-144/
- The Right Trader, Gann Square of 144 construction:
  https://therighttrader.com/learn/elliott-wave-and-cycles/gann-square-of-144
- Price Is All, Square of 144 price and time (range-squaring variant):
  https://priceisall.com/blog/gann-square-of-144-price-and-time
- Gann time cycles: https://therighttrader.com/learn/elliott-wave-and-cycles/gann-time-cycles
  and https://genianalysis.com/learn/gann-time-cycles/
- Gann books bibliography:
  https://www.gann-trade-secrets.com/wd-gann-books-where-should-you-begin/
- W. D. Gann biography: https://en.wikipedia.org/wiki/William_Delbert_Gann
- MultiCharts Gann fan documentation:
  https://www.multicharts.com/support/base/gann-fan/
- Park & Irwin (2007), technical analysis survey:
  https://onlinelibrary.wiley.com/doi/abs/10.1111/j.1467-6419.2007.00519.x
- LuxAlgo, Gann time cycles & anniversaries:
  https://www.luxalgo.com/library/concept/gann-time-cycles-anniversaries/

Documented Gann core: angles, squaring, eighths/50%, time counts and
anniversaries, Square of 144 Master Chart, swing and risk rules
(books 1923–1949 plus courses). Later formalisation: Square-of-Nine
sqrt formula. Modern heuristics: cardinal-over-diagonal weighting,
ATR scaling, confluence scoring, tolerance windows. Unverified:
vibration/astrology/master-time-factor and the track-record legend.
