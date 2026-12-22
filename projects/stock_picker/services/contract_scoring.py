"""Coverage-aware scoring using the existing quantitative formulas and weights."""

from decimal import ROUND_HALF_UP, Decimal

from ..models.financial import CompanyFinancials
from ..models.ranking import ContractScoringResult, CoveredCompany
from .hybrid_scoring import calculate_quantitative_scores
from .research_contracts import evidence_ids, parameters
from .scoring import SCORE_WEIGHTS

METRICS = {
    "F01": "revenue_millions",
    "F02": "revenue_growth_yoy_pct",
    "F03": "net_income_millions",
    "F04": "gross_margin_pct",
    "F05": "operating_margin_pct",
    "F06": "total_debt_millions",
    "F07": "cash_and_equivalents_millions",
    "F08": "free_cash_flow_millions",
    "F09": "earnings_per_share",
    "F10": "pe_ratio",
    "F11": "forward_pe_ratio",
}
QUANT = ("financial_strength", "growth_potential", "valuation")


def score_research(inputs, analysis, minimum_coverage=60):
    """Score approved research deterministically; no LLM call happens here.

    Python computes financial strength, growth and valuation from AVAILABLE
    financial parameters only; the LLM's two judgments supply competitive
    advantage and risk profile. Missing categories are left out and the
    remaining weights are renormalized, never filled with zero. A company is
    ranked only if its weighted coverage reaches ``minimum_coverage`` and two
    quantitative categories are available; otherwise it is listed as
    unscorable with reasons. Ranks compare only identical category sets.
    """
    if not 0 <= minimum_coverage <= 100:
        raise ValueError("Invalid minimum coverage.")
    validate_analysis(inputs, analysis)
    identities = {c.ticker.upper(): c for c in inputs.discovery.companies}
    finances = {c.ticker.upper(): c for c in inputs.financial.companies}
    markets = {c.ticker.upper(): c for c in inputs.market.companies}
    risks = {c.ticker.upper(): c for c in inputs.risk.companies}
    judgments = {c.ticker.upper(): c for c in analysis.companies}
    candidates = []
    excluded = {}
    for ticker, identity in identities.items():
        financial = finances[ticker]
        # This projection supplies only AVAILABLE values; v1 formulas cannot
        # accidentally consume an UNVERIFIED numeric claim or mix new periods.
        legacy = CompanyFinancials(
            company_name=identity.company_name,
            ticker=ticker,
            fiscal_period="Approved compatible period",
            currency=financial.F01.currency or "Unknown",
            **{
                name: getattr(financial, key).value
                if getattr(financial, key).status == "AVAILABLE"
                else None
                for key, name in METRICS.items()
            },
        )
        quantitative = calculate_quantitative_scores(legacy)
        scores = {k: getattr(quantitative, k) for k in QUANT}
        judgment = judgments[ticker]
        for category, research in (
            ("competitive_advantage", markets[ticker]),
            ("risk_profile", risks[ticker]),
        ):
            parameter = getattr(judgment, category)
            scores[category] = (
                parameter.value if parameter.status == "AVAILABLE" else None
            )
        usable = [k for k, v in scores.items() if v is not None]
        coverage = float(sum(SCORE_WEIGHTS[k] for k in usable) * 100)
        missing = [k for k in SCORE_WEIGHTS if k not in usable]
        reasons = []
        if coverage < minimum_coverage:
            reasons.append(
                f"Coverage {coverage:g}% is below required {minimum_coverage:g}%."
            )
        if sum(scores[k] is not None for k in QUANT) < 2:
            reasons.append("At least two quantitative scoring categories are required.")
        total = None
        if not reasons:
            denominator = sum(SCORE_WEIGHTS[k] for k in usable)
            total = float(
                (
                    sum(Decimal(str(scores[k])) * SCORE_WEIGHTS[k] for k in usable)
                    / denominator
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            )
        else:
            excluded[ticker] = reasons
        candidates.append(
            CoveredCompany(
                company_name=identity.company_name,
                ticker=ticker,
                scores=scores,
                weighted_score=total,
                rank=None,
                ranking_group="|".join(usable) if not reasons else None,
                coverage=coverage,
                missing_categories=missing,
                assessment_status="UNSCORABLE"
                if reasons
                else (
                    "COMPLETE"
                    if not missing
                    and all(
                        p.status == "AVAILABLE"
                        for research in (
                            identity,
                            financial,
                            markets[ticker],
                            risks[ticker],
                        )
                        for p in parameters(research).values()
                    )
                    else "PROVISIONAL"
                ),
                reasons=reasons,
                limitations=[
                    *quantitative.limitations,
                    *quantitative.exclusion_reasons,
                ],
                score_explanations={
                    **quantitative.explanations,
                    "competitive_advantage": judgment.competitive_advantage.reason,
                    "risk_profile": judgment.risk_profile.reason,
                },
            )
        )
    # No total order between coverage groups. A rank is meaningful only inside
    # one exact category set; equal weight coverage alone is not comparability.
    groups = {c.ranking_group for c in candidates if c.ranking_group}
    ranked = []
    for group in sorted(
        groups, key=lambda g: (-sum(SCORE_WEIGHTS[k] for k in g.split("|")), g)
    ):
        cohort = sorted(
            (c for c in candidates if c.ranking_group == group),
            key=lambda c: (-c.weighted_score, c.ticker),
        )
        for rank, c in enumerate(cohort, 1):
            c.rank = rank
        ranked.extend(cohort)
    return ContractScoringResult(
        companies=ranked,
        company_assessments=candidates,
        excluded_companies=excluded,
        methodology="Original five weights; available weights normalized. Rank only within identical available-category sets. Unknown is not zero or high risk.",
        minimum_coverage=minimum_coverage,
        analysis=analysis.analysis,
        qualitative_assessments=analysis.companies,
    )


def validate_analysis(inputs, analysis):
    """Preflight every identity/reference before any scoring invocation."""
    from .report_assembly import validate_narrative, validate_text_references

    validate_narrative(analysis, inputs)
    expected = {c.ticker.upper() for c in inputs.discovery.companies}
    received = [c.ticker.upper() for c in analysis.companies]
    from .research_contracts import validate_company_scope

    validate_company_scope(expected, received, "Ranking")
    markets = {c.ticker.upper(): c for c in inputs.market.companies}
    risks = {c.ticker.upper(): c for c in inputs.risk.companies}
    for judgment in analysis.companies:
        ticker = judgment.ticker.upper()
        for category, research in (
            ("competitive_advantage", markets[ticker]),
            ("risk_profile", risks[ticker]),
        ):
            parameter = getattr(judgment, category)
            available = evidence_ids(
                research, available_only=parameter.status == "AVAILABLE"
            )
            if not set(parameter.evidence_ids) <= available:
                raise ValueError(
                    f"{ticker}: Qualitative {category} must cite its approved research parameters."
                )
            validate_text_references(parameter.reason, available)
