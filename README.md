# AIFrameworkHub

Explore AI frameworks through practical applications in a lightweight Python portal.

The first project is **Stock Picker**: a company research assistant using CrewAI, Claude on AWS Bedrock, and Gradio. Future projects are a longer-term goal; current work focuses exclusively on Stock Picker.

## Project status

**Planning and documentation.** Dependencies and design documents exist. There is no runnable application or validated live provider integration yet.

## How it fits together

```mermaid
flowchart LR
    U[Gradio portal] --> P[Stock Picker]
    P --> C[CrewAI research team]
    C --> B[Claude on AWS Bedrock]
    C --> D[Research data sources]
    P --> R[Cited company comparison]
```

The proposed MVP runs in one Python process, without a database or separate frontend/backend service.

## Technology

- Python and UV for development and dependency management.
- Gradio for the interface; CrewAI for agent coordination.
- Claude through AWS Bedrock, initially in `us-east-2`.
- `crewai-tools` and `python-dotenv`; pytest and ruff for future checks.

## Explore

- [Stock Picker](projects/stock_picker/README.md): purpose, workflow, inputs and outputs.
- [Platform architecture](docs/ARCHITECTURE.md): boundaries and shared design rules.
- [Getting started](docs/GETTING_STARTED.md): repository orientation and environment findings.
- [Contributor instructions](AGENTS.md): documentation conventions and current scope.
