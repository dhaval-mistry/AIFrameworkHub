"""Educational hybrid scoring: financial facts in Python, judgments from agents.

No CrewAI imports or provider calls belong here. The thresholds are transparent
MVP heuristics, not calibrated investment ratings or industry-specific models.
"""

from dataclasses import asdict, dataclass
from decimal import ROUND_HALF_UP, Decimal
from math import isfinite
from statistics import median

from ..models.financial import CompanyFinancials, FinancialResearchResult
from ..models.market import MarketAnalysisResult
from ..models.ranking import (
    CompanyQualitativeAssessment,
    HybridScoringResult,
    QuantitativeAssessment,
    RankedCompany,
    ScoreBreakdown,
)
from ..models.risk import RiskAnalysisResult
from .scoring import rank_companies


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


def _company_map(companies):
    mapping = {c.ticker.strip().upper(): c for c in companies}
    if "" in mapping or len(mapping) != len(companies):
        raise ValueError("Empty or duplicate company tickers in scoring inputs.")
    return mapping


def _evidence_matches(assessment, sources) -> bool:
    # References must already exist in accepted research, not new LLM URLs.
    available = {str(s.url) for s in sources if s.evidence.strip()}
    return all(str(url) in available for url in assessment.evidence_urls)


def rank_hybrid_companies(
    financials: FinancialResearchResult,
    market: MarketAnalysisResult,
    risks: RiskAnalysisResult,
    assessments: list[CompanyQualitativeAssessment],
    rules: QuantitativeRules = DEFAULT_RULES,
) -> HybridScoringResult:
    """Combine authoritative financial data with evidence-bound judgments.

    All research candidates are considered, even if the agent omits an
    assessment. Missing data produces an exclusion, never a zero score.
    """
    for research in (market, risks):
        if (
            research.research_date != financials.research_date
            or research.industry.strip().casefold()
            != financials.industry.strip().casefold()
        ):
            raise ValueError("Research dates and industries must match before scoring.")
    finances = _company_map(financials.companies)
    markets = _company_map(market.companies)
    risk_map = _company_map(risks.companies)
    judgments = _company_map(assessments)
    if set(markets) != set(finances) or set(risk_map) != set(finances):
        raise ValueError(
            "Validated financial, market and risk company sets must match."
        )
    if set(judgments) - set(finances):
        raise ValueError("Qualitative assessment contains an unexpected company.")

    candidates, excluded = [], {}
    for ticker in sorted(finances):
        company = finances[ticker]
        quant = calculate_quantitative_scores(company, rules)
        reasons = list(quant.exclusion_reasons)
        # Single-statement ratios need a dated period; market multiples need
        # a quote/valuation date. Do not infer either date from an LLM prompt.
        if (
            company.period_end_date is None
            or company.publication_date is None
            or not company.period_end_date
            <= company.publication_date
            <= financials.research_date
        ):
            reasons.append(
                "A valid statement period end and publication date are required."
            )
        if (
            company.valuation_date is None
            or company.publication_date is None
            or not company.publication_date
            <= company.valuation_date
            <= financials.research_date
        ):
            reasons.append(
                "A valuation date between statement publication and research date is required."
            )
        if not company.fiscal_period.strip() or not company.currency.strip():
            reasons.append("Fiscal period and currency must be identified.")

        judgment = judgments.get(ticker)
        if judgment is None:
            reasons.append("Missing qualitative assessment.")
        else:
            market_sources = [
                *markets[ticker].sources,
                *(s for d in markets[ticker].developments for s in d.sources),
            ]
            risk_sources = [
                s
                for r in [*risk_map[ticker].risks, *risks.industry_risks]
                for s in r.sources
            ]
            if not _evidence_matches(judgment.competitive_advantage, market_sources):
                reasons.append(
                    "Competitive evidence must reference this company's validated market research."
                )
            if not _evidence_matches(judgment.risk_profile, risk_sources):
                reasons.append(
                    "Risk evidence must reference validated company or industry risks."
                )
        if reasons:
            excluded[ticker] = reasons
            continue

        # Peer P/E is descriptive only and requires an exact conservative match.
        # Never compare annual/quarterly statements or different valuation dates.
        peers = [
            _trailing_pe(peer)
            for key, peer in finances.items()
            if key != ticker
            and peer.publication_date is not None
            and peer.period_end_date is not None
            and peer.valuation_date is not None
            and peer.period_end_date
            <= peer.publication_date
            <= peer.valuation_date
            <= financials.research_date
            and (
                peer.fiscal_period.strip(),
                peer.period_end_date,
                peer.currency.upper(),
                peer.valuation_date,
            )
            == (
                company.fiscal_period.strip(),
                company.period_end_date,
                company.currency.upper(),
                company.valuation_date,
            )
        ]
        peers = [value for value in peers if value is not None]
        if peers and _trailing_pe(company) is not None:
            quant.explanations["valuation"] += (
                f" Comparable peer median trailing P/E={median(peers):g} ({len(peers)} peers); descriptive only."
            )
        else:
            quant.limitations.append(
                "No matching positive-earnings peer P/E comparison available."
            )
        candidates.append(
            RankedCompany(
                company_name=company.company_name,
                ticker=ticker,
                rank=1,
                weighted_score=0,
                scores=ScoreBreakdown(
                    financial_strength=quant.financial_strength,
                    growth_potential=quant.growth_potential,
                    valuation=quant.valuation,
                    competitive_advantage=judgment.competitive_advantage.score,
                    risk_profile=judgment.risk_profile.score,
                ),
                ranking_reason=judgment.competitive_advantage.explanation
                + " "
                + judgment.risk_profile.explanation,
                strengths=list(markets[ticker].competitive_advantages),
                concerns=[r.title for r in risk_map[ticker].risks],
                limitations=[
                    *financials.limitations,
                    *company.limitations,
                    *market.limitations,
                    *markets[ticker].limitations,
                    *risks.limitations,
                    *risk_map[ticker].limitations,
                    *quant.limitations,
                    *judgment.competitive_advantage.limitations,
                    *judgment.risk_profile.limitations,
                ],
                score_explanations={
                    **quant.explanations,
                    "competitive_advantage": judgment.competitive_advantage.explanation,
                    "risk_profile": judgment.risk_profile.explanation,
                },
                qualitative_assessment=judgment,
            )
        )
    return HybridScoringResult(
        companies=rank_companies(candidates),
        excluded_companies=excluded,
        methodology="Educational hybrid v1: Python financial/growth/valuation; LLM competition/risk; weights 30/25/20/15/10. Not validated investment ratings.",
        rules=asdict(rules),
    )
