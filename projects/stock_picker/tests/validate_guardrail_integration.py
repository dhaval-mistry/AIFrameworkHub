"""Validate registered lifecycle callbacks and guardrails offline."""

from shared.dates import research_today
from shared.environment import REPOSITORY_ROOT, load_environment

load_environment()

from crewai.project.crew_loader import load_crew
from crewai.tasks.task_output import TaskOutput

from projects.stock_picker.config import StockPickerSettings, configure_crew
from projects.stock_picker.runtime_context import (
    get_research_context,
)

crew_path = REPOSITORY_ROOT / "projects/stock_picker/crew.jsonc"

settings = StockPickerSettings.from_environment()
crew, default_inputs = load_crew(crew_path)
configure_crew(crew, settings)

# Simulate runtime inputs after merging user inputs and defaults.
inputs = {
    **default_inputs,
    "news_days": settings.news_days,
    "industry": "Semiconductors",
    "current_date": research_today().isoformat(),
    "company_count": 2,
}

# Invoke the actual registered callbacks.
for callback in crew.before_kickoff_callbacks:
    inputs = callback(inputs)

context = get_research_context()

assert context.industry == "Semiconductors"
assert context.company_count == 2

print("Lifecycle callback: PASSED")
print(context.model_dump_json(indent=2))

# Retrieve the actual guardrail registered through JSONC.
task = next(task for task in crew.tasks if task.name == "find_trending_companies")

# Simulate a valid result with insufficient research evidence.
output = TaskOutput(
    description=task.description,
    agent="trending_company_finder",
    raw=(
        '{"research_date": "' + inputs["current_date"] + '",'
        '"industry": "Semiconductors",'
        '"industry_summary": "Synthetic research.",'
        '"companies": [],'
        '"limitations": ["Insufficient evidence."]}'
    ),
)

success, result = task.guardrail(output)

assert success, result

print("\nValid output accepted: PASSED")

# Simulate an invalid response.
output.raw = '{"industry": "Healthcare"}'

success, feedback = task.guardrail(output)

assert not success

print("Invalid output rejected: PASSED")

print("\nGuardrail integration: PASSED")


# Simulate a successful empty scoring result to exercise the newly registered
# adapters through the loaded crew. This is not an agent or provider execution.
from projects.stock_picker.models.ranking import HybridScoringResult, StockRankingResult
from projects.stock_picker.models.report import InvestmentResearchReport
from projects.stock_picker.runtime_context import (
    get_validated_result,
    save_validated_result,
)

scoring = HybridScoringResult(
    companies=[],
    excluded_companies={},
    methodology="Synthetic offline scoring with no discovered candidates.",
    rules={},
)
save_validated_result("hybrid_scoring", scoring)
ranking = StockRankingResult(
    research_date=context.current_date,
    industry=context.industry,
    risk_tolerance=context.risk_tolerance,
    investment_horizon=context.investment_horizon,
    companies=[],
    excluded_companies={},
    methodology=scoring.methodology,
    limitations=["No eligible companies were discovered in this synthetic check."],
)
ranking_task = next(t for t in crew.tasks if t.name == "rank_companies")
passed, ranking = ranking_task.guardrail(
    TaskOutput(
        description=ranking_task.description,
        agent="stock_picker",
        raw=ranking.model_dump_json(),
    )
)
assert passed, ranking
assert get_validated_result("rank_companies").companies == []
print("Registered ranking guardrail and storage: PASSED")

report = InvestmentResearchReport(
    research_date=context.current_date,
    industry=context.industry,
    risk_tolerance=context.risk_tolerance,
    investment_horizon=context.investment_horizon,
    executive_summary="No synthetic candidates qualify.",
    industry_outlook="Synthetic outlook.",
    shortlisted_companies=[],
    research_limitations=ranking.limitations,
    excluded_companies={},
    conclusion="No research candidates are recommended.",
)
report_task = next(t for t in crew.tasks if t.name == "generate_final_report")
passed, accepted_report = report_task.guardrail(
    TaskOutput(
        description=report_task.description,
        agent="stock_picker",
        raw=report.model_dump_json(),
        pydantic=report,
    )
)
assert passed, accepted_report
assert get_validated_result("generate_final_report").shortlisted_companies == []
print("Registered final-report guardrail and storage: PASSED")

report.industry = "Unauthorized industry"
passed, feedback = report_task.guardrail(
    TaskOutput(
        description=report_task.description,
        agent="stock_picker",
        raw=report.model_dump_json(),
    )
)
assert not passed
assert "industry" in feedback
assert get_validated_result("generate_final_report").industry == context.industry
print("Rejected report leaves accepted snapshot unchanged: PASSED")
