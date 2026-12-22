"""Configure CrewAI language models for the Stock Picker project."""

from shared.frameworks.crewai.llm_factory import create_llm

# Default LLM for all specialist agents.
specialist_llm = create_llm("STOCK_PICKER_MODEL", requires_execution_budget=True)
