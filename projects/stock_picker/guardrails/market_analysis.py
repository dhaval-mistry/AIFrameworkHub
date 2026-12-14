"""Closed research validation; publication belongs to successful native tasks."""

from projects.stock_picker.models.market import MarketContract
from projects.stock_picker.services.research_contracts import validate_research_output


def market_analysis_guardrail(output):
    return validate_research_output(output, "market", MarketContract)
