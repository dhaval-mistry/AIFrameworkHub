"""Structured financial research output models."""

from datetime import date

from pydantic import BaseModel, Field, field_validator

from shared.dates import publication_date

from .common import ResearchSource


class CompanyFinancials(BaseModel):
    """Represent financial research for an individual company."""

    company_name: str
    ticker: str

    fiscal_period: str = Field(
        description="Fiscal reporting period, such as Q3 FY2027."
    )

    period_end_date: date | None = None
    publication_date: date | None = None

    currency: str = Field(description="Reporting currency, such as USD.")

    revenue_millions: float | None = None
    revenue_growth_yoy_pct: float | None = None

    net_income_millions: float | None = None
    gross_margin_pct: float | None = None
    operating_margin_pct: float | None = None

    earnings_per_share: float | None = None

    total_debt_millions: float | None = None
    cash_and_equivalents_millions: float | None = None
    free_cash_flow_millions: float | None = None

    pe_ratio: float | None = None
    forward_pe_ratio: float | None = None

    valuation_date: date | None = None

    financial_strengths: list[str] = Field(default_factory=list)

    financial_weaknesses: list[str] = Field(default_factory=list)

    sources: list[ResearchSource] = Field(min_length=1)

    limitations: list[str] = Field(default_factory=list)

    @field_validator("publication_date", mode="before")
    @classmethod
    def normalize_publication(cls, value):
        # Fiscal period-end and valuation dates are calendar dates, not
        # publication instants; only publication_date is normalized here.
        return publication_date(value)


class FinancialResearchResult(BaseModel):
    """Financial research output for all selected companies."""

    research_date: date
    industry: str

    companies: list[CompanyFinancials]

    limitations: list[str] = Field(default_factory=list)
