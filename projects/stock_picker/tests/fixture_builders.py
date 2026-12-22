"""Synthetic research builders shared by offline tests; never used by the app.

These builders produce the older free-form research shapes because they are
easy to read and edit in tests. ``contract_fixtures.migrate`` converts them into
the closed Discovery/Financial/Market/Risk contracts that the live guardrails
approve, registering synthetic evidence records on the way.

The two discovery classes below are test-only: the application approves
``DiscoveryContract``, so the former application models were removed.
"""

from datetime import date, timedelta

from pydantic import BaseModel, Field

from projects.stock_picker.models.common import ResearchSource
from projects.stock_picker.models.financial import (
    CompanyFinancials,
    FinancialResearchResult,
)
from projects.stock_picker.models.market import (
    CompanyMarketAnalysis,
    MarketAnalysisResult,
    MarketDevelopment,
)
from projects.stock_picker.models.risk import (
    CompanyRiskAnalysis,
    RiskAnalysisResult,
    RiskFinding,
)

# A fixed date keeps date-window checks deterministic.
RESEARCH_DATE = date(2026, 12, 7)
NEWS_DAYS = 90
TICKERS = ("AAA", "BBB")


class SyntheticCompany(BaseModel):
    """Readable discovery row; ``migrate`` maps it to D01-D06 parameters."""

    company_name: str
    ticker: str
    exchange: str
    industry: str
    business_summary: str
    discovery_reason: str
    recent_developments: list[str] = Field(default_factory=list)
    sources: list[ResearchSource] = Field(min_length=1)


class SyntheticDiscovery(BaseModel):
    """Readable discovery envelope; tests may also store it as a snapshot."""

    research_date: date
    industry: str
    industry_summary: str
    companies: list[SyntheticCompany]
    limitations: list[str] = Field(default_factory=list)


def create_company(ticker: str = "AAA") -> SyntheticCompany:
    """Create a synthetic discovery candidate with one supporting source."""
    return SyntheticCompany(
        company_name=f"Test Company {ticker}",
        ticker=ticker,
        exchange="NASDAQ",
        industry="Technology",
        business_summary="Synthetic technology company.",
        discovery_reason="Synthetic research finding.",
        recent_developments=["New product announcement."],
        sources=[
            ResearchSource(
                title="Synthetic company announcement",
                url="https://example.com/company",
                published_date=RESEARCH_DATE,
                evidence="Company announced a new product.",
            )
        ],
    )


def create_result(companies: list[SyntheticCompany]) -> SyntheticDiscovery:
    """Wrap synthetic candidates in a discovery result for RESEARCH_DATE."""
    return SyntheticDiscovery(
        research_date=RESEARCH_DATE,
        industry="Technology",
        industry_summary="Synthetic industry research.",
        companies=companies,
    )


def create_financials(ticker: str) -> CompanyFinancials:
    """Synthetic quarterly financials for one company."""
    return CompanyFinancials(
        company_name=f"Company {ticker}",
        ticker=ticker,
        fiscal_period="Q3 2026",
        currency="USD",
        period_end_date=date(2026, 9, 30),
        publication_date=date(2026, 10, 25),
        revenue_millions=1000,
        revenue_growth_yoy_pct=15,
        net_income_millions=200,
        total_debt_millions=300,
        cash_and_equivalents_millions=500,
        free_cash_flow_millions=150,
        sources=[
            ResearchSource(
                title="Sample financial report",
                url="https://example.com/financials",
                published_date=date(2026, 10, 25),
                evidence="Synthetic quarterly financial data.",
            )
        ],
    )


def create_financial_result() -> FinancialResearchResult:
    return FinancialResearchResult(
        research_date=RESEARCH_DATE,
        industry="Technology",
        companies=[create_financials(t) for t in TICKERS],
    )


def _market_source() -> ResearchSource:
    return ResearchSource(
        title="Synthetic market announcement",
        url="https://example.com/market",
        published_date=RESEARCH_DATE - timedelta(days=1),
        evidence="Synthetic company announced a product.",
    )


def create_market_company(ticker: str) -> CompanyMarketAnalysis:
    return CompanyMarketAnalysis(
        company_name=f"Synthetic Company {ticker}",
        ticker=ticker,
        market_sentiment="mixed",
        competitive_position="Synthetic competitive position.",
        sources=[_market_source()],
        developments=[
            MarketDevelopment(
                title="Synthetic product announcement",
                event_date=RESEARCH_DATE - timedelta(days=1),
                category="product",
                summary="Synthetic development.",
                impact="positive",
                impact_reason="Synthetic demand opportunity.",
                sources=[_market_source()],
            )
        ],
    )


def create_market_result() -> MarketAnalysisResult:
    return MarketAnalysisResult(
        research_date=RESEARCH_DATE,
        industry="Technology",
        news_days=NEWS_DAYS,
        industry_outlook="Synthetic industry outlook.",
        companies=[create_market_company(t) for t in TICKERS],
    )


def create_risk() -> RiskFinding:
    return RiskFinding(
        title="Synthetic competitive risk",
        category="competitive",
        description="Synthetic rivals may reduce demand.",
        severity="moderate",
        likelihood="moderate",
        potential_impact="Synthetic margins may decline.",
        sources=[
            ResearchSource(
                title="Synthetic risk evidence",
                url="https://example.com/risk",
                published_date=RESEARCH_DATE - timedelta(days=1),
                evidence="Synthetic competitor announced a substitute product.",
            )
        ],
    )


def create_risk_company(ticker: str) -> CompanyRiskAnalysis:
    return CompanyRiskAnalysis(
        company_name=f"Synthetic Company {ticker}",
        ticker=ticker,
        overall_risk="moderate",
        assessment_reason="Synthetic evidence supports moderate competitive risk.",
        risks=[create_risk()],
    )


def create_risk_result() -> RiskAnalysisResult:
    return RiskAnalysisResult(
        research_date=RESEARCH_DATE,
        industry="Technology",
        companies=[create_risk_company(t) for t in TICKERS],
    )
