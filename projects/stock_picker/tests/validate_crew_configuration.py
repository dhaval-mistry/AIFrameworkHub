
"""Validate the complete Stock Picker configuration without executing agents."""

from shared.environment import REPOSITORY_ROOT, load_environment

load_environment()

from crewai_cli.run_crew import _load_json_crew


# Construct the actual crew using CrewAI's native JSON loader.
# Do not call kickoff(), as that would execute the agents.
crew_path = REPOSITORY_ROOT / "projects/stock_picker/crew.jsonc"

crew, default_inputs = _load_json_crew(crew_path)

print("\n--- Crew Configuration ---")
print("Process:", crew.process)
print("Manager:", crew.manager_agent.role)
print("Specialist agents:", len(crew.agents))
print("Tasks:", len(crew.tasks))

print("\n--- Default Inputs ---")
for key, value in default_inputs.items():
    print(f"{key}: {value}")

print("\n--- Task Configuration ---")

for task in crew.tasks:
    print(f"\nTask: {task.name}")
    print("Agent:", task.agent.role if task.agent else None)

    # Verify that the JSON reference resolved to a Python class.
    model = task.output_pydantic

    if model is None:
        raise RuntimeError(
            f"Missing output model for task: {task.name}"
        )

    print("Output model:", model.__name__)

    # Verify that the resolved model produces a valid JSON schema.
    model.model_json_schema()

    # CrewAI may use an internal sentinel for unspecified context.
    # Only iterate when explicit task dependencies are available.
    context = task.context

    context_names = (
        [dependency.name for dependency in context]
        if isinstance(context, list)
        else []
    )

    print("Context:", context_names)

print("\n--- Agent Tools ---")

for agent in crew.agents:
    print(
        agent.role,
        "->",
        [tool.name for tool in agent.tools]
    )

print("\n--- Lifecycle Callbacks ---")

for callback in crew.before_kickoff_callbacks:
    print("Before kickoff:", callback)

print("\n--- Task Guardrails ---")

discovery_task = next(
    task for task in crew.tasks
    if task.name == "find_trending_companies"
)

assert callable(discovery_task.guardrail)
assert discovery_task.guardrail_max_retries == 2
assert len(crew.before_kickoff_callbacks) == 1

print("Task:", discovery_task.name)
print("Guardrail:", discovery_task.guardrail)
print("Maximum retries:", discovery_task.guardrail_max_retries)

print("Guardrail configuration: PASSED")

print("\nCrew configuration: PASSED")
