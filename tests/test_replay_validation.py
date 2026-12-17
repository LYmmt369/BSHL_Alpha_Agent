"""Replay fixes: valuation staleness, case validation, strict state JSON."""
import json
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path
import tempfile
import unittest

from replay import (PersonalEvolutionEngine, PersonalDecision, DecisionType,
    DecisionOutcome, ReplayCaseLibrary, ReplayEngine, ReplayConfig)
from replay.personal_evolution import MAX_RULE_WEIGHT


def make_case(base, identifier, *, symbol="TEST", decision=date(2025, 1, 1),
              price=100.0, status="Trade Ready", governor="Pass",
              outcome_date=date(2025, 6, 1), outcome_price=120.0):
    return replace(base, id=identifier, symbol=symbol, original_date=decision,
                   original_price=price, original_status=status,
                   risk_governor_decision=governor, outcome_date=outcome_date,
                   outcome_price=outcome_price)


class ValuationStalenessTests(unittest.TestCase):
    def setUp(self):
        self.library = ReplayCaseLibrary()
        self.base = self.library.get_all_cases()[0]
        self.library.cases = {}

    def replay(self, *cases, end=date(2025, 12, 31)):
        for case in cases:
            self.library.add_case(case)
        engine = ReplayEngine(
            ReplayConfig(date(2025, 1, 1), end, ["*"], 100000), self.library)
        return engine.replay()

    def test_skipped_case_outcome_does_not_value_position(self):
        bought = make_case(self.base, "bought", outcome_date=date(2025, 3, 1),
                           outcome_price=110.0)
        skipped = make_case(self.base, "skipped", decision=date(2025, 4, 1),
                            governor="Veto", outcome_date=date(2025, 9, 1),
                            outcome_price=999.0)
        report = self.replay(bought, skipped)
        self.assertEqual(report["performance"]["valuation_dates"],
                         {"TEST": "2025-03-01"})
        # 100 shares bought at 100 (10% of 100k, 0.1% commission) valued at 110.
        self.assertAlmostEqual(report["performance"]["final_value"],
                               100000 - 10010 + 11000)

    def test_not_bought_status_outcome_excluded_and_unknown_without_bought_outcome(self):
        bought = make_case(self.base, "bought", outcome_date=date(2026, 6, 1),
                           outcome_price=110.0)
        watch = make_case(self.base, "watch", decision=date(2025, 2, 1),
                          status="Watchlist", outcome_date=date(2025, 5, 1),
                          outcome_price=500.0)
        report = self.replay(bought, watch)
        self.assertIsNone(report["performance"]["final_value"])
        self.assertEqual(report["performance"]["valuation_status"], "unknown")
        self.assertEqual(report["performance"]["missing_prices"], ["TEST"])
        self.assertEqual(report["performance"]["valuation_dates"], {})

    def test_outcome_predating_latest_buy_is_stale(self):
        first = make_case(self.base, "first", decision=date(2025, 1, 1),
                          outcome_date=date(2025, 2, 1), outcome_price=200.0)
        second = make_case(self.base, "second", decision=date(2025, 3, 1),
                           outcome_date=date(2026, 1, 15), outcome_price=50.0)
        report = self.replay(first, second)
        # The Feb outcome predates the March buy, so the enlarged position has
        # no valid valuation price; it must not be priced at 200.
        self.assertIsNone(report["performance"]["final_value"])
        self.assertEqual(report["performance"]["valuation_status"], "unknown")

    def test_outcome_on_buy_date_is_valid(self):
        case = make_case(self.base, "same-day", decision=date(2025, 1, 1),
                         outcome_date=date(2025, 1, 1), outcome_price=101.0)
        report = self.replay(case)
        self.assertEqual(report["performance"]["valuation_dates"],
                         {"TEST": "2025-01-01"})
        self.assertIsNotNone(report["performance"]["final_value"])

    def test_success_rate_derived_from_prices_not_caller_label(self):
        # price_change_percent label says -6.25 (inherited) but price rose.
        case = make_case(self.base, "up", outcome_price=150.0)
        self.assertLess(case.price_change_percent, 0)
        report = self.replay(case)
        self.assertEqual(report["trades"]["success_rate"], 100.0)
        self.assertAlmostEqual(report["log"][0]["price_change"], 50.0)

    def test_no_sell_trades_and_unsupported_action_rejected(self):
        report = self.replay(make_case(self.base, "bought"))
        self.assertEqual(report["trades"]["sell"], 0)
        engine = ReplayEngine(
            ReplayConfig(date(2025, 1, 1), date(2025, 12, 31), ["*"], 1000),
            self.library)
        with self.assertRaises(ValueError):
            engine._execute_trade(self.base, "sell", {})


class CaseValidationTests(unittest.TestCase):
    def setUp(self):
        self.library = ReplayCaseLibrary()
        self.base = self.library.get_all_cases()[0]

    def test_invalid_cases_rejected_on_construction(self):
        bad = [
            {"original_price": 0}, {"original_price": -5},
            {"outcome_price": float("nan")}, {"outcome_price": float("inf")},
            {"outcome_date": date(2025, 2, 28)},  # before 2025-03-01 decision
            {"alpha_thesis_score": 101}, {"market_pricing_score": -1},
            {"trade_readiness_score": "high"}, {"id": ""}, {"symbol": " "},
            {"price_change_percent": float("nan")},
            {"key_evidence": "a string, not a list"},
            {"rule_ids": "PRICING_CROWDED_SKIP"},
        ]
        for patch in bad:
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                replace(self.base, **patch)

    def test_duplicate_id_raises_instead_of_overwriting(self):
        with self.assertRaises(ValueError):
            self.library.add_case(replace(self.base, title="impostor"))
        self.assertNotEqual(self.library.get_case(self.base.id).title, "impostor")

    def test_mutated_case_revalidated_on_add(self):
        case = make_case(self.base, "mutated")
        case.outcome_price = -1
        with self.assertRaises(ValueError):
            self.library.add_case(case)

    def test_symbols_must_be_collection_of_strings(self):
        for symbols in ("NVDA", b"NVDA", [], [""], ["NVDA", 3], None, 42):
            with self.subTest(symbols=symbols), self.assertRaises(ValueError):
                ReplayConfig(date(2025, 1, 1), date(2025, 12, 31), symbols, 1000)
        config = ReplayConfig(date(2025, 1, 1), date(2025, 12, 31),
                              ("NVDA", "AAPL"), 1000)
        self.assertEqual(config.symbols, ["NVDA", "AAPL"])


def decision(identifier, rules=None, **overrides):
    values = dict(
        id=identifier, timestamp=datetime(2025, 1, 1, tzinfo=timezone.utc),
        symbol="TEST", asset_class="US_STOCK", alpha_thesis_score=80,
        market_pricing_score=50, trade_readiness_score=80,
        risk_governor_decision="Pass", final_status="Trade Ready",
        user_decision=DecisionType.TRADE, user_action="offline test",
        outcome=DecisionOutcome.LOSS, rules_to_adjust=rules or [])
    values.update(overrides)
    return PersonalDecision(**values)


class PersonalEvolutionValidationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name)

    def engine(self):
        return PersonalEvolutionEngine("test_user", self.path)

    def write_state(self, text):
        (self.path / "state.json").write_text(text, encoding="utf-8")

    def valid_state(self):
        engine = self.engine()
        engine.record_decision(decision("one", ["TIMING_PULLBACK"]))
        return json.loads((self.path / "state.json").read_text(encoding="utf-8"))

    def test_valid_existing_state_still_loads(self):
        self.valid_state()
        reloaded = self.engine()
        self.assertEqual(len(reloaded.decisions), 1)
        self.assertEqual(reloaded.rules["TIMING_PULLBACK"].failure_count, 1)

    def test_nan_infinity_and_duplicate_keys_rejected(self):
        state = self.valid_state()
        text = json.dumps(state)
        for corrupt in (text.replace('"weight": 0.8', '"weight": NaN'),
                        text.replace('"weight": 0.8', '"weight": Infinity'),
                        '{"schema_version": 1, "schema_version": 1,'
                        ' "decisions": [], "rules": {}}'):
            with self.subTest(corrupt=corrupt[:60]):
                self.write_state(corrupt)
                with self.assertRaises(ValueError):
                    self.engine()

    def test_corrupt_fields_fail_with_clear_errors_not_keyerror(self):
        mutations = [
            lambda s: s["decisions"][0].pop("symbol"),
            lambda s: s["decisions"][0].update(alpha_thesis_score=900),
            lambda s: s["decisions"][0].update(outcome="jackpot"),
            lambda s: s["decisions"][0].update(rules_to_adjust="TIMING_PULLBACK"),
            lambda s: s["decisions"][0].update(entry_price=-3),
            lambda s: s["decisions"][0].update(surprise=True),
            lambda s: s["rules"]["TIMING_PULLBACK"].update(success_count=-2),
            lambda s: s["rules"]["TIMING_PULLBACK"].update(weight=999),
            lambda s: s["rules"]["TIMING_PULLBACK"].update(enabled="yes"),
            lambda s: s.update(candidates=[{"id": "x", "rule_id": "NOPE",
                                            "status": "pending"}]),
            lambda s: s.update(candidates=[{"id": "x", "status": "pending"}]),
            lambda s: s.update(decisions={"not": "a list"}),
            lambda s: s.update(schema_version=True),
        ]
        for mutate in mutations:
            state = self.valid_state()
            mutate(state)
            self.write_state(json.dumps(state))
            with self.assertRaises(ValueError):
                self.engine()
            (self.path / "state.json").unlink()

    def test_legacy_files_strictly_parsed_and_validated(self):
        (self.path / "rules.json").write_text(
            '{"TIMING_PULLBACK": {"id": "TIMING_PULLBACK", "description": "d",'
            ' "category": "timing", "weight": NaN}}', encoding="utf-8")
        with self.assertRaises(ValueError):
            self.engine()

    def test_record_decision_rejects_unknown_and_string_rules(self):
        engine = self.engine()
        with self.assertRaises(ValueError):
            engine.record_decision(decision("a", ["NO_SUCH_RULE"]))
        with self.assertRaises(ValueError):
            engine.record_decision(decision("b", "TIMING_PULLBACK"))
        with self.assertRaises(ValueError):
            engine.record_decision(decision("c", [], alpha_thesis_score=101))
        self.assertEqual(engine.decisions, [])

    def _engine_with_candidate(self):
        engine = self.engine()
        for i in range(5):
            engine.record_decision(decision(str(i), ["TIMING_PULLBACK"]))
        return engine, engine.candidates[0]["id"]

    def test_accept_candidate_bounded_and_no_op_rejected(self):
        engine, candidate_id = self._engine_with_candidate()
        review = dict(reviewer="human", rationale="r",
                      validation_reference="report.json")
        with self.assertRaises(ValueError):  # no-op: neither field
            engine.accept_candidate(candidate_id, **review)
        with self.assertRaises(ValueError):  # no-op: same weight
            engine.accept_candidate(candidate_id, weight=0.8, **review)
        with self.assertRaises(ValueError):  # unbounded weight
            engine.accept_candidate(candidate_id, weight=MAX_RULE_WEIGHT + 1, **review)
        with self.assertRaises(ValueError):
            engine.accept_candidate(candidate_id, weight=float("nan"), **review)
        accepted = engine.accept_candidate(candidate_id, weight=MAX_RULE_WEIGHT, **review)
        self.assertEqual(accepted["after"]["weight"], MAX_RULE_WEIGHT)
        self.assertEqual(self.engine().rules["TIMING_PULLBACK"].weight,
                         MAX_RULE_WEIGHT)


if __name__ == "__main__":
    unittest.main()
