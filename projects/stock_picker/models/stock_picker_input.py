"""The analyst receives only approved, closed research snapshots."""

from datetime import date

from pydantic import model_validator

from .common import StrictContract
from .company import DiscoveryContract
from .financial import FinancialContract
from .market import MarketContract
from .risk import RiskContract


class StockPickerInput(StrictContract):
    """The only research input Ranking and the report may use.

    Built with ``from_approved`` from the four published research snapshots,
    then checked for one consistent company scope, research date and industry.
    """

    discovery: DiscoveryContract
    financial: FinancialContract
    market: MarketContract
    risk: RiskContract
    research_date: date
    risk_tolerance: str
    investment_horizon: str

    @model_validator(mode="after")
    def consistent(self):
        from projects.stock_picker.services.research_contracts import (
            validate_company_scope,
        )

        expected = {c.ticker.upper() for c in self.discovery.companies}
        for research in (self.discovery, self.financial, self.market, self.risk):
            if (
                research.research_date != self.research_date
                or research.industry.casefold() != self.discovery.industry.casefold()
            ):
                raise ValueError("Research date and industry must match.")
            tickers = [c.ticker.upper() for c in research.companies]
            validate_company_scope(expected, tickers, type(research).__name__)
        return self

    @classmethod
    def from_approved(cls):
        from projects.stock_picker.runtime_context import (
            get_research_context,
            get_validated_result,
        )

        c = get_research_context()
        return cls.model_validate(
            {
                "discovery": get_validated_result(
                    "find_trending_companies"
                ).model_dump(),
                "financial": get_validated_result("research_financials").model_dump(),
                "market": get_validated_result("analyze_market").model_dump(),
                "risk": get_validated_result("evaluate_risks").model_dump(),
                "research_date": c.current_date,
                "risk_tolerance": c.risk_tolerance,
                "investment_horizon": c.investment_horizon,
            }
        )
