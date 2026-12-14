"""Closed research validation; publication belongs to successful native tasks."""

from projects.stock_picker.models.risk import RiskContract
from projects.stock_picker.services.research_contracts import validate_research_output


def risk_analysis_guardrail(output):
    return validate_research_output(output, "risk", RiskContract)
