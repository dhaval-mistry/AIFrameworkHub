"""Closed research validation; publication belongs to successful native tasks."""

from projects.stock_picker.models.financial import FinancialContract
from projects.stock_picker.services.research_contracts import validate_research_output


def financial_research_guardrail(output):
    return validate_research_output(output, "financial", FinancialContract)
