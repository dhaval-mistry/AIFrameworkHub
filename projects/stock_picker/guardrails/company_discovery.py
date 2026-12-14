"""Closed research validation; publication belongs to successful native tasks."""

from projects.stock_picker.models.company import DiscoveryContract
from projects.stock_picker.services.research_contracts import validate_research_output


def company_discovery_guardrail(output):
    return validate_research_output(output, "discovery", DiscoveryContract)
