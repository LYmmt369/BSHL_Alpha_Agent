# Three-segment structure scenarios: probabilistic right-side reading

## Core definition

The method, distilled from the author's hands-on trading experience and
lessons learned, reads the **current** K-line segment and judges the
probability of a **three-segment structure**:

1. **Segment 1 — impulse.** A directional swing between pinpointed
   extremes. The larger timeframe supplies this segment context.
2. **Segment 2 — pullback.** The counter-move that answers segment 1.
   Its depth against segment 1 (23.6% / 38.2% / 50% / 61.8% / 78.6%)
   is primary evidence for what comes next.
3. **Segment 3 — continuation or failure.** Continuation is confirmed
   only by a right-side close beyond the segment 1 end after the
   pullback; failure is a close beyond the segment origin （守位）.

The smaller timeframe pinpoints the swing lowest/highest points
（锚K/守位/启位） inside that context to set entry and exit positions.
One wave is read by switching timeframes: large timeframe determines
structure, small timeframe refines the points.

## What this is not

- **Not mechanical/programmatic signal trading.** No fixed formula fires
  orders. The output is competing scenarios for the probable future
  path, each carrying its evidence, its confirmation trigger and its
  invalidation — judgement support, not an autopilot.
- **Not rigid formula-fitting.** Levels are references read from the
  current structure, not constants to be applied blindly to every
  market and period.
- **Not left-side prediction.** It does not claim to call exact tops or
  bottoms in advance. Positioning happens on the **right side**: after
  验K closes beyond 启位 and 回K retraces and holds, inside a structure
  that has already confirmed itself. Entering before confirmation is
  guessing; the plan stays `watch`.
- **Backtest is a validation tool, not the product.** Historical replay
  checks whether the reading and risk boundaries behave; it does not
  turn the method into a mechanical system, and past replay results
  (currently negative on the published BTC/ETH runs) are reported as-is.

## Scenario probabilities

`bshl.scenario.scenario_probabilities` returns four competing
scenarios — continuation, deep pullback then continuation, reversal,
range — with probabilities that sum to 1. They are heuristic model
estimates: disclosed phase priors adjusted by disclosed evidence
weights (timeframe alignment, retracement depth vs golden levels, RSI
zone/divergence, Gann time-window tally, pullback volume, 守位
integrity), softmax-normalised. Every scenario lists its evidence, the
right-side trigger that would upgrade it, what invalidates it, and the
right-side action it implies.

These numbers are **not calibrated frequencies and not guarantees**.
They earn trust only out-of-sample: log predictions with
`log_prediction`, fill realised outcomes, and score them with
`brier_score` / `calibration_summary`. A uniform forecast scores 0.75;
until logged predictions beat that over a meaningful sample, treat
probability levels as relative ranking, not odds.

## Right-side entry and exit

- Entry window opens only when both triggers have printed: 验K close
  beyond 启位 **and** 回K retest holding 启位 (`right_side_triggers`).
- Stop/invalidation is 守位， the pinpointed segment extreme — the
  structure itself says where it is wrong.
- Exits scale at segment extremes and structure invalidation, ahead of
  the probable path turning, rather than at fixed formula targets.
- Early positioning means acting promptly once confirmation prints,
  inside the confirmed structure — not predicting the extreme itself.

## Implementation

- `bshl/scenario.py` — state machine (`assess_structure`), scenario
  probabilities, right-side triggers, prediction logging and Brier
  calibration.
- `bshl/agent.py` — `build_trade_plan` embeds the scenario assessment
  and trigger state in every plan; `actionable_plan` requires the
  right-side trigger, not merely a printed retest.
- `bshl/fractal.py` — 锚K/验K/回K measurement on closed bars.
- `bshl/gann.py` — time-space confluence as one disclosed evidence
  input to the reversal scenario, never a standalone prediction.

## Nested structure

When the outer reading is in segment 2 or 3, the state also carries an
`inner` three-segment reading of the segment-2 leg itself: its phase,
direction, relation to the outer direction (aligned/opposing), levels
and segment indices offset into the outer bar series. One nesting
level only — deeper subdivision is read by switching timeframe, per
the method. The inner reading is evidence for timing refinement; it
never overrides the outer structure or the right-side gates.

## Waiting discipline （等待纪律）

Judgment is only half the method; waiting after judgment is the other
half. Within any given period, most of the time there is no qualified
trading opportunity. The patience gate (`bshl/patience.py`) makes
WAIT the default decision: a setup qualifies only when confirmed
structure, right-side confirmation （验K close beyond 启位， 回K retest
holding, 守位 intact), larger-timeframe alignment, scenario conviction
(supportive probability and margin over reversal above strict
thresholds) and risk gates all pass together.

A WAIT output must state the watch conditions with levels: the exact
close, retest, alignment change or conviction build that would change
the decision. Selectivity is quantified, not asserted:
`opportunity_stats` reports qualified setups per 100 bars and waiting
time between setups in backtest and calibration reporting. If setups
appear every few bars, the thresholds — not the market — are wrong.
This is not high-frequency trading, not gambling and not luck; it is
waiting for high-certainty structure and striking precisely.
