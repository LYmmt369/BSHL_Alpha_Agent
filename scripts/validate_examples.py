"""Recompute golden fixtures; check_schema all seven schemas, apply one.

Every file in schemas/ is passed to Draft7Validator.check_schema (the schema
itself is well-formed draft-07), but only research_card.schema.json -- the
one schema describing code-produced output -- is applied to instances (the
three frozen example cards). The other six are hand-authored document
schemas that no code produces or validates against; see schemas/README.md.
"""
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from jsonschema import Draft7Validator, FormatChecker
from bshl.cards import markdown
from bshl.engine import build_card
from bshl.market import load_dataset
from bshl.share import render_svg

root = Path(__file__).resolve().parents[1]
for path in (root / "schemas").glob("*.json"):
    Draft7Validator.check_schema(json.loads(path.read_text(encoding="utf-8")))
validator = Draft7Validator(json.loads((root / "schemas/research_card.schema.json").read_text(encoding="utf-8")), format_checker=FormatChecker())
for scenario in ("breakout", "no-stop", "overheated"):
    name = "overheated" if scenario == "overheated" else "breakout"
    assets = root / "bshl/assets"
    dataset = load_dataset(assets / (name + ".csv"), assets / (name + ".metadata.json"))
    context = json.loads((assets / "demo.context.json").read_text(encoding="utf-8"))
    if scenario == "no-stop":
        context.pop("stop_loss_price")
    expected = build_card(dataset, context)
    folder = root / "examples/current" / scenario
    actual = json.loads((folder / "card.json").read_text(encoding="utf-8"))
    validator.validate(actual)
    if actual != expected or (folder / "card.md").read_text(encoding="utf-8") != markdown(expected) or (folder / "share.svg").read_text(encoding="utf-8") != render_svg(expected):
        sys.exit(f"Stale or tampered public example: {scenario}")
print("All seven schemas are well-formed (check_schema); research_card schema applied "
      "to three public cards, whose Markdown and SVG match frozen inputs")
