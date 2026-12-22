"""Structured financial research output models."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, StrictFloat, field_validator, model_validator

from shared.dates import publication_date

from .common import ResearchParameter, ResearchSource, StrictContract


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

    sources: list[ResearchSource] = Field(default_factory=list)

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


class FinancialParameter(ResearchParameter[StrictFloat]):
    @field_validator("publication_date", mode="before")
    @classmethod
    def normalize_publication(cls, value):
        # Reuse the shared research calendar; period dates stay calendar dates.
        return publication_date(value)

    period_start: date | None
    period_end: date | None
    period_type: Literal["quarter", "annual", "TTM", "instant", "forecast"] | None
    publication_date: date | None
    currency: str | None
    unit: Literal["millions", "percent", "per_share", "ratio"] | None
    basis: Literal["GAAP", "non-GAAP", "not_applicable"] | None
    measure: Literal["reported", "free_cash_flow", "operating_cash_flow"] | None

    @model_validator(mode="after")
    def metadata(self):
        if self.status == "AVAILABLE":
            if any(
                getattr(self, k) is None
                for k in (
                    "period_end",
                    "period_type",
                    "publication_date",
                    "currency",
                    "unit",
                    "basis",
                    "measure",
                )
            ):
                raise ValueError(
                    "Available financial values require reporting metadata."
                )
            if (
                self.period_type != "forecast"
                and self.period_end > self.publication_date
            ):
                raise ValueError("Publication date cannot precede period end.")
            if self.period_start and self.period_start > self.period_end:
                raise ValueError("Reporting period start cannot follow its end.")
            # A start date is optional, even for quarter/annual/TTM figures.
            # Companies usually state only "quarter ended October 25", and
            # Python must never derive a start date the source does not give.
            # The required period type and end date identify the period;
            # financial_compatibility_errors still requires all statement
            # figures to share one start/end/type/basis/currency signature.
            if not self.currency.strip():
                raise ValueError("Available financial values require a currency.")
            from math import isfinite

            if not isfinite(self.value):
                raise ValueError("Financial values must be finite.")
        return self


class FinancialCompanyContract(StrictContract):
    ticker: str
    F01: FinancialParameter
    F02: FinancialParameter
    F03: FinancialParameter
    F04: FinancialParameter
    F05: FinancialParameter
    F06: FinancialParameter
    F07: FinancialParameter
    F08: FinancialParameter
    F09: FinancialParameter
    F10: FinancialParameter
    F11: FinancialParameter

    @model_validator(mode="after")
    def compatible(self):
        from projects.stock_picker.services.research_validation import (
            financial_compatibility_errors,
        )

        errors = financial_compatibility_errors(
            {
                key: getattr(self, key)
                for key in type(self).model_fields
                if key != "ticker"
            }
        )
        if errors:
            raise ValueError(
                "; ".join(
                    f"{key}: {'; '.join(reasons)}" for key, reasons in errors.items()
                )
            )
        return self


class FinancialContract(StrictContract):
    @model_validator(mode="before")
    @classmethod
    def prepare_parameters(cls, value):
        # Bedrock invokes this before strict leaf validation, not only in guards.
        from projects.stock_picker.services.research_validation import (
            prepare_research_payload,
        )

        return prepare_research_payload(value, cls, "financial")

    research_date: date
    industry: str
    companies: list[FinancialCompanyContract]
