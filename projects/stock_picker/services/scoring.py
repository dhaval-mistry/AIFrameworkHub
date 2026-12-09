
"""Deterministic scoring logic independent of AI frameworks."""

from decimal import Decimal, ROUND_HALF_UP

from ..models.ranking import ScoreBreakdown, RankedCompany


# Centralized business rules for weighted stock evaluation.
SCORE_WEIGHTS = {
    "financial_strength": Decimal("0.30"),
    "growth_potential": Decimal("0.25"),
    "valuation": Decimal("0.20"),
    "competitive_advantage": Decimal("0.15"),
    "risk_profile": Decimal("0.10"),
}


def calculate_weighted_score(scores: ScoreBreakdown) -> float:
    """Calculate a weighted score between 0 and 100."""

    total = sum(
        Decimal(str(getattr(scores, category))) * weight
        for category, weight in SCORE_WEIGHTS.items()
    )

    # Apply consistent rounding across all companies.
    return float(
        total.quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
    )


def rank_companies(
    companies: list[RankedCompany],
) -> list[RankedCompany]:
    """Recalculate weighted scores and rank companies.

    Python controls the final calculation and ranking.
    Original company objects remain unchanged.
    """

    # Prevent the same company from being evaluated twice.
    tickers = [
        company.ticker.strip().upper()
        for company in companies
    ]

    if len(tickers) != len(set(tickers)):
        raise ValueError("Duplicate company tickers detected.")

    # Recalculate scores instead of trusting LLM calculations.
    evaluated = [
        company.model_copy(
            update={
                "weighted_score": calculate_weighted_score(
                    company.scores
                )
            }
        )
        for company in companies
    ]

    # Sort by highest score, then ticker for consistent tie-breaking.
    ordered = sorted(
        evaluated,
        key=lambda company: (
            -company.weighted_score,
            company.ticker.strip().upper(),
        ),
    )

    # Assign sequential ranks without modifying original objects.
    return [
        company.model_copy(update={"rank": position})
        for position, company in enumerate(ordered, start=1)
    ]
