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
            if (
                self.period_type not in ("instant", "forecast")
                and self.period_start is None
            ):
                raise ValueError("Flow metrics need a reporting period start.")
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
        for key in ("F01", "F02", "F03", "F04", "F05", "F08", "F09"):
            p = getattr(self, key)
            if p.status == "AVAILABLE" and p.period_type not in {
                "quarter",
                "annual",
                "TTM",
            }:
                raise ValueError(
                    f"{key}: Reported actuals require a quarter, annual or TTM period, not a forecast/instant."
                )
        if self.F10.status == "AVAILABLE" and self.F10.period_type not in {
            "instant",
            "TTM",
        }:
            raise ValueError(
                "Trailing P/E needs a valuation instant or trailing period."
            )
        if self.F11.status == "AVAILABLE" and self.F11.period_type not in {
            "instant",
            "forecast",
        }:
            raise ValueError(
                "Forward P/E needs a valuation instant or forecast period."
            )
        flows = [
            getattr(self, k)
            for k in ("F01", "F02", "F03", "F04", "F05", "F08", "F09")
            if getattr(self, k).status == "AVAILABLE"
        ]
        if (
            len(
                {
                    (x.period_start, x.period_end, x.period_type, x.basis, x.currency)
                    for x in flows
                }
            )
            > 1
        ):
            raise ValueError(
                "Incompatible financial reporting periods, currency or GAAP basis."
            )
        if self.F08.status == "AVAILABLE" and self.F08.measure != "free_cash_flow":
            raise ValueError(
                "Operating cash flow cannot be substituted for free cash flow."
            )
        for key, unit in {
            "F01": "millions",
            "F02": "percent",
            "F03": "millions",
            "F04": "percent",
            "F05": "percent",
            "F06": "millions",
            "F07": "millions",
            "F08": "millions",
            "F09": "per_share",
            "F10": "ratio",
            "F11": "ratio",
        }.items():
            item = getattr(self, key)
            if item.status == "AVAILABLE" and item.unit != unit:
                raise ValueError(f"{key}: incorrect unit; expected {unit}.")
        balances = [
            getattr(self, k)
            for k in ("F06", "F07")
            if getattr(self, k).status == "AVAILABLE"
        ]
        if len({(x.period_end, x.currency, x.basis) for x in balances}) > 1 or any(
            x.period_type != "instant" for x in balances
        ):
            raise ValueError(
                "Balance-sheet values must share an instant, currency and basis."
            )
        if flows and any(
            (x.period_end, x.currency, x.basis)
            != (flows[0].period_end, flows[0].currency, flows[0].basis)
            for x in balances
        ):
            raise ValueError(
                "Balance-sheet and statement periods must match for ratios."
            )
        return self


class FinancialContract(StrictContract):
    research_date: date
    industry: str
    companies: list[FinancialCompanyContract]
