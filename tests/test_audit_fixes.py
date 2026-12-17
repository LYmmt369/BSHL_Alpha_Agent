import copy, json, unittest
from pathlib import Path
from bshl.serialization import loads, to_jsonable
from bshl.structure import confirmed_pivots, moving_average
from bshl.workspace import validate_card
from scoring.alpha_thesis_score import AlphaThesisScorer

class AuditFixTest(unittest.TestCase):
    def test_loads_rejects_overflow_inf(self):
        with self.assertRaises(ValueError):
            loads('{"a": 1e999}')
    def test_to_jsonable_key_collision(self):
        with self.assertRaises(ValueError):
            to_jsonable({1: "a", "1": "b"})
    def test_structure_param_validation(self):
        with self.assertRaises(ValueError):
            moving_average([], 0)
        with self.assertRaises(ValueError):
            confirmed_pivots([], -1, 2)
    def test_score_from_dict_missing_not_zero(self):
        with self.assertRaises(ValueError):
            AlphaThesisScorer().score_from_dict({})
    def test_relabelled_mock_card_rejected(self):
        card = json.loads(Path("examples/current/breakout/card.json").read_text(encoding="utf-8"))
        forged = copy.deepcopy(card)
        forged.update(is_mock=False, data_mode="csv",
                      final_status="Trade Ready", blockers=[])
        forged["source"]["exchange"] = "NYSE"
        with self.assertRaises(ValueError):
            validate_card(forged)
