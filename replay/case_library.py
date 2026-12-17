"""
BSHL Alpha Skill - Replay Case Library

回放案例库，用于验证规则有效性。
"""

from typing import Callable, Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
import math


class CaseType(Enum):
    """案例类型"""
    GOOD_LOGIC_PRICED_IN = "good_logic_priced_in"  # 好逻辑但价格已透支
    GOOD_COMPANY_RISK_OFF = "good_company_risk_off"  # 好公司但市场 Risk Off
    SMALL_CAP_PUMP_DUMP = "small_cap_pump_dump"  # 小票社媒拉盘后暴跌
    EARNINGS_BEAT_GAP_DOWN = "earnings_beat_gap_down"  # 财报超预期但高开低走
    THEME_STRONG_SHADOW_WEAK = "theme_strong_shadow_weak"  # 主题强但影子股不涨
    LEADER_STRONG_FOLLOWER_FAIL = "leader_strong_follower_fail"  # 龙头强势，跟风股失效
    CRYPTO_ONCHAIN_STRONG_PRICE_BREAKDOWN = "crypto_onchain_strong_price_breakdown"  # 链上信号强但价格破位
    ETF_BETTER_THAN_STOCKS = "etf_better_than_stocks"  # ETF 强于个股
    EVIDENCE_STRONG_REVENUE_SLOW = "evidence_strong_revenue_slow"  # 产业链证据强但收入兑现慢
    HIGH_CROWD_REVERSAL = "high_crowd_reversal"  # 高拥挤交易被反杀


class CaseOutcome(Enum):
    """案例结果"""
    SUCCESS = "success"
    FAILURE = "failure"
    PARTIAL = "partial"


@dataclass(frozen=True)
class DecisionSnapshot:
    """Decision-time fields only. Outcome fields and post-hoc titles are excluded.

The caller must still provide point-in-time evidence; field separation alone
cannot prove that a manually supplied thesis was known at the decision date.
"""
    id: str
    symbol: str
    asset_class: str
    original_date: date
    original_price: float
    original_status: str
    alpha_thesis_score: float
    market_pricing_score: float
    trade_readiness_score: float
    risk_governor_decision: str
    thesis: str
    key_evidence: Tuple[str, ...]
    market_regime: str



def _is_finite_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate_case(case: "ReplayCase") -> None:
    """Reject case snapshots that cannot support honest replay arithmetic.

    Called on construction and again by ``add_case`` (the dataclass is not
    frozen, so fields may have been mutated after construction).
    ``price_change_percent`` is only required to be finite: it is a
    caller-supplied label, and the replay engine derives returns from the
    prices themselves rather than trusting it.
    """
    label = getattr(case, "id", "<unknown>")
    for name in ("id", "symbol", "asset_class", "original_status",
                 "risk_governor_decision"):
        value = getattr(case, name, None)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"case {label}: {name} must be a nonempty string")
    for name in ("title", "description", "thesis", "market_regime"):
        if not isinstance(getattr(case, name, None), str):
            raise ValueError(f"case {label}: {name} must be a string")
    if not isinstance(case.case_type, CaseType):
        raise ValueError(f"case {label}: case_type must be a CaseType")
    if not isinstance(case.outcome, CaseOutcome):
        raise ValueError(f"case {label}: outcome must be a CaseOutcome")
    for name in ("original_date", "outcome_date"):
        value = getattr(case, name)
        if not isinstance(value, date) or isinstance(value, datetime):
            raise ValueError(f"case {label}: {name} must be a date (not datetime)")
    if case.outcome_date < case.original_date:
        raise ValueError(f"case {label}: outcome_date precedes original_date")
    for name in ("original_price", "outcome_price"):
        value = getattr(case, name)
        if not _is_finite_number(value) or value <= 0:
            raise ValueError(f"case {label}: {name} must be finite and positive")
    for name in ("alpha_thesis_score", "market_pricing_score", "trade_readiness_score"):
        value = getattr(case, name)
        if not _is_finite_number(value) or not 0 <= value <= 100:
            raise ValueError(f"case {label}: {name} must be a number in [0, 100]")
    if not _is_finite_number(case.price_change_percent):
        raise ValueError(f"case {label}: price_change_percent must be finite")
    for name in ("key_evidence", "success_reasons", "failure_reasons",
                 "lessons_learned", "rule_ids"):
        value = getattr(case, name)
        if isinstance(value, (str, bytes)) or not isinstance(value, (list, tuple)) \
                or not all(isinstance(item, str) for item in value):
            raise ValueError(f"case {label}: {name} must be a list of strings")
    if not isinstance(case.is_fixture, bool):
        raise ValueError(f"case {label}: is_fixture must be boolean")

@dataclass
class ReplayCase:
    """回放案例"""
    id: str
    title: str
    case_type: CaseType
    symbol: str
    asset_class: str  # US_STOCK, HK_STOCK, CRYPTO, etc.

    # 原始分析
    original_date: date
    original_price: float
    original_status: str  # Research Only, Watchlist, Trade Ready, etc.
    alpha_thesis_score: float
    market_pricing_score: float
    trade_readiness_score: float
    risk_governor_decision: str

    # 实际结果
    outcome_date: date
    outcome_price: float
    outcome: CaseOutcome
    price_change_percent: float

    # 案例描述
    description: str
    thesis: str
    key_evidence: List[str]
    market_regime: str

    # 结果分析
    success_reasons: List[str]
    failure_reasons: List[str]
    lessons_learned: List[str]
    rule_ids: List[str] = field(default_factory=list)
    is_fixture: bool = True

    def __post_init__(self):
        validate_case(self)

    def decision_snapshot(self) -> DecisionSnapshot:
        return DecisionSnapshot(self.id, self.symbol, self.asset_class, self.original_date,
            self.original_price, self.original_status, self.alpha_thesis_score,
            self.market_pricing_score, self.trade_readiness_score, self.risk_governor_decision,
            self.thesis, tuple(self.key_evidence), self.market_regime)


class ReplayCaseLibrary:
    """回放案例库"""

    def __init__(self):
        self.cases: Dict[str, ReplayCase] = {}
        self._init_default_cases()

    def _init_default_cases(self):
        """初始化默认案例"""
        # 添加示例案例
        case = ReplayCase(
            id="CASE-001",
            title="好逻辑但价格已透支",
            case_type=CaseType.GOOD_LOGIC_PRICED_IN,
            symbol="NVDA",
            asset_class="US_STOCK",
            original_date=date(2025, 3, 1),
            original_price=800.0,
            original_status="Trade Ready",
            alpha_thesis_score=85,
            market_pricing_score=90,  # 市场已定价
            trade_readiness_score=75,
            risk_governor_decision="Pass",
            outcome_date=date(2025, 6, 1),
            outcome_price=750.0,
            outcome=CaseOutcome.FAILURE,
            price_change_percent=-6.25,
            description="AI 逻辑强，但价格在 3 月已充分定价，后续上涨空间有限",
            thesis="AI 数据中心建设推动 GPU 需求",
            key_evidence=["数据中心收入增长 400%", "CEO 确认需求强劲"],
            market_regime="Risk On",
            success_reasons=["逻辑判断正确", "证据准确"],
            failure_reasons=["市场定价程度低估", "拥挤度评估不足"],
            lessons_learned=["即使逻辑好，已定价的标的也要谨慎"],
            rule_ids=["PRICING_CROWDED_SKIP"],
        )
        self.cases[case.id] = case

    def add_case(self, case: ReplayCase):
        """添加案例；duplicate ids raise instead of silently overwriting."""
        if not isinstance(case, ReplayCase):
            raise ValueError("add_case requires a ReplayCase")
        validate_case(case)
        if case.id in self.cases:
            raise ValueError(f"duplicate case id: {case.id}")
        self.cases[case.id] = case

    def get_case(self, case_id: str) -> Optional[ReplayCase]:
        """获取案例"""
        return self.cases.get(case_id)

    def get_cases_by_type(self, case_type: CaseType) -> List[ReplayCase]:
        """按类型获取案例"""
        return [c for c in self.cases.values() if c.case_type == case_type]

    def get_cases_by_symbol(self, symbol: str) -> List[ReplayCase]:
        """按标的获取案例"""
        return [c for c in self.cases.values() if c.symbol == symbol]

    def get_all_cases(self) -> List[ReplayCase]:
        """获取所有案例"""
        return list(self.cases.values())

    def get_success_rate(self) -> float:
        """计算成功率"""
        total = len(self.cases)
        if total == 0:
            return 0.0
        success = sum(1 for c in self.cases.values() if c.outcome == CaseOutcome.SUCCESS)
        return success / total

    def get_success_rate_by_type(self, case_type: CaseType) -> float:
        """按类型计算成功率"""
        cases = self.get_cases_by_type(case_type)
        if not cases:
            return 0.0
        success = sum(1 for c in cases if c.outcome == CaseOutcome.SUCCESS)
        return success / len(cases)


class RuleValidator:
    """规则验证器"""

    def __init__(self, case_library: ReplayCaseLibrary):
        self.case_library = case_library
        self.validation_results: Dict[str, Dict] = {}

    def validate_rule(self, rule_id: str, rule_description: str,
                      rule: Optional[Callable[[DecisionSnapshot], bool]] = None,
                      min_cases: int = 30) -> Dict:
        """Descriptive case diagnostics, never a claim of validated performance."""
        if min_cases < 1:
            raise ValueError("min_cases must be positive")
        cases = self._find_relevant_cases(rule_id)
        result = {"rule_id": rule_id, "rule_description": rule_description,
            "valid": None, "status": "insufficient", "cases_tested": 0,
            "cases": [case.id for case in cases], "success_rate": None,
            "recommendation": "Insufficient evidence; require executable rule and out-of-sample evaluation"}
        if not cases or rule is None:
            return result
        accepted = []
        for case in cases:
            decision = rule(case.decision_snapshot())
            if not isinstance(decision, bool):
                raise ValueError("rule must return a boolean")
            if decision:
                accepted.append(case)
        result.update(cases_tested=len(cases), accepted_cases=[case.id for case in accepted],
            success_rate=(sum(c.outcome == CaseOutcome.SUCCESS for c in accepted) / len(accepted)
                          if accepted else None),
            status="insufficient" if len(cases) < min_cases else "diagnostic_only",
            fixture_cases=sum(c.is_fixture for c in cases))
        return result

    def _find_relevant_cases(self, rule_id: str) -> List[ReplayCase]:
        """找到相关案例"""
        return [case for case in self.case_library.get_all_cases() if rule_id in case.rule_ids]

    def validate_all_rules(self, rules: Dict[str, str]) -> Dict[str, Dict]:
        """验证所有规则"""
        results = {}
        for rule_id, description in rules.items():
            results[rule_id] = self.validate_rule(rule_id, description)
        return results


class PerformanceReport:
    """性能报告"""

    def __init__(self, case_library: ReplayCaseLibrary):
        self.case_library = case_library

    def generate_report(self) -> Dict:
        """生成性能报告"""
        cases = self.case_library.get_all_cases()

        # 基础统计
        total_cases = len(cases)
        success_cases = sum(1 for c in cases if c.outcome == CaseOutcome.SUCCESS)
        failure_cases = sum(1 for c in cases if c.outcome == CaseOutcome.FAILURE)
        partial_cases = sum(1 for c in cases if c.outcome == CaseOutcome.PARTIAL)

        # 按类型统计
        type_stats = {}
        for case_type in CaseType:
            type_cases = self.case_library.get_cases_by_type(case_type)
            if type_cases:
                type_success = sum(1 for c in type_cases if c.outcome == CaseOutcome.SUCCESS)
                type_stats[case_type.value] = {
                    "total": len(type_cases),
                    "success": type_success,
                    "success_rate": type_success / len(type_cases),
                }

        # 平均价格变化
        avg_change = sum(c.price_change_percent for c in cases) / total_cases if total_cases > 0 else 0

        return {
            "mode": "case_label_statistics",
            "performance_validated": False,
            "fixture_cases": sum(case.is_fixture for case in cases),
            "summary": {
                "total_cases": total_cases,
                "success": success_cases,
                "failure": failure_cases,
                "partial": partial_cases,
                "success_rate": success_cases / total_cases if total_cases > 0 else 0,
                "avg_price_change": avg_change,
            },
            "by_type": type_stats,
            "top_lessons": self._get_top_lessons(cases),
            "common_failures": self._get_common_failures(cases),
        }

    def _get_top_lessons(self, cases: List[ReplayCase]) -> List[str]:
        """获取最重要的经验"""
        all_lessons = []
        for case in cases:
            all_lessons.extend(case.lessons_learned)

        # 统计频率
        lesson_count = {}
        for lesson in all_lessons:
            lesson_count[lesson] = lesson_count.get(lesson, 0) + 1

        # 排序并返回前 5
        sorted_lessons = sorted(lesson_count.items(), key=lambda x: x[1], reverse=True)
        return [lesson for lesson, _ in sorted_lessons[:5]]

    def _get_common_failures(self, cases: List[ReplayCase]) -> List[str]:
        """获取常见失败原因"""
        all_failures = []
        for case in cases:
            if case.outcome == CaseOutcome.FAILURE:
                all_failures.extend(case.failure_reasons)

        # 统计频率
        failure_count = {}
        for failure in all_failures:
            failure_count[failure] = failure_count.get(failure, 0) + 1

        # 排序并返回前 5
        sorted_failures = sorted(failure_count.items(), key=lambda x: x[1], reverse=True)
        return [failure for failure, _ in sorted_failures[:5]]


# 全局实例
replay_case_library = ReplayCaseLibrary()
rule_validator = RuleValidator(replay_case_library)
performance_report = PerformanceReport(replay_case_library)


def main():
    """示例用法"""
    # 生成性能报告
    report = performance_report.generate_report()

    print("=== BSHL Alpha Skill 回放性能报告 ===\n")
    print(f"总案例数: {report['summary']['total_cases']}")
    print(f"成功率: {report['summary']['success_rate']*100:.1f}%")
    print(f"平均价格变化: {report['summary']['avg_price_change']:+.2f}%")

    print("\n按类型统计:")
    for case_type, stats in report['by_type'].items():
        print(f"  {case_type}: {stats['success_rate']*100:.1f}% ({stats['success']}/{stats['total']})")

    print("\n最重要的经验:")
    for i, lesson in enumerate(report['top_lessons'], 1):
        print(f"  {i}. {lesson}")

    print("\n常见失败原因:")
    for i, failure in enumerate(report['common_failures'], 1):
        print(f"  {i}. {failure}")


if __name__ == "__main__":
    main()
