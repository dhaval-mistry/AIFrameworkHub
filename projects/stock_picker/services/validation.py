
"""Business validation rules independent of AI frameworks."""

from datetime import date, timedelta

from ..models.common import ResearchSource
from ..models.company import CompanyDiscoveryResult
from ..models.financial import FinancialResearchResult
from ..models.market import MarketAnalysisResult
from ..models.ranking import HybridScoringResult, RankedCompany, StockRankingResult
from ..models.report import InvestmentResearchReport
from ..models.risk import RiskAnalysisResult, RiskFinding


def validate_company_discovery(
    result: CompanyDiscoveryResult,
    expected_date: date,
    company_count: int,
) -> list[str]:
    """Validate company discovery against business requirements.

    Return a list of validation errors.
    An empty list indicates successful validation.
    """

    errors: list[str] = []

    # Ensure the research uses the correct runtime date.
    if result.research_date != expected_date:
        errors.append(
            f"Research date must be {expected_date}."
        )

    # Do not exceed the requested number of companies.
    if len(result.companies) > company_count:
        errors.append(
            f"Return no more than {company_count} companies."
        )

    tickers: set[str] = set()

    for company in result.companies:
        ticker = company.ticker.strip().upper()

        # Reject missing ticker symbols.
        if not ticker:
            errors.append("Company ticker cannot be empty.")
            continue

        # Prevent duplicate companies.
        if ticker in tickers:
            errors.append(f"Duplicate company ticker: {ticker}")

        tickers.add(ticker)

        # Verify basic supporting evidence.
        if not company.sources:
            errors.append(
                f"{ticker} must have supporting sources."
            )

        for source in company.sources:

            if not source.evidence.strip():
                errors.append(
                    f"{ticker} contains empty source evidence."
                )

            # Reject sources dated after the research date.
            if (
                source.published_date is not None
                and source.published_date > expected_date
            ):
                errors.append(
                    f"{ticker} contains a future-dated source."
                )

    # Allow an empty result if insufficient evidence is disclosed.
    if not result.companies and not any(
        item.strip() for item in result.limitations
    ):
        errors.append(
            "Explain why no companies could be selected."
        )

    return errors



def validate_company_consistency(
    expected_tickers: list[str],
    actual_tickers: list[str],
) -> list[str]:
    """Validate company consistency between research stages.

    Prevent downstream agents from introducing new companies,
    returning duplicate companies, or silently omitting
    previously discovered companies.
    """

    errors: list[str] = []

    # Normalize ticker symbols for consistent comparison.
    expected = {
        ticker.strip().upper()
        for ticker in expected_tickers
    }

    actual = [
        ticker.strip().upper()
        for ticker in actual_tickers
    ]

    actual_set = set(actual)

    # Reject empty ticker symbols.
    if "" in actual_set:
        errors.append("Company ticker cannot be empty.")

    # Detect duplicate companies.
    if len(actual) != len(actual_set):
        errors.append("Duplicate company tickers detected.")

    # Detect companies not selected during discovery.
    unexpected = actual_set - expected

    if unexpected:
        errors.append(
            "Unexpected companies: "
            + ", ".join(sorted(unexpected))
        )

    # Detect companies omitted from research.
    missing = expected - actual_set

    if missing:
        errors.append(
            "Missing companies: "
            + ", ".join(sorted(missing))
        )

    return errors



def validate_financial_research(
    result: FinancialResearchResult,
    discovery: CompanyDiscoveryResult,
    expected_date: date,
    expected_industry: str,
) -> list[str]:
    """Validate financial research against trusted discovery results."""

    errors: list[str] = []

    # Validate the original research request.
    if result.research_date != expected_date:
        errors.append(
            f"Research date must be {expected_date}."
        )

    if (
        result.industry.strip().casefold()
        != expected_industry.strip().casefold()
    ):
        errors.append(
            f"Research industry must be {expected_industry}."
        )

    # Reuse our cross-task company consistency validator.
    errors.extend(
        validate_company_consistency(
            expected_tickers=[
                company.ticker
                for company in discovery.companies
            ],
            actual_tickers=[
                company.ticker
                for company in result.companies
            ],
        )
    )

    for company in result.companies:
        ticker = company.ticker.upper()

        # Financial statements must not refer to future periods.
        dates = {
            "Reporting period": company.period_end_date,
            "Publication date": company.publication_date,
            "Valuation date": company.valuation_date,
        }

        for label, value in dates.items():
            if value is not None and value > expected_date:
                errors.append(
                    f"{ticker}: {label} cannot be in the future."
                )

        # Actual financial results cannot be published
        # before the reporting period has ended.
        if (
            company.period_end_date is not None
            and company.publication_date is not None
            and company.publication_date < company.period_end_date
        ):
            errors.append(
                f"{ticker}: Publication date cannot precede "
                "the reporting period end."
            )

        # Missing financial information is acceptable,
        # but the agent must disclose the limitation.
        important_metrics = {
            "revenue": company.revenue_millions,
            "revenue growth": company.revenue_growth_yoy_pct,
            "net income": company.net_income_millions,
            "total debt": company.total_debt_millions,
            "cash": company.cash_and_equivalents_millions,
            "free cash flow": company.free_cash_flow_millions,
        }

        missing_metrics = [
            name
            for name, value in important_metrics.items()
            if value is None
        ]

        if missing_metrics and not any(
            item.strip() for item in company.limitations
        ):
            errors.append(
                f"{ticker}: Explain missing financial metrics: "
                + ", ".join(missing_metrics)
            )

        # Validate basic source evidence.
        for source in company.sources:

            if not source.evidence.strip():
                errors.append(
                    f"{ticker}: Source evidence cannot be empty."
                )

            if (
                source.published_date is not None
                and source.published_date > expected_date
            ):
                errors.append(
                    f"{ticker}: Future-dated source detected."
                )

    return errors


def validate_sources(
    sources: list[ResearchSource],
    expected_date: date,
    label: str,
) -> list[str]:
    """Validate basic evidence and source publication dates."""

    errors: list[str] = []

    for source in sources:
        if not source.evidence.strip():
            errors.append(
                f"{label}: Source evidence cannot be empty."
            )

        if (
            source.published_date is not None
            and source.published_date > expected_date
        ):
            errors.append(
                f"{label}: Future-dated source detected."
            )

    return errors


def validate_market_analysis(
    result: MarketAnalysisResult,
    discovery: CompanyDiscoveryResult,
    expected_date: date,
    expected_industry: str,
    expected_news_days: int,
) -> list[str]:
    """Validate market intelligence and news freshness."""

    errors: list[str] = []

    if result.research_date != expected_date:
        errors.append(
            f"Research date must be {expected_date}."
        )

    if (
        result.industry.strip().casefold()
        != expected_industry.strip().casefold()
    ):
        errors.append(
            f"Research industry must be {expected_industry}."
        )

    if result.news_days != expected_news_days:
        errors.append(
            f"News lookback must be {expected_news_days} days."
        )

    errors.extend(
        validate_company_consistency(
            [company.ticker for company in discovery.companies],
            [company.ticker for company in result.companies],
        )
    )

    # Calculate the earliest acceptable event date
    # using trusted runtime inputs.
    earliest_date = expected_date - timedelta(
        days=expected_news_days
    )

    for company in result.companies:
        ticker = company.ticker.upper()

        errors.extend(
            validate_sources(
                company.sources,
                expected_date,
                ticker,
            )
        )

        for development in company.developments:
            label = f"{ticker}: {development.title}"

            if development.event_date is not None:
                if development.event_date > expected_date:
                    errors.append(
                        f"{label}: Event date cannot be in the future."
                    )

                elif development.event_date < earliest_date:
                    errors.append(
                        f"{label}: Event is outside the requested "
                        "news lookback period."
                    )

            elif not any(
                item.strip() for item in company.limitations
            ):
                errors.append(
                    f"{label}: Explain the missing event date."
                )

            errors.extend(
                validate_sources(
                    development.sources,
                    expected_date,
                    label,
                )
            )

    return errors


def validate_risk_finding(
    risk: RiskFinding,
    expected_date: date,
    label: str,
) -> list[str]:
    """Validate an individual industry or company risk."""

    errors: list[str] = []

    if not risk.description.strip():
        errors.append(
            f"{label}: Risk description cannot be empty."
        )

    if not risk.potential_impact.strip():
        errors.append(
            f"{label}: Potential impact cannot be empty."
        )

    errors.extend(
        validate_sources(
            risk.sources,
            expected_date,
            label,
        )
    )

    return errors



def validate_risk_citations(
    result: RiskAnalysisResult, collected_urls: set[str]
) -> list[str]:
    """Require actual URL provenance; another generated citation is not proof.

    The adapter supplies execution evidence. This pure comparison does not
    access CrewAI state, storage or providers, and cannot verify claim truth.
    """
    errors = []
    findings = [
        *result.industry_risks,
        *(risk for company in result.companies for risk in company.risks),
    ]
    for risk in findings:
        for source in risk.sources:
            if str(source.url) not in collected_urls:
                errors.append(
                    f"{risk.title}: Rejected citation {source.url}: URL was not collected in this execution. Disclose missing evidence in limitations; do not invent citations."
                )
    return errors


def validate_risk_analysis(
    result: RiskAnalysisResult,
    discovery: CompanyDiscoveryResult,
    expected_date: date,
    expected_industry: str,
) -> list[str]:
    """Validate risk assessments against approved companies."""

    errors: list[str] = []

    if result.research_date != expected_date:
        errors.append(
            f"Research date must be {expected_date}."
        )

    if (
        result.industry.strip().casefold()
        != expected_industry.strip().casefold()
    ):
        errors.append(
            f"Research industry must be {expected_industry}."
        )

    errors.extend(
        validate_company_consistency(
            [company.ticker for company in discovery.companies],
            [company.ticker for company in result.companies],
        )
    )

    # Validate risks affecting the entire industry.
    for risk in result.industry_risks:
        errors.extend(
            validate_risk_finding(
                risk,
                expected_date,
                f"Industry: {risk.title}",
            )
        )

    for company in result.companies:
        ticker = company.ticker.upper()

        if not company.assessment_reason.strip():
            errors.append(
                f"{ticker}: Risk assessment requires an explanation."
            )

        if not company.risks and not any(
            item.strip() for item in company.limitations
        ):
            errors.append(
                f"{ticker}: Explain why no risks were identified."
            )

        for risk in company.risks:
            errors.extend(
                validate_risk_finding(
                    risk,
                    expected_date,
                    f"{ticker}: {risk.title}",
                )
            )

    return errors


def _text(value: str) -> str:
    """Ignore presentation whitespace/case, not the meaning of a statement."""
    return " ".join(value.split()).casefold()


def _validate_result_identity(
    result,
    expected_date: date,
    expected_industry: str,
    expected_risk_tolerance: str,
    expected_investment_horizon: str,
) -> list[str]:
    errors = []
    if result.research_date != expected_date:
        errors.append(f"Research date must be {expected_date}.")
    for field, expected in (
        ("industry", expected_industry),
        ("risk_tolerance", expected_risk_tolerance),
        ("investment_horizon", expected_investment_horizon),
    ):
        if _text(getattr(result, field)) != _text(expected):
            errors.append(f"{field} must remain {expected}.")
    return errors


def _validate_limitations(
    actual: list[str], expected: list[str], label: str
) -> list[str]:
    """Preserve explicit caveats; string checks cannot judge paraphrases."""
    missing = {_text(item) for item in expected if item.strip()} - {
        _text(item) for item in actual if item.strip()
    }
    if missing:
        return [
            f"{label}: Preserve material limitations verbatim: "
            + "; ".join(sorted(missing))
        ]
    return []


def _validate_exclusions(
    actual: dict[str, list[str]],
    expected: dict[str, list[str]],
) -> list[str]:
    def normalized(values):
        return {
            ticker.strip().upper(): {_text(reason) for reason in reasons}
            for ticker, reasons in values.items()
        }

    if (
        len(normalized(actual)) != len(actual)
        or any(
            not ticker.strip() or not reasons or any(not r.strip() for r in reasons)
            for ticker, reasons in actual.items()
        )
        or normalized(actual) != normalized(expected)
    ):
        return [
            "Excluded companies and exclusion reasons must match the authoritative result exactly."
        ]
    return []


def _validate_company_snapshot(
    actual: RankedCompany, expected: RankedCompany
) -> list[str]:
    """Compare saved results, never rerun or duplicate financial scoring."""
    ticker = expected.ticker.strip().upper()
    errors = []
    if _text(actual.company_name) != _text(expected.company_name):
        errors.append(f"{ticker}: Preserve the approved company name.")
    if actual.scores.model_dump() != expected.scores.model_dump():
        errors.append(f"{ticker}: Category scores must match the authoritative result.")
    if actual.weighted_score != expected.weighted_score:
        errors.append(
            f"{ticker}: weighted_score must remain {expected.weighted_score:.2f}."
        )
    if actual.rank != expected.rank:
        errors.append(f"{ticker}: rank must remain {expected.rank}.")
    if actual.qualitative_assessment != expected.qualitative_assessment:
        errors.append(
            f"{ticker}: Preserve the approved qualitative assessments and evidence."
        )
    if actual.score_explanations != expected.score_explanations:
        errors.append(f"{ticker}: Preserve the approved score explanations.")
    errors.extend(
        _validate_limitations(actual.limitations, expected.limitations, ticker)
    )
    return errors


def validate_stock_ranking(
    result: StockRankingResult,
    authoritative: HybridScoringResult,
    expected_date: date,
    expected_industry: str,
    expected_risk_tolerance: str,
    expected_investment_horizon: str,
) -> list[str]:
    """Require the agent ranking to preserve the latest successful tool output."""
    errors = _validate_result_identity(
        result,
        expected_date,
        expected_industry,
        expected_risk_tolerance,
        expected_investment_horizon,
    )
    expected = [company.ticker.strip().upper() for company in authoritative.companies]
    actual = [company.ticker.strip().upper() for company in result.companies]
    errors.extend(validate_company_consistency(expected, actual))
    if actual != expected:
        errors.append(
            "Ranking company order must match the authoritative scoring result."
        )
    reference = {c.ticker.strip().upper(): c for c in authoritative.companies}
    for company in result.companies:
        ticker = company.ticker.strip().upper()
        if ticker in reference:
            errors.extend(_validate_company_snapshot(company, reference[ticker]))
    errors.extend(
        _validate_exclusions(
            result.excluded_companies, authoritative.excluded_companies
        )
    )
    if _text(result.methodology) != _text(authoritative.methodology):
        errors.append(
            "Copy the authoritative scoring methodology, including its limitations."
        )
    if not expected and not any(item.strip() for item in result.limitations):
        errors.append(
            "Explain why the ranking has no eligible companies; do not invent candidates."
        )
    return errors


def validate_final_report(
    result: InvestmentResearchReport,
    approved: StockRankingResult,
    expected_date: date,
    expected_industry: str,
    expected_risk_tolerance: str,
    expected_investment_horizon: str,
) -> list[str]:
    """Allow narrative summaries, but protect structured numbers and caveats."""
    errors = _validate_result_identity(
        result,
        expected_date,
        expected_industry,
        expected_risk_tolerance,
        expected_investment_horizon,
    )
    if len(result.shortlisted_companies) > 3:
        errors.append("Shortlist must contain at most three companies.")
    reference = {c.ticker.strip().upper(): c for c in approved.companies}
    tickers = [c.ticker.strip().upper() for c in result.shortlisted_companies]
    if len(tickers) != len(set(tickers)):
        errors.append("Duplicate shortlist companies are not allowed.")
    unauthorized = set(tickers) - set(reference)
    if unauthorized:
        errors.append(
            "Unauthorized or excluded shortlist companies: "
            + ", ".join(sorted(unauthorized))
        )
    positions = {c.ticker.strip().upper(): i for i, c in enumerate(approved.companies)}
    order = [positions[ticker] for ticker in tickers if ticker in positions]
    if order != sorted(order):
        errors.append("Shortlist order must follow the approved ranking order.")
    for company in result.shortlisted_companies:
        ticker = company.ticker.strip().upper()
        if ticker in reference:
            errors.extend(_validate_company_snapshot(company, reference[ticker]))
    errors.extend(
        _validate_exclusions(result.excluded_companies, approved.excluded_companies)
    )
    required_limitations = [
        *approved.limitations,
        *(item for c in approved.companies for item in c.limitations),
    ]
    errors.extend(
        _validate_limitations(
            result.research_limitations,
            required_limitations,
            "Report research_limitations",
        )
    )
    if not result.shortlisted_companies and not any(
        s.strip() for s in result.research_limitations
    ):
        errors.append(
            "Explain the empty shortlist in research_limitations; do not fabricate recommendations."
        )
    if not result.executive_summary.strip() or not result.conclusion.strip():
        errors.append(
            "Provide a nonblank executive summary and conclusion, including an empty outcome."
        )
    return errors
