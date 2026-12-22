"""Closed research validation; publication belongs to successful native tasks."""

from projects.stock_picker.models.market import MarketContract
from projects.stock_picker.services.research_contracts import validate_research_output


def market_analysis_guardrail(output):
    """Validate Market output against ``MarketContract`` and collected evidence.

    Returns ``(True, TaskOutput)`` with clean JSON, or ``(False, feedback)``
    that native CrewAI sends back to the agent on its next attempt.
    A parameter whose citation is invalid is quarantined as unknown and
    recorded in diagnostics; scope, date and industry errors reject the
    attempt so CrewAI retries it within ``guardrail_max_retries``.
    """
    return validate_research_output(output, "market", MarketContract)
