"""Local decision history with reviewed candidates, never automatic risk weakening.

state.json is atomically replaced and authoritative. Legacy decisions.jsonl and
rules.json are migration inputs. This store supports one writer process only.

On-disk JSON is treated as untrusted input: it is parsed strictly (duplicate
keys and the non-standard NaN/Infinity constants are rejected) and every
decision, rule and candidate is type/range validated before use, so a
hand-edited or corrupted file fails with a clear ValueError naming the field
instead of a KeyError/TypeError crash or silently loaded nonsense. The format
is unchanged for valid existing files (schema_version 1; legacy files may omit
fields that have defaults).
"""
from copy import deepcopy
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
import json
import math
import os
from pathlib import Path
import re
import tempfile
from typing import Dict, List, Optional


# Reviewed weights are bounded so a single acceptance (or a hand-edited state
# file) cannot give one personal rule runaway influence. The bound is 2.5x the
# largest default weight (RISK_VETO_OVERRIDE, 2.0).
MAX_RULE_WEIGHT = 5.0


class DecisionType(Enum):
    TRADE = "trade"
    SKIP = "skip"
    WATCH = "watch"
    VETO = "veto"


class DecisionOutcome(Enum):
    PROFIT = "profit"
    LOSS = "loss"
    BREAK_EVEN = "break_even"
    MISSED = "missed"
    AVOIDED = "avoided"


@dataclass
class PersonalDecision:
    id: str
    timestamp: datetime
    symbol: str
    asset_class: str
    alpha_thesis_score: float
    market_pricing_score: float
    trade_readiness_score: float
    risk_governor_decision: str
    final_status: str
    user_decision: DecisionType
    user_action: str
    outcome: DecisionOutcome
    entry_price: Optional[float] = None
    exit_price: Optional[float] = None
    price_change_percent: Optional[float] = None
    user_notes: str = ""
    lessons_learned: List[str] = field(default_factory=list)
    rules_to_adjust: List[str] = field(default_factory=list)


@dataclass
class PersonalRule:
    id: str
    description: str
    category: str
    enabled: bool = True
    weight: float = 1.0
    success_count: int = 0
    failure_count: int = 0
    last_applied: Optional[datetime] = None
    evolution_history: List[Dict] = field(default_factory=list)

    def get_success_rate(self) -> float:
        total = self.success_count + self.failure_count
        return self.success_count / total if total else 0.5

    def should_disable(self) -> bool:
        """Compatibility method: observations never disable rules."""
        return False


def _validate_user_id(user_id: str) -> None:
    reserved = {"CON", "PRN", "AUX", "NUL"} | {
        f"{prefix}{i}" for prefix in ("COM", "LPT") for i in range(1, 10)}
    if (not isinstance(user_id, str) or
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", user_id) or
            user_id.upper() in reserved):
        raise ValueError("user_id must be a safe 1-64 character identifier")


# --- strict JSON + field validation ----------------------------------------

def _strict_loads(text: str, source: str):
    """Parse JSON rejecting duplicate keys and NaN/Infinity constants."""
    def reject_constant(name):
        raise ValueError(f"{source}: non-standard JSON constant {name} is not allowed")

    def no_duplicates(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"{source}: duplicate JSON key {key!r}")
            result[key] = value
        return result

    try:
        return json.loads(text, parse_constant=reject_constant,
                          object_pairs_hook=no_duplicates)
    except ValueError as error:
        if str(error).startswith(source):
            raise
        raise ValueError(f"{source}: invalid JSON: {error}") from error


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(value)


def _fail(context: str, message: str):
    raise ValueError(f"{context}: {message}")


def _check_keys(data: Dict, required, optional, context: str) -> None:
    if not isinstance(data, dict):
        _fail(context, "must be a JSON object")
    missing = [name for name in required if name not in data]
    if missing:
        _fail(context, f"missing required field(s): {', '.join(missing)}")
    unknown = sorted(set(data) - set(required) - set(optional))
    if unknown:
        _fail(context, f"unknown field(s): {', '.join(unknown)}")


def _check_string(value, context: str, *, nonempty: bool = False) -> str:
    if not isinstance(value, str) or (nonempty and not value.strip()):
        _fail(context, "must be a nonempty string" if nonempty else "must be a string")
    return value


def _check_score(value, context: str) -> float:
    if not _is_number(value) or not 0 <= value <= 100:
        _fail(context, "must be a number in [0, 100]")
    return value


def _check_optional_price(value, context: str):
    if value is not None and (not _is_number(value) or value <= 0):
        _fail(context, "must be null or a finite positive number")
    return value


def _check_string_list(value, context: str) -> List[str]:
    if isinstance(value, (str, bytes)) or not isinstance(value, (list, tuple)) \
            or not all(isinstance(item, str) for item in value):
        _fail(context, "must be a list of strings")
    return list(value)


def _check_weight(value, context: str) -> float:
    if not _is_number(value) or not 0 < value <= MAX_RULE_WEIGHT:
        _fail(context, f"must be a finite number in (0, {MAX_RULE_WEIGHT}]")
    return value


def _check_count(value, context: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value < 0:
        _fail(context, "must be a nonnegative integer")
    return value


def _parse_timestamp(value, context: str) -> datetime:
    _check_string(value, context, nonempty=True)
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        _fail(context, f"must be an ISO-8601 timestamp, got {value!r}")


_DECISION_REQUIRED = ("id", "timestamp", "symbol", "asset_class",
                      "alpha_thesis_score", "market_pricing_score",
                      "trade_readiness_score", "risk_governor_decision",
                      "final_status", "user_decision", "user_action", "outcome")
_DECISION_OPTIONAL = ("entry_price", "exit_price", "price_change_percent",
                      "user_notes", "lessons_learned", "rules_to_adjust")
_RULE_REQUIRED = ("id", "description", "category")
_RULE_OPTIONAL = ("enabled", "weight", "success_count", "failure_count",
                  "last_applied", "evolution_history")


def _validate_decision_fields(values: Dict, context: str) -> None:
    """Validate the JSON-shaped decision fields (timestamp/enums as strings)."""
    _check_string(values["id"], f"{context}.id", nonempty=True)
    for name in ("symbol", "asset_class", "risk_governor_decision", "final_status"):
        _check_string(values[name], f"{context}.{name}", nonempty=True)
    _check_string(values["user_action"], f"{context}.user_action")
    for name in ("alpha_thesis_score", "market_pricing_score", "trade_readiness_score"):
        _check_score(values[name], f"{context}.{name}")
    for name, enum in (("user_decision", DecisionType), ("outcome", DecisionOutcome)):
        if values[name] not in {member.value for member in enum}:
            _fail(f"{context}.{name}",
                  f"must be one of {sorted(member.value for member in enum)}")
    _check_optional_price(values.get("entry_price"), f"{context}.entry_price")
    _check_optional_price(values.get("exit_price"), f"{context}.exit_price")
    change = values.get("price_change_percent")
    if change is not None and not _is_number(change):
        _fail(f"{context}.price_change_percent", "must be null or a finite number")
    _check_string(values.get("user_notes", ""), f"{context}.user_notes")
    _check_string_list(values.get("lessons_learned", []), f"{context}.lessons_learned")
    _check_string_list(values.get("rules_to_adjust", []), f"{context}.rules_to_adjust")


def _validate_rule_fields(values: Dict, context: str) -> None:
    _check_string(values["id"], f"{context}.id", nonempty=True)
    _check_string(values["description"], f"{context}.description", nonempty=True)
    _check_string(values["category"], f"{context}.category", nonempty=True)
    if "enabled" in values and not isinstance(values["enabled"], bool):
        _fail(f"{context}.enabled", "must be boolean")
    if "weight" in values:
        _check_weight(values["weight"], f"{context}.weight")
    for name in ("success_count", "failure_count"):
        if name in values:
            _check_count(values[name], f"{context}.{name}")
    if values.get("last_applied") is not None:
        _parse_timestamp(values["last_applied"], f"{context}.last_applied")
    history = values.get("evolution_history", [])
    if not isinstance(history, list) or not all(isinstance(item, dict) for item in history):
        _fail(f"{context}.evolution_history", "must be a list of objects")


def _validate_candidate(candidate, context: str) -> Dict:
    if not isinstance(candidate, dict):
        _fail(context, "must be a JSON object")
    for name in ("id", "rule_id", "status"):
        if name not in candidate:
            _fail(context, f"missing required field: {name}")
        _check_string(candidate[name], f"{context}.{name}", nonempty=True)
    if candidate["status"] not in ("pending", "accepted", "rejected"):
        _fail(f"{context}.status", "must be pending, accepted or rejected")
    if "observations" in candidate:
        _check_count(candidate["observations"], f"{context}.observations")
    if "label_success_rate" in candidate:
        rate = candidate["label_success_rate"]
        if not _is_number(rate) or not 0 <= rate <= 1:
            _fail(f"{context}.label_success_rate", "must be a number in [0, 1]")
    for name in ("reason", "reviewer", "rationale", "validation_reference", "reviewed_at"):
        if name in candidate:
            _check_string(candidate[name], f"{context}.{name}")
    for name in ("before", "after"):
        if name in candidate:
            snapshot = candidate[name]
            if not isinstance(snapshot, dict):
                _fail(f"{context}.{name}", "must be an object")
            if "weight" in snapshot:
                _check_weight(snapshot["weight"], f"{context}.{name}.weight")
            if "enabled" in snapshot and not isinstance(snapshot["enabled"], bool):
                _fail(f"{context}.{name}.enabled", "must be boolean")
    return candidate


class PersonalEvolutionEngine:
    PROTECTED_RULES = {"RISK_VETO_OVERRIDE", "EVIDENCE_MIN_SCORE", "STRUCTURE_CONFIRMED"}

    def __init__(self, user_id: str, data_dir: Optional[Path] = None):
        _validate_user_id(user_id)
        self.user_id = user_id
        base = (Path.home() / ".bshl").resolve()
        self.data_dir = Path(data_dir).resolve() if data_dir is not None else (base / user_id).resolve()
        if data_dir is None and self.data_dir.parent != base:
            raise ValueError("user storage escapes .bshl")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.decisions: List[PersonalDecision] = []
        self.rules: Dict[str, PersonalRule] = {}
        self.candidates: List[Dict] = []
        self._load_data()
        self._init_default_rules()
        for candidate in self.candidates:
            if candidate["rule_id"] not in self.rules:
                raise ValueError(
                    f"stored candidate {candidate['id']!r} references unknown "
                    f"rule {candidate['rule_id']!r}")

    @staticmethod
    def _parse_decision(data: Dict, context: str = "decision") -> PersonalDecision:
        _check_keys(data, _DECISION_REQUIRED, _DECISION_OPTIONAL, context)
        _validate_decision_fields(data, context)
        values = dict(data)
        values["timestamp"] = _parse_timestamp(values["timestamp"], f"{context}.timestamp")
        values["user_decision"] = DecisionType(values["user_decision"])
        values["outcome"] = DecisionOutcome(values["outcome"])
        values["lessons_learned"] = list(values.get("lessons_learned", []))
        values["rules_to_adjust"] = list(values.get("rules_to_adjust", []))
        return PersonalDecision(**values)

    def _load_data(self):
        state_file = self.data_dir / "state.json"
        if state_file.exists():
            state = _strict_loads(state_file.read_text(encoding="utf-8"), "state.json")
            _check_keys(state, ("schema_version", "decisions", "rules"),
                        ("candidates",), "state.json")
            if isinstance(state["schema_version"], bool) or state["schema_version"] != 1:
                raise ValueError("unsupported personal state schema")
            decisions_data, rules_data = state["decisions"], state["rules"]
            candidates_data = state.get("candidates", [])
        else:
            decisions_file = self.data_dir / "decisions.jsonl"
            decisions_data = [
                _strict_loads(line, f"decisions.jsonl line {number}")
                for number, line in enumerate(
                    decisions_file.read_text(encoding="utf-8").splitlines(), start=1)
                if line.strip()] if decisions_file.exists() else []
            rules_file = self.data_dir / "rules.json"
            rules_data = _strict_loads(
                rules_file.read_text(encoding="utf-8"), "rules.json") \
                if rules_file.exists() else {}
            candidates_data = []
        if not isinstance(decisions_data, list):
            raise ValueError("stored decisions must be a list")
        if not isinstance(rules_data, dict):
            raise ValueError("stored rules must be an object keyed by rule id")
        if not isinstance(candidates_data, list):
            raise ValueError("stored candidates must be a list")
        seen = set()
        for index, values in enumerate(decisions_data):
            decision = self._parse_decision(values, f"decisions[{index}]")
            if decision.id in seen:
                raise ValueError(f"duplicate stored decision id: {decision.id}")
            seen.add(decision.id)
            self.decisions.append(decision)
        for rule_id, values in rules_data.items():
            context = f"rules[{rule_id!r}]"
            _check_keys(values, _RULE_REQUIRED, _RULE_OPTIONAL, context)
            _validate_rule_fields(values, context)
            values = dict(values)
            if values.get("last_applied"):
                values["last_applied"] = _parse_timestamp(
                    values["last_applied"], f"{context}.last_applied")
            if values.get("id") != rule_id:
                raise ValueError("rule key and id differ")
            self.rules[rule_id] = PersonalRule(**values)
        candidate_ids = set()
        for index, candidate in enumerate(candidates_data):
            _validate_candidate(candidate, f"candidates[{index}]")
            if candidate["id"] in candidate_ids:
                raise ValueError(f"duplicate stored candidate id: {candidate['id']}")
            candidate_ids.add(candidate["id"])
            self.candidates.append(deepcopy(candidate))

    def _is_protected(self, rule: PersonalRule) -> bool:
        return rule.id in self.PROTECTED_RULES or rule.category == "risk"

    def _init_default_rules(self):
        defaults = [
            PersonalRule("EVIDENCE_MIN_SCORE", "Alpha Thesis below 70: research only", "evidence"),
            PersonalRule("PRICING_CROWDED_SKIP", "Avoid chasing crowded prices", "pricing"),
            PersonalRule("STRUCTURE_CONFIRMED", "Require closed-bar confirmation", "structure"),
            PersonalRule("RISK_VETO_OVERRIDE", "Risk veto cannot be bypassed", "risk", weight=2.0),
            PersonalRule("TIMING_PULLBACK", "Wait for a confirmed pullback", "timing", weight=0.8),
        ]
        for rule in defaults:
            self.rules.setdefault(rule.id, rule)
        for rule in self.rules.values():
            if self._is_protected(rule):
                rule.enabled = True

    @staticmethod
    def _serialize_decision(decision: PersonalDecision) -> Dict:
        result = asdict(decision)
        result["timestamp"] = decision.timestamp.isoformat()
        result["user_decision"] = decision.user_decision.value
        result["outcome"] = decision.outcome.value
        return result

    def _save_state(self):
        rules = {}
        for rule_id, rule in self.rules.items():
            values = asdict(rule)
            values["last_applied"] = rule.last_applied.isoformat() if rule.last_applied else None
            if self._is_protected(rule):
                values["enabled"] = True
            rules[rule_id] = values
        state = {"schema_version": 1, "decisions": [self._serialize_decision(d) for d in self.decisions],
                 "rules": rules, "candidates": self.candidates}
        fd, temporary = tempfile.mkstemp(prefix=".state-", suffix=".tmp", dir=self.data_dir)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(state, handle, ensure_ascii=False, indent=2, allow_nan=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.data_dir / "state.json")
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def _save_rules(self):
        self._save_state()

    def _validate_new_decision(self, decision: PersonalDecision) -> List[str]:
        """Validate an in-memory decision; return its deduped rule ids."""
        if not isinstance(decision, PersonalDecision):
            raise ValueError("record_decision requires a PersonalDecision")
        if not isinstance(decision.timestamp, datetime):
            raise ValueError("decision.timestamp must be a datetime")
        if not isinstance(decision.user_decision, DecisionType) \
                or not isinstance(decision.outcome, DecisionOutcome):
            raise ValueError("decision.user_decision/outcome must be enum members")
        values = {name: getattr(decision, name) for name in
                  _DECISION_REQUIRED + _DECISION_OPTIONAL}
        values["timestamp"] = decision.timestamp.isoformat()
        values["user_decision"] = decision.user_decision.value
        values["outcome"] = decision.outcome.value
        _validate_decision_fields(values, "decision")
        rule_ids = _check_string_list(decision.rules_to_adjust,
                                      "decision.rules_to_adjust")
        unknown = sorted({rule_id for rule_id in rule_ids if rule_id not in self.rules})
        if unknown:
            raise ValueError(f"unknown rule id(s) in rules_to_adjust: {', '.join(unknown)}")
        return list(dict.fromkeys(rule_ids))

    def record_decision(self, decision: PersonalDecision):
        rule_ids = self._validate_new_decision(decision)
        if not decision.id or any(d.id == decision.id for d in self.decisions):
            raise ValueError("decision id must be nonempty and unique")
        old = deepcopy((self.decisions, self.rules, self.candidates))
        try:
            stored = deepcopy(decision)
            stored.lessons_learned = list(decision.lessons_learned)
            stored.rules_to_adjust = rule_ids
            self.decisions.append(stored)
            for rule_id in rule_ids:
                rule = self.rules[rule_id]
                rule.success_count += int(decision.outcome == DecisionOutcome.PROFIT)
                rule.failure_count += int(decision.outcome == DecisionOutcome.LOSS)
                rule.last_applied = decision.timestamp
                rule.evolution_history.append({"timestamp": decision.timestamp.isoformat(),
                    "decision_id": decision.id, "outcome": decision.outcome.value, "event": "observation"})
                total = rule.success_count + rule.failure_count
                if not self._is_protected(rule) and total >= 5 and not any(
                        c["rule_id"] == rule_id and c["status"] == "pending" for c in self.candidates):
                    self.candidates.append({"id": f"{rule_id}:{total}", "rule_id": rule_id,
                        "status": "pending", "observations": total,
                        "label_success_rate": rule.get_success_rate(),
                        "reason": "Review costs and out-of-sample evidence before accepting a change"})
            self._save_state()
        except Exception:
            self.decisions, self.rules, self.candidates = old
            raise

    def accept_candidate(self, candidate_id: str, *, reviewer: str, rationale: str,
                         validation_reference: str, weight: Optional[float] = None,
                         enabled: Optional[bool] = None) -> Dict:
        """Explicit review; the reference records evidence and is not proof."""
        if not all(isinstance(v, str) and v.strip() for v in (reviewer, rationale, validation_reference)):
            raise ValueError("reviewer, rationale and validation reference are required")
        if weight is None and enabled is None:
            raise ValueError("accepting a candidate must change weight and/or enabled; "
                             "a no-op acceptance is not a review outcome")
        if weight is not None:
            _check_weight(weight, "weight")
        if enabled is not None and not isinstance(enabled, bool):
            raise ValueError("enabled must be boolean")
        candidate = next((c for c in self.candidates
                          if isinstance(c, dict) and c.get("id") == candidate_id), None)
        if candidate is None or candidate.get("status") != "pending":
            raise ValueError("unknown or already reviewed candidate")
        rule = self.rules.get(candidate.get("rule_id"))
        if rule is None:
            raise ValueError(f"candidate references unknown rule {candidate.get('rule_id')!r}")
        if self._is_protected(rule):
            raise ValueError("protected gates cannot be changed by personal adaptation")
        if (weight is None or weight == rule.weight) \
                and (enabled is None or enabled == rule.enabled):
            raise ValueError("accepting a candidate must change weight and/or enabled; "
                             "the supplied values are already in effect")
        old = deepcopy((self.rules, self.candidates))
        try:
            before = {"weight": rule.weight, "enabled": rule.enabled}
            if weight is not None:
                rule.weight = weight
            if enabled is not None:
                rule.enabled = enabled
            candidate.update(status="accepted", reviewer=reviewer, rationale=rationale,
                validation_reference=validation_reference, reviewed_at=datetime.now(timezone.utc).isoformat(),
                before=before, after={"weight": rule.weight, "enabled": rule.enabled})
            rule.evolution_history.append(deepcopy(candidate))
            self._save_state()
        except Exception:
            self.rules, self.candidates = old
            raise
        return deepcopy(candidate)

    def get_personal_insights(self) -> Dict:
        counts = {outcome.value: sum(d.outcome == outcome for d in self.decisions) for outcome in DecisionOutcome}
        resolved = counts["profit"] + counts["loss"]
        lessons = {}
        for decision in self.decisions:
            for lesson in decision.lessons_learned:
                lessons[lesson] = lessons.get(lesson, 0) + 1
        return {"summary": {"total_decisions": len(self.decisions), **counts,
            "success_rate": counts["profit"] / resolved if resolved else None,
            "status": "insufficient" if resolved < 30 else "descriptive_only"},
            "best_symbols": [],
            "rules": {"active": sum(r.enabled for r in self.rules.values()),
                "disabled": sum(not r.enabled for r in self.rules.values()),
                "details": [{"id": r.id, "description": r.description, "success_rate": r.get_success_rate(),
                    "enabled": r.enabled, "protected": self._is_protected(r)} for r in self.rules.values()]},
            "top_lessons": sorted(lessons, key=lambda item: (-lessons[item], item))[:5]}

    def get_adjusted_weights(self) -> Dict[str, float]:
        """Only explicitly reviewed weights; no win-rate multiplier."""
        return {key: rule.weight for key, rule in self.rules.items() if rule.enabled}

    def evolve(self) -> Dict:
        return {"insights": self.get_personal_insights(),
            "suggestions": [{"type": "info", "message": "候选规则需人工审阅与样本外验证；硬风控不自动更改"}],
            "candidates": deepcopy(self.candidates), "adjusted_weights": self.get_adjusted_weights()}


_engines: Dict[str, PersonalEvolutionEngine] = {}


def get_engine(user_id: str = "default") -> PersonalEvolutionEngine:
    _validate_user_id(user_id)
    if user_id not in _engines:
        _engines[user_id] = PersonalEvolutionEngine(user_id)
    return _engines[user_id]
