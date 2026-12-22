"""Report: the LLM writes commentary only; Python assembles the report from
approved research and ranking, so the narrative cannot change scores.
"""

from projects.stock_picker.runtime_context import (
    get_research_context,
    get_validated_result,
)


def final_report_guardrail(output):
    """Assemble authoritative Python output without a second LLM conversion."""
    try:
        from projects.stock_picker.models.report import ReportNarrative
        from projects.stock_picker.models.stock_picker_input import StockPickerInput
        from projects.stock_picker.runtime_context import narrative_rejection
        from projects.stock_picker.services.report_assembly import (
            assemble_report,
            validate_narrative,
        )

        narrative_rejection(None)
        try:
            result = (
                ReportNarrative.model_validate(output.pydantic.model_dump())
                if output.pydantic is not None
                else ReportNarrative.model_validate_json(output.raw)
            )
            validate_narrative(result, StockPickerInput.from_approved())
        except ValueError as exc:
            narrative_rejection(exc, output.raw)
            return False, str(exc)
        approved = assemble_report(
            StockPickerInput.from_approved(),
            get_validated_result("rank_companies"),
            result,
            requested_company_count=get_research_context().company_count,
        )
        # CrewAI accepts a complete TaskOutput. Supplying pydantic explicitly
        # prevents native export from asking an LLM to copy assembled fields.
        return True, output.model_copy(
            update={
                "raw": approved.model_dump_json(),
                "pydantic": approved,
                "json_dict": None,
            }
        )
    except (ValueError, RuntimeError) as exc:
        return False, str(exc)
