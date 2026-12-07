# Platform architecture

[Home](../README.md) · [Getting started](GETTING_STARTED.md)

## Approved direction

AIFrameworkHub provides a common interface for independent AI applications. Only Stock Picker is in scope today.

- Python and Gradio provide the interface and application runtime.
- CrewAI coordinates Stock Picker's research team.
- Claude runs through AWS Bedrock, initially in `us-east-2`.
- UV manages dependencies. No database or separate web service is required for the MVP.

## Proposed layout

```mermaid
flowchart TD
    UI[Gradio interface] --> SP[Stock Picker controller]
    SP --> Crew[CrewAI agents and tasks]
    Crew --> LLM[Claude on Bedrock]
    Crew --> Tools[Bounded research tools]
    SP --> Report[Validated report]
    SP -. execution events .-> Logs[Sanitized local logs]
```

Keep project logic under `projects/stock_picker/`. Use `shared/` only for utilities that are actually reused; a plugin system is unnecessary at this stage.

A future deployment may package the application in one Docker container. Hosting is undecided.

## Boundaries

- The controller owns validation, execution limits and run status.
- Agents research and interpret evidence; Python calculates weighted scores.
- Tool adapters own external requests, timeouts, source records and usage counts.
- Reports distinguish verified facts from generated interpretation.

These are proposed boundaries, not implemented modules. Read the [Stock Picker design](../projects/stock_picker/docs/DESIGN.md) and [agent workflow](../projects/stock_picker/docs/AGENTS_AND_TASKS.md) for details.
