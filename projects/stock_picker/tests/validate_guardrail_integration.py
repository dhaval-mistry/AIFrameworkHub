
"""Validate registered lifecycle callbacks and guardrails offline."""

from datetime import date

from shared.environment import REPOSITORY_ROOT, load_environment

load_environment()

from crewai.project.crew_loader import load_crew
from crewai.tasks.task_output import TaskOutput

from projects.stock_picker.runtime_context import (
    get_research_context,
)


crew_path = REPOSITORY_ROOT / "projects/stock_picker/crew.jsonc"

crew, default_inputs = load_crew(crew_path)

# Simulate runtime inputs after merging user inputs and defaults.
inputs = {
    **default_inputs,
    "industry": "Semiconductors",
    "current_date": date.today().isoformat(),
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
task = next(
    task for task in crew.tasks
    if task.name == "find_trending_companies"
)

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
