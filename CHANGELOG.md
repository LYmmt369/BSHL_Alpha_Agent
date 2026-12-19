# Changelog

## 2.5.0

- Large-timeframe positioning: primary battlefield is daily and
  above (weekly context, daily three-segment judgement + patience
  gate). Intraday (4h and below) is AI-quant/market-maker territory,
  demoted to entry-point refinement only; the patience gate returns
  WAIT below daily unless an explicit, recorded override is passed
  (`bshl/timeframe_policy.py`).
- Nested timeframe stack （大小套娃） yearly > quarterly > monthly >
  weekly > daily (`bshl/nested.py`): per-level phase/direction/
  momentum （动势）, cross-level alignment as conviction evidence,
  honest `insufficient_history` where bars are too few, and a
  per-plan timing window (validity + confirmation deadline,
  heuristic, scaled from structure size).
- Instrument profiles (`bshl/instrument.py`): not a dead formula —
  fee/slippage by liquidity tier, bounded conviction-threshold and
  timing-window adaptation by volatility regime, short-history
  flag; rules fixed in advance, disclosed in every plan, explicit
  caller thresholds respected.
- Gann and Fibonacci stated everywhere as auxiliary attention
  layers with capped influence, never decisive alone; core logic is
  catching entry/exit from current data and waiting. No guaranteed
  or 100% claims anywhere.
- Validation refocused daily+weekly across 11 markets (6 crypto +
  SPY/QQQ/EURUSD/gold/WTI), broken out by instrument class, same
  frozen criteria. Verdict in docs/BACKTEST_REPORT.md: positive
  expectancy still **not proven**; equity-index and forex daily
  gated pools negative. Calibration 21/22 groups beat uniform.
- Bug fix: degenerate levels （守位 == 启位 on flat bars) are a risk
  blocker in validation instead of a crash.

## 2.4.0

- Frozen-protocol validation of the patience gate
  (`bshl/validation.py`, `scripts/run_validation.py`): gated backtest,
  random-entry Monte Carlo baseline (1,000 runs/group), predeclared
  ablations (gate/Gann/thresholds 0.55/0.60/0.65, all reported),
  bootstrap expectancy CIs, six symbols daily + 4h on Binance public
  data. Verdict published honestly in docs/BACKTEST_REPORT.md: the
  gate improves on the ungated rule pooled but positive expectancy
  is **not proven** under the predeclared criteria (CIs include 0).
- Non-overlapping calibration measurement (horizon 30, step 30) with
  reliability bins in docs/CALIBRATION.md: Brier beats uniform in
  11/12 groups; top-bin forecasts are underconfident.
- Bug fix: backtest simulator and risk-blocker check no longer crash
  when a stop distance is so wide the TP ladder leaves positive
  prices; such plans are skipped/blocked instead.

## 2.3.0

- Patience gate (`bshl/patience.py`): WAIT is now the explicit default
  decision of every trade plan. A setup qualifies only when confirmed
  structure, right-side confirmation, timeframe alignment, scenario
  conviction (supportive probability >= 0.60, margin over reversal
  >= 0.20 by default) and risk gates all pass together. WAIT outputs
  carry watch conditions with exact levels that would change the
  decision. Most of the time there is no qualified opportunity, and
  the plan now says so instead of dressing up a watch item.
- Selectivity quantified: `opportunity_stats` (qualified setups per
  100 bars, waiting time between setups) reported by agent backtest,
  walk-forward and the calibration script.
- Positioning: waiting after judgment, precise strikes at
  high-certainty setups; explicitly not high-frequency trading, not
  gambling, not luck. Patience principle added to the constitution;
  waiting discipline section in the scenario reference.

## 2.2.0

- Nested three-segment reading: outer segment 2/3 now carries an inner
  structure assessment (phase, direction, relation, offset indices).
- Dual-display levels in plan output: 锚K AnchorK / 守位 guard /
  启位 ignition / 验K VerifyK / 回K RetestK.
- Calibration walk-forward script and protocol with first published
  Brier measurement on Binance public data (docs/CALIBRATION.md).
- Real plan-output example (examples/plan_output.md/.json); README
  capability table condensed for mobile reading.
- Commercial boundary and support pages (docs/COMMERCIAL.md,
  SUPPORT.md): MIT scope, honest paid-offering shapes, no return
  promises.

## 2.1.3

- Windows compatibility: explicit UTF-8 encoding on all text file
  reads/writes in tests and scripts (Windows CI was red on Chinese
  example data under the default codepage).
- First-user fixes: QUICKSTART analyze example now runs on bundled
  synthetic data; venv activation and interpreter guidance made
  explicit; package description aligned with the right-side
  structure-probability positioning; Chinese disclaimer aligned with
  the gated live-adapter boundary.

## 2.1.2

- Project renamed to BSHL Alpha Agent (`BSHL_Alpha_Agent`): the
  project is an Agent framework any AI can call; titles, badges,
  clone URLs and package metadata updated accordingly. The
  `SKILL.md` entrypoint filename is retained as the agent-host
  loading convention.

## 2.1.1

- Plain-language terminology throughout the introduction and guides:
  swing-extreme structures are described as low-entry/high-exit
  （低进高出） with structure-low / structure-high setups; the structure
  rules page moved to `references/structure_rules.md`.
- Audit fixes: repaired a garbled character in the Chinese introduction,
  added the scenario-probability capability and Square of 144 to the
  capability table, aligned the Chinese market-scope wording with the
  any-K-line-market positioning, and clarified scenario probabilities
  versus evidence tallies in the disclaimer.

## 2.1.0

- Core reframed around the author's definition: judge the probability
  of the current three-segment structure (impulse, pullback,
  continuation or failure) from the current K-line segment, pinpoint
  swing extremes （锚K/守位/启位）, and position on the right side after
  confirmation. Explicitly not mechanical/programmatic signal trading
  and not left-side top/bottom prediction; backtest demoted to a
  validation tool.
- New `bshl/scenario.py`: three-segment state machine across
  timeframes, competing scenario probabilities (continuation, deep
  pullback then continuation, reversal, range) from disclosed evidence
  weights summing to 1, right-side confirmation triggers
  （验K close beyond 启位 + 回K retest holding), prediction logging and
  Brier/calibration scoring. Probabilities are heuristic estimates,
  not calibrated frequencies or guarantees.
- `build_trade_plan` embeds the scenario assessment and trigger state;
  `actionable_plan` now requires the right-side trigger.
- README/SKILL repositioned; new
  `references/scenario_structure.md`.

## 2.0.1

- Documentation refinement: project introduction and methodology wording polished for clarity and consistency. No functional changes.



## 2.0.0 — 2026-12-17

- Square of 144 (Master Chart) implemented in `bshl/gann.py`:
  documented 12x12 construction, divisions 18/36/48/54/72/90/96/108/
  126/144 on price and time sides, explicit price-per-unit scaling,
  cell numbering, price-time position/confluence measurement, tallied
  in `reversal_window_score` with de-duplication against 144-bar cycle
  hits. Variant choice vs range-squaring and numbered-cell readings
  documented in `references/gann_system.md`; heuristic/unverified.
- Universal platform layer (`bshl/platform.py`): capability
  declaration, `PlatformAdapter` protocol for any exchange/broker,
  declarative `GenericRESTSpec`, CCXT-style unified mapping and row
  normalisation, symbol canonicalisation. No venue lock-in; trading
  still only through `ExecutionGate`.
- Real-data backtest: `scripts/fetch_binance_klines.py` (free public
  Binance klines, no key) and `docs/BACKTEST_REPORT.md` — BTC/ETH
  daily (2022-11→2026-12) and 4h runs at 1x/3x plus walk-forward,
  published with negative results intact (daily −4% to −5%, win rates
  34–36%, zero liquidations; strategy underperformed buy-and-hold).
  No edge is claimed.

BSHL becomes an automated trading Agent skill for any K-line market
(stocks, crypto spot and leveraged contracts, forex, commodities),
drivable by any AI agent or human through a structured plan API.

- Agent layer (`bshl/agent.py`): market-agnostic OHLCV CSV/JSON input
  contract and adapter interface; `build_trade_plan` emits direction,
  entry zone （启位）, stop （守位）, take-profit ladder, invalidation,
  timeframe alignment, Gann confluence and an evidence-tally confidence
  block. No win rate is claimed; confidence is not a probability.
- Gann time-space module (`bshl/gann.py`, `references/gann_system.md`):
  angles/fan with explicit scaling, Square of Nine with explicit
  decimal scale, eighths/thirds, bar and calendar time cycles,
  anniversary dates, price-time squaring, and a disclosed-weight
  reversal-window confluence tally. Documented Gann methods are
  separated from later formalisations and modern heuristics; evidence
  status is stated honestly (weak; heuristic attention layer).
- Risk engine (`bshl/risk.py`, `docs/RISK_AND_LEVERAGE.md`): spot and
  leveraged-contract sizing from a risk budget, isolated-margin
  liquidation estimates with stop-before-liquidation blocking,
  volatility-scaled leverage caps, TP/SL ladders, portfolio heat and
  fee/slippage/funding cost model.
- Execution layer (`bshl/execution.py`): bundled paper-trading venue;
  live execution only as an operator-supplied adapter interface behind
  `ExecutionGate` (dry-run default, kill switch, leverage/notional
  caps, per-order human confirmation token). No credentials in repo.
- Agent backtest (`bshl/agent_backtest.py`): prefix-only signals,
  next-open fills, fees/slippage/funding, intrabar liquidation
  simulation, TP-ladder partial exits, walk-forward stability report,
  metrics with sample-size warnings. Synthetic fixtures are labelled.
- Docs: `docs/AGENT_ARCHITECTURE.md` capability matrix and safety
  constitution; README/SKILL repositioned for agent operation.
- Not financial advice. No profit or win-rate guarantee anywhere.

## 1.0.0 — 2026-12-17

First clean release of BSHL: an evidence-first research and trade-readiness
toolkit built around multi-timeframe naked-K swing-extreme structure structure.

- Swing structure engine (`bshl/fractal.py`): 锚K (AnchorK) swing extreme,
  验K (VerifyK) confirmation close, 回K (RetestK) pullback to the 启位
  (Ignition level), 守位 (Guard level) invalidation, full setup lifecycle,
  multi-timeframe alignment (larger timeframe sets direction/structure,
  smaller timeframe refines entry/exit), Wilder RSI with stock 80/20 and
  crypto 90/10 zones, RSI divergence, hammer-shadow measurement, staged
  sizing plans and a Kelly calculator. Rules are documented in
  `references/structure_rules.md`.
- Research cards with hard gates: missing evidence, stop, risk/reward or
  risk checks block readiness instead of silently passing. Imported cards
  are revalidated, including an `analysis_id` content checksum.
- Deterministic structure analysis on closed bars only (MA, Wilder ATR,
  confirmed pivots), point-in-time backtest simulator with fixed splits,
  pending signals expiring at window boundaries and each signal decision
  evaluated once per bar.
- Local SQLite research journal with append-only decisions/reviews,
  constrained position sizing, export/restore with integrity checks.
- Replay case library and personal-evolution store with strict input
  validation; open positions are never valued from stale outcomes.
- Schemas documented in `schemas/README.md`: `research_card` is produced
  and validated by code; the remaining schemas describe hand-authored
  research documents.
- Not financial advice. No orders are placed, no returns are forecast,
  and no score or structure is a probability of profit.
