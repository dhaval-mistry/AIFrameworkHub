"""Model-specific compatibility extensions for CrewAI on AWS Bedrock."""

from contextlib import nullcontext

from crewai.llms.providers.bedrock.completion import BedrockCompletion

from shared.execution_budget import get_execution_budget


class CompatibleBedrockLLM(BedrockCompletion):
    """Extend native CrewAI Bedrock support for model-specific limitations."""

    requires_execution_budget: bool = False

    def _inference_allowance(self, args, kwargs, route):
        task = kwargs.get("from_task", args[3] if len(args) > 3 else None)
        stage = getattr(task, "name", None) or "unattributed_conversion"
        budget = get_execution_budget()
        if budget is None:
            if self.requires_execution_budget:
                raise RuntimeError(
                    "Stock Picker requires its budgeted application entry point."
                )
            # Other applications do not inherit Stock Picker policy.
            return nullcontext()
        return budget.attempt(stage, route)

    # Each native handler owns one SDK inference invocation. Internal tool
    # recursion re-enters these overrides; wrapping call() alone would miss it.
    # Sync/async, streaming, retries and converter calls share the same holder.
    def _handle_converse(self, *args, **kwargs):
        with self._inference_allowance(args, kwargs, "sync"):
            return super()._handle_converse(*args, **kwargs)

    def _handle_streaming_converse(self, *args, **kwargs):
        with self._inference_allowance(args, kwargs, "stream"):
            return super()._handle_streaming_converse(*args, **kwargs)

    async def _ahandle_converse(self, *args, **kwargs):
        with self._inference_allowance(args, kwargs, "async"):
            return await super()._ahandle_converse(*args, **kwargs)

    async def _ahandle_streaming_converse(self, *args, **kwargs):
        with self._inference_allowance(args, kwargs, "async_stream"):
            return await super()._ahandle_streaming_converse(*args, **kwargs)

    def supports_stop_words(self) -> bool:
        """Disable stop sequences for models that reject them."""

        if self.model.lower() == "deepseek.v3.2":
            return False

        # Preserve CrewAI's existing behavior for all other models.
        return super().supports_stop_words()

    def call(self, *args, **kwargs):
        """Run native CrewAI Bedrock ``call`` and tidy only final research JSON.

        Tool calls (for example, web search) are dispatched by native CrewAI
        inside ``super().call``; this override does not invoke tools. After the
        call, a final Discovery/Financial/Market/Risk answer wrapped in prose
        or a code fence is reduced to its single JSON object. Ambiguous text
        raises so native agent retries apply; no extra LLM conversion is made.
        Provider errors are recorded so a failed final narrative can be told
        apart from an application bug.
        """
        try:
            response = super().call(*args, **kwargs)
        except Exception as exc:
            budget = get_execution_budget()
            if budget is not None:
                budget.raise_if_stopped()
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

    async def acall(self, *args, **kwargs):
        try:
            return await super().acall(*args, **kwargs)
        except Exception:
            budget = get_execution_budget()
            if budget is not None:
                budget.raise_if_stopped()
            raise
