"""Regression tests for audit items 8 (ATR seed), 9 (backtest split
leakage / repeated callback) and the High-1 analysis_id residual."""
import copy
from datetime import date, datetime, timezone
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

from bshl.backtest import BacktestConfig, SignalSnapshot, TradeSignal, breakout_signal, run_backtest
from bshl.engine import analysis_id_for_card, build_card
from bshl.market import Bar, Dataset, load_dataset
from bshl.structure import atr_minimum_bars, wilder_atr
from bshl.workspace import validate_card

UTC = timezone.utc
ROOT = Path(__file__).resolve().parents[1]
DAYS = [date(2025, 1, 2), date(2025, 1, 3), date(2025, 1, 6), date(2025, 1, 7)]


def backtest_fixture():
    bars = tuple(Bar(datetime(day.year, day.month, day.day, 21, tzinfo=UTC),
        100, 105, 95, 100, 10000, datetime(day.year, day.month, day.day, 21, tzinfo=UTC),
        session_open=datetime(day.year, day.month, day.day, 14, 30, tzinfo=UTC)) for day in DAYS)
    return Dataset(symbol="TEST", source_url="https://example.org/synthetic-fixture",
        data_mode="mock", is_mock=True, bars=bars, session_dates=tuple(DAYS),
        retrieved_at=datetime(2025, 1, 8, tzinfo=UTC))


def backtest_config(**kwargs):
    return BacktestConfig(train_end=DAYS[1], test_start=DAYS[2],
        commission_bps=0, slippage_bps=0, spread_bps=0, **kwargs)


def signal_on_bar_count(count):
    return lambda snapshot: TradeSignal(90, 120, "fixture") if len(snapshot.bars) == count else None


class WilderAtrTests(unittest.TestCase):
    def test_hand_computed_wilder_seed_and_smoothing(self):
        # Bar 0 has no true range (no prior close); its high-low of 1 must
        # not enter the seed. True ranges: bar1 max(1, 1.5, 0.5)=1.5,
        # bar2 max(1.5, 0, 1.5)=1.5, bar3 max(1, 3, 2)=3.
        bars = [SimpleNamespace(high=10, low=9, close=9.5),
                SimpleNamespace(high=11, low=10, close=10.5),
                SimpleNamespace(high=10.5, low=9, close=10),
                SimpleNamespace(high=13, low=12, close=12.5)]
        # First ATR at bar index `period`: needs period+1 bars, seed is the
        # mean of the first `period` true ranges: (1.5+1.5+3)/3 = 2.
        self.assertIsNone(wilder_atr(bars[:3], 3))
        self.assertAlmostEqual(wilder_atr(bars, 3), 2.0)
        # Next true range max(1.5, 0.5, 1)=1.5, Wilder smoothing:
        # ((3-1)*2 + 1.5)/3 = 5.5/3.
        bars.append(SimpleNamespace(high=13, low=11.5, close=12))
        self.assertAlmostEqual(wilder_atr(bars, 3), 5.5 / 3)

    def test_minimum_history_is_period_plus_one_everywhere(self):
        self.assertEqual(atr_minimum_bars(14), 15)
        bars = [SimpleNamespace(high=101, low=99, close=100) for _ in range(14)]
        self.assertIsNone(wilder_atr(bars, 14))
        bars.append(SimpleNamespace(high=101, low=99, close=100))
        self.assertAlmostEqual(wilder_atr(bars, 14), 2.0)
        # The backtest breakout signal uses the same minimum: with
        # atr_period=5 a breakout on the 5th bar cannot signal (no ATR
        # yet); the identical breakout one bar later can.
        config = BacktestConfig(train_end=DAYS[1], test_start=DAYS[2], lookback=2, atr_period=5)
        flat = [Bar(datetime(2025, 1, day, 21, tzinfo=UTC), 100, 100, 99, 100, 10000,
                    datetime(2025, 1, day, 21, tzinfo=UTC)) for day in (2, 3, 6, 7, 8)]
        breakout = Bar(datetime(2025, 1, 9, 21, tzinfo=UTC), 100, 102, 100, 101, 10000,
                       datetime(2025, 1, 9, 21, tzinfo=UTC))
        five = SignalSnapshot("TEST", flat[-1].timestamp, tuple(flat[:4] + [breakout]))
        six = SignalSnapshot("TEST", breakout.timestamp, tuple(flat + [breakout]))
        self.assertIsNone(breakout_signal(five, config))
        self.assertIsNotNone(breakout_signal(six, config))


class BacktestSplitLeakageTests(unittest.TestCase):
    def test_train_period_signal_does_not_fill_at_first_holdout_open(self):
        # Signal decided on the last train bar (2 visible bars, published
        # before test_start). The full window may fill it at the next open,
        # but the out-of-sample window must not inherit the pending signal.
        result = run_backtest(backtest_fixture(), backtest_config(), signal_on_bar_count(2))
        self.assertEqual(result["trades"][0]["entry_at"],
                         backtest_fixture().bars[2].session_open.isoformat())
        self.assertEqual(result["out_of_sample"]["trade_count"], 0)
        self.assertIsNone(result["out_of_sample"]["open_position"])
        self.assertEqual(result["in_sample"]["trade_count"], 0)

    def test_signal_decided_inside_holdout_still_fills(self):
        result = run_backtest(backtest_fixture(), backtest_config(), signal_on_bar_count(3))
        trades = result["out_of_sample"]["trades"]
        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0]["entry_at"], backtest_fixture().bars[3].session_open.isoformat())
        self.assertGreaterEqual(trades[0]["decision_at"], result["split_protocol"]["test_start"])

    def test_callback_invoked_once_per_bar_per_run(self):
        calls = []

        def counting(snapshot):
            calls.append(snapshot.as_of)
            return None

        run_backtest(backtest_fixture(), backtest_config(), counting)
        # One call per published bar in the full window, not one per
        # full/in-sample/out-of-sample window (which would be 12).
        self.assertEqual(calls, [bar.available_at for bar in backtest_fixture().bars])

    def test_pre_window_bars_are_warmup_not_decision_points(self):
        calls = []

        def counting(snapshot):
            calls.append((snapshot.as_of, len(snapshot.bars)))
            return TradeSignal(90, 120, "fixture") if len(snapshot.bars) == 2 else None

        result = run_backtest(backtest_fixture(), backtest_config(start_date=DAYS[2]), counting)
        # Callback only runs for bars published inside the window, with the
        # earlier bars present as warm-up history in the snapshot.
        self.assertEqual([count for _, count in calls], [3, 4])
        self.assertEqual(result["trade_count"], 0)


def demo_card():
    assets = ROOT / "bshl/assets"
    dataset = load_dataset(assets / "breakout.csv", assets / "breakout.metadata.json")
    context = json.loads((assets / "demo.context.json").read_text(encoding="utf-8"))
    return build_card(dataset, context)


class AnalysisIdIntegrityTests(unittest.TestCase):
    def test_genuine_card_accepted_in_memory_and_after_json_round_trip(self):
        card = demo_card()
        self.assertEqual(card["analysis_id"], analysis_id_for_card(card))
        self.assertEqual(validate_card(card), card)
        self.assertEqual(validate_card(json.loads(json.dumps(card))), card)

    def test_forged_analysis_id_rejected(self):
        card = demo_card()
        card["analysis_id"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "analysis_id"):
            validate_card(card)

    def test_tampering_after_id_computed_rejected(self):
        for mutate in (
                lambda card: card["context"].update(stop_loss_price=1),
                lambda card: card["technical_structure"]["metrics"].update(atr=999),
                lambda card: card["source"].update(exchange="NYSE"),
                lambda card: card.update(final_status="Trade Ready", blockers=[])):
            card = demo_card()
            mutate(card)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                validate_card(card)

    def test_regenerated_example_cards_validate(self):
        for scenario in ("breakout", "no-stop", "overheated"):
            card = json.loads((ROOT / "examples/current" / scenario / "card.json").read_text(encoding="utf-8"))
            with self.subTest(scenario=scenario):
                self.assertEqual(validate_card(card), card)

    def test_old_rule_card_is_unverified_history_not_ready(self):
        # Backward compatibility: an older-rule card keeps its historical
        # id unchecked, but cannot be imported as Trade Ready.
        card = demo_card()
        card["rule_version"] = "readiness-legacy"
        self.assertEqual(validate_card(card), card)
        ready = copy.deepcopy(card)
        ready["final_status"] = "Trade Ready"
        ready["is_mock"] = False
        ready["data_mode"] = "csv"
        with self.assertRaisesRegex(ValueError, "Rebuild"):
            validate_card(ready)


if __name__ == "__main__":
    unittest.main()
