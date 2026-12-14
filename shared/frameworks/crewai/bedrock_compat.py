"""Model-specific compatibility extensions for CrewAI on AWS Bedrock."""

from crewai.llms.providers.bedrock.completion import BedrockCompletion


class CompatibleBedrockLLM(BedrockCompletion):
    """Extend native CrewAI Bedrock support for model-specific limitations."""

    def supports_stop_words(self) -> bool:
        """Disable stop sequences for models that reject them."""

        if self.model.lower() == "deepseek.v3.2":
            return False

        # Preserve CrewAI's existing behavior for all other models.
        return super().supports_stop_words()

    def call(self, *args, **kwargs):
        try:
            response = super().call(*args, **kwargs)
        except Exception as exc:
            from projects.stock_picker.runtime_context import record_narrative_error

            record_narrative_error(exc)
            raise
        from projects.stock_picker.runtime_context import clear_narrative_errors

        clear_narrative_errors()
        model = kwargs.get("response_model") or getattr(self, "response_format", None)
        task = kwargs.get("from_task")
        stages = {
            "DiscoveryContract": "discovery",
            "FinancialContract": "financial",
            "MarketContract": "market",
            "RiskContract": "risk",
        }
        tasks = {
            "find_trending_companies": "discovery",
            "research_financials": "financial",
            "analyze_market": "market",
            "evaluate_risks": "risk",
        }
        stage = stages.get(getattr(model, "__name__", "")) or tasks.get(
            getattr(task, "name", "")
        )
        if stage and isinstance(response, str):
            from projects.stock_picker.runtime_context import record_research_validation
            from projects.stock_picker.services.research_validation import (
                research_json_text,
            )

            # Tool-use results and reasoning are untouched; only an unambiguous
            # research envelope is eligible for formatting-wrapper removal.
            try:
                prepared = research_json_text(response)
            except ValueError as exc:
                record_research_validation(
                    stage,
                    response,
                    [
                        {
                            "action": "rejected",
                            "path": "output",
                            "reason": str(exc),
                            "original_json": response,
                        }
                    ],
                )
                # An invalid final research answer is not a request for a fresh
                # conversion LLM to invent/reproduce research. Let existing
                # native agent error retries handle it, within unchanged limits.
                raise ValueError(f"{stage}: invalid research JSON: {exc}") from exc
            if prepared != response:
                record_research_validation(
                    stage,
                    response,
                    [
                        {
                            "action": "normalized",
                            "path": "output",
                            "reason": "Single JSON research object extracted; no facts repaired.",
                            "original_json": response,
                        }
                    ],
                )
            return prepared
        return response
