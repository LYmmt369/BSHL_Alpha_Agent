# Changelog

## 1.0.0 — 2026-12-17

First clean release of BSHL: an evidence-first research and trade-readiness
toolkit built around multi-timeframe naked-K top/bottom fractal structure.

- Fractal structure engine (`bshl/fractal.py`): 锚K (AnchorK) swing extreme,
  验K (VerifyK) confirmation close, 回K (RetestK) pullback to the 启位
  (Ignition level), 守位 (Guard level) invalidation, full setup lifecycle,
  multi-timeframe alignment (larger timeframe sets direction/structure,
  smaller timeframe refines entry/exit), Wilder RSI with stock 80/20 and
  crypto 90/10 zones, RSI divergence, hammer-shadow measurement, staged
  sizing plans and a Kelly calculator. Rules are documented in
  `references/fractal_structure_rules.md`.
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
