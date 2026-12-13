"""Validate the complete Stock Picker configuration without executing agents."""

from shared.environment import REPOSITORY_ROOT, load_environment

load_environment()

from crewai.project.crew_loader import load_crew

from projects.stock_picker.config import StockPickerSettings, configure_crew

# Construct the actual crew using CrewAI's native JSON loader.
# Do not call kickoff(), as that would execute the agents.
crew_path = REPOSITORY_ROOT / "projects/stock_picker/crew.jsonc"

settings = StockPickerSettings.from_environment()
crew, default_inputs = load_crew(crew_path)
configure_crew(crew, settings)


print("\n--- Task Guardrails ---")

# Define the guardrails expected for implemented tasks.
expected_guardrails = {
    "find_trending_companies": "company_discovery_guardrail",
    "research_financials": "financial_research_guardrail",
    "analyze_market": "market_analysis_guardrail",
    "evaluate_risks": "risk_analysis_guardrail",
    "rank_companies": "stock_ranking_guardrail",
    "generate_final_report": "final_report_guardrail",
}

# Verify that all expected tasks exist.
task_names = {task.name for task in crew.tasks}

assert expected_guardrails.keys() <= task_names, (
    "One or more expected tasks are missing."
)

# Validate the guardrail configuration for every task.
for task in crew.tasks:
    print(f"\nTask: {task.name}")

    if callable(task.guardrail):
        print("Guardrail:", task.guardrail.__name__)
        print("Maximum retries:", task.guardrail_max_retries)
    else:
        print("Guardrail: Not configured")

    # Only enforce guardrails for implemented tasks.
    if task.name in expected_guardrails:
        assert callable(task.guardrail), f"Missing guardrail for {task.name}"

        assert task.guardrail.__name__ == expected_guardrails[task.name], (
            f"Incorrect guardrail for {task.name}"
        )

        assert task.guardrail_max_retries == (
            {
                "evaluate_risks": settings.risk_guardrail_max_retries,
                "rank_companies": settings.ranking_guardrail_max_retries,
            }.get(task.name, settings.guardrail_max_retries)
        ), f"Incorrect retry configuration for {task.name}"

        print("Guardrail configuration: PASSED")

# Verify the research context initialization callback.
assert len(crew.before_kickoff_callbacks) == 1

assert crew.before_kickoff_callbacks[0].__name__ == "initialize_research_context"

print("\nLifecycle callback configuration: PASSED")
print("\nCrew configuration: PASSED")


assert crew.process.value == "sequential"
assert crew.manager_agent is None
assert all(not agent.allow_delegation for agent in crew.agents)
assert all(
    task.async_execution
    and [t.name for t in task.context] == ["find_trending_companies"]
    for task in crew.tasks[1:4]
)
assert {t.name for t in crew.tasks[4].context} == {
    "find_trending_companies",
    "research_financials",
    "analyze_market",
    "evaluate_risks",
}
print("Native parallel research dependencies: PASSED")

assert not crew.agents[-1].tools
assert all(t.output_pydantic.model_config.get("extra") == "forbid" for t in crew.tasks)
print("Closed output schemas and no Stock Picker tools: PASSED")
