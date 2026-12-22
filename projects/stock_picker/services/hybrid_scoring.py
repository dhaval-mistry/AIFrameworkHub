"""Educational hybrid scoring: financial facts in Python, judgments from agents.

No CrewAI imports or provider calls belong here. The thresholds are transparent
MVP heuristics, not calibrated investment ratings or industry-specific models.
"""

from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_UP, Decimal
from math import isfinite

from ..models.financial import CompanyFinancials
from ..models.ranking import QuantitativeAssessment


@dataclass(frozen=True)
class QuantitativeRules:
    """Tune heuristic anchors explicitly; weights remain in scoring.py."""

    profit_margin_target: float = 20
    cash_flow_margin_target: float = 20
    net_cash_floor_pct: float = -50
    net_cash_ceiling_pct: float = 50
    operating_margin_target: float = 25
    gross_margin_target: float = 60
    growth_floor_pct: float = -10
    growth_ceiling_pct: float = 30
    pe_cheap: float = 10
    pe_expensive: float = 40
    minimum_strength_components: int = 2

    def __post_init__(self):
        if not all(isfinite(v) for v in asdict(self).values()):
            raise ValueError("Scoring anchors must be finite.")
        for name in (
            "profit_margin_target",
            "cash_flow_margin_target",
            "operating_margin_target",
            "gross_margin_target",
        ):
            if getattr(self, name) <= 0:
                raise ValueError("Margin targets must be positive.")
        if not (
            self.net_cash_floor_pct < self.net_cash_ceiling_pct
            and self.growth_floor_pct < self.growth_ceiling_pct
            and 0 < self.pe_cheap < self.pe_expensive
            and 2 <= self.minimum_strength_components <= 4
            and isinstance(self.minimum_strength_components, int)
        ):
            raise ValueError("Invalid scoring ranges or minimum-data requirement.")


DEFAULT_RULES = QuantitativeRules()


def _finite(value: float | None) -> bool:
    return value is not None and isfinite(value)


def _round(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _scale(value: float, lower: float, upper: float) -> float:
    if value <= lower:
        return 0.0
    if value >= upper:
        return 100.0
    return 100 * ((value - lower) / (upper - lower))


def _trailing_pe(company: CompanyFinancials) -> float | None:
    """A positive multiple alone does not make loss-making earnings meaningful."""
    earnings = [
        v
        for v in (company.net_income_millions, company.earnings_per_share)
        if _finite(v)
    ]
    if (
        earnings
        and all(v > 0 for v in earnings)
        and _finite(company.pe_ratio)
        and company.pe_ratio > 0
    ):
        return company.pe_ratio
    return None


def calculate_quantitative_scores(
    company: CompanyFinancials,
    rules: QuantitativeRules = DEFAULT_RULES,
) -> QuantitativeAssessment:
    """Score one validated statement without imputing missing metrics.

    Profit/FCF ratios use one company's statement, never mixed peer periods.
    Peers do not affect these absolute scores, so cohort changes cannot change
    an otherwise identical company's quantitative scores.
    """
    result = QuantitativeAssessment()
    components: dict[str, float] = {}
    details: list[str] = []
    revenue = company.revenue_millions
    if not _finite(revenue) or revenue <= 0:
        result.exclusion_reasons.append("Positive finite revenue is required.")
    else:
        if _finite(company.net_income_millions):
            margin = (company.net_income_millions / revenue) * 100
            components["profitability"] = _scale(margin, 0, rules.profit_margin_target)
            details.append(
                f"net margin {margin:.2f}% -> {components['profitability']:.2f}"
            )
        if _finite(company.free_cash_flow_millions):
            margin = (company.free_cash_flow_millions / revenue) * 100
            components["cash_flow"] = _scale(margin, 0, rules.cash_flow_margin_target)
            details.append(f"FCF margin {margin:.2f}% -> {components['cash_flow']:.2f}")
        cash, debt = company.cash_and_equivalents_millions, company.total_debt_millions
        if _finite(cash) and _finite(debt) and cash >= 0 and debt >= 0:
            net_cash = ((cash - debt) / revenue) * 100
            components["balance"] = _scale(
                net_cash, rules.net_cash_floor_pct, rules.net_cash_ceiling_pct
            )
            details.append(
                f"net cash/revenue {net_cash:.2f}% -> {components['balance']:.2f}"
            )

    margins = []
    for name, target in (
        ("operating_margin_pct", rules.operating_margin_target),
        ("gross_margin_pct", rules.gross_margin_target),
    ):
        value = getattr(company, name)
        if _finite(value):
            score = _scale(value, 0, target)
            margins.append(score)
            details.append(f"{name} {value:.2f}% -> {score:.2f}")
    if margins:
        components["margins"] = sum(margins) / len(margins)
    if (
        len(components) >= rules.minimum_strength_components
        and _finite(revenue)
        and revenue > 0
    ):
        result.financial_strength = _round(sum(components.values()) / len(components))
    else:
        result.exclusion_reasons.append(
            f"Financial strength requires {rules.minimum_strength_components} of 4 components."
        )
    missing = {"profitability", "cash_flow", "balance", "margins"} - components.keys()
    if missing:
        result.limitations.append(
            "Unavailable strength components: " + ", ".join(sorted(missing))
        )
    result.explanations["financial_strength"] = (
        "; ".join(details)
        + "; equal mean of available profitability, FCF, balance and margin components."
    )

    growth = company.revenue_growth_yoy_pct
    if _finite(growth):
        result.growth_potential = _round(
            _scale(growth, rules.growth_floor_pct, rules.growth_ceiling_pct)
        )
        result.explanations["growth_potential"] = (
            f"Revenue growth YoY {growth:.2f}%; linear anchors "
            f"{rules.growth_floor_pct}%=0, {rules.growth_ceiling_pct}%=100."
        )
    else:
        result.exclusion_reasons.append(
            "Finite reported revenue growth YoY is required."
        )
    result.limitations.append(
        "Growth uses revenue YoY only; no earnings-growth series is available."
    )

    multiples = []
    trailing = _trailing_pe(company)
    if trailing is not None:
        multiples.append(("P/E", trailing))
    else:
        result.limitations.append(
            "Trailing P/E unavailable: needs positive ratio and supported positive earnings."
        )
    if _finite(company.forward_pe_ratio) and company.forward_pe_ratio > 0:
        multiples.append(("forward P/E", company.forward_pe_ratio))
        result.limitations.append(
            "Forward P/E relies on researched forecasts, not realized earnings."
        )
    else:
        result.limitations.append("Positive finite forward P/E unavailable.")
    if multiples:
        result.valuation = _round(
            sum(
                100 - _scale(v, rules.pe_cheap, rules.pe_expensive)
                for _, v in multiples
            )
            / len(multiples)
        )
        result.explanations["valuation"] = (
            "; ".join(f"{label}={v:g}" for label, v in multiples)
            + f"; mean inverse-linear score, <= {rules.pe_cheap}=100, >= {rules.pe_expensive}=0."
        )
    else:
        result.exclusion_reasons.append(
            "At least one meaningful positive P/E or forward P/E is required."
        )
    return result
