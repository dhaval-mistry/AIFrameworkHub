"""Closed research validation; publication belongs to successful native tasks."""

from projects.stock_picker.models.company import DiscoveryContract
from projects.stock_picker.services.research_contracts import validate_research_output


def company_discovery_guardrail(output):
    """Validate Discovery output against ``DiscoveryContract`` and collected evidence.

    Returns ``(True, TaskOutput)`` with clean JSON, or ``(False, feedback)``
    that native CrewAI sends back to the agent on its next attempt.
    Discovery never quarantines: a company whose identity or exchange
    lacks collected evidence rejects the attempt, so CrewAI retries it.
    """
    return validate_research_output(output, "discovery", DiscoveryContract)
